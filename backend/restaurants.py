from bisect import bisect_left, bisect_right
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import JSON, BigInteger, CheckConstraint, Engine, ForeignKey, delete, false, inspect, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN, create_database_engine, lock_sqlite_writer


TableNumber = Annotated[int, Field(ge=1, le=SQLITE_INTEGER_MAX, strict=True)]
TableRanges = list[tuple[int, int]]


class _RestaurantFields(BaseModel):
    name: str
    location: str
    table_count: int = Field(ge=0, le=SQLITE_INTEGER_MAX, strict=True)


class RestaurantInput(_RestaurantFields):
    @field_validator("name", "location")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a nonblank value")
        return value


class RestaurantUpdate(RestaurantInput):
    remove_tables: list[TableNumber] | None = None


class TableNameInput(BaseModel):
    name: str | None = Field(max_length=80)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        return (value.strip() or None) if isinstance(value, str) else value


class TableLayout(BaseModel):
    ranges: TableRanges
    names: dict[int, str]


class TableNotFound(ValueError):
    pass


class TableChangeConflict(ValueError):
    pass


class Restaurant(_RestaurantFields):
    model_config = ConfigDict(from_attributes=True)

    id: int


class _RestaurantRow(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("table_count >= 0", name="ck_restaurants_table_count"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    location: Mapped[str]
    table_count: Mapped[int]
    is_archived: Mapped[bool] = mapped_column(server_default=false())


class _TableLayoutRow(Base):
    __tablename__ = "restaurant_table_layouts"

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)
    ranges: Mapped[TableRanges] = mapped_column(JSON)
    last_table_number: Mapped[int] = mapped_column(BigInteger)


class TableNameRow(Base):
    __tablename__ = "restaurant_table_names"

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)
    table_number: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str]


def migrate_archived_restaurants(engine: Engine) -> None:
    with engine.begin() as connection:
        if all(column["name"] != "is_archived" for column in inspect(connection).get_columns("restaurants")):
            connection.exec_driver_sql("ALTER TABLE restaurants ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT FALSE")


def _table_ranges(table_count: int, layout: _TableLayoutRow | None) -> TableRanges:
    if layout is not None:
        return layout.ranges
    return [(1, table_count)] if table_count else []


def _includes_table(ranges: TableRanges, table_number: int) -> bool:
    return any(first <= table_number <= last for first, last in ranges)


def _without_tables(ranges: TableRanges, numbers: set[int]) -> TableRanges:
    retained = []
    excluded = sorted(numbers)
    for first, last in ranges:
        for number in excluded[bisect_left(excluded, first):bisect_right(excluded, last)]:
            if first < number:
                retained.append((first, number - 1))
            first = number + 1
        if first <= last:
            retained.append((first, last))
    return retained


def _first_tables(ranges: TableRanges, count: int) -> TableRanges:
    retained = []
    for first, last in ranges:
        if count == 0:
            break
        size = min(count, last - first + 1)
        retained.append((first, first + size - 1))
        count -= size
    return retained


class RestaurantMenuRepository:
    def __init__(self, database_url: str | Engine) -> None:
        self._engine = (
            create_database_engine(database_url)
            if isinstance(database_url, str)
            else database_url
        )

    def initialize(self) -> None:
        Base.metadata.create_all(self._engine)

    def close(self) -> None:
        self._engine.dispose()

    def create_restaurant(
        self, name: str, location: str, table_count: int
    ) -> Restaurant:
        with Session(self._engine) as session, session.begin():
            row = _RestaurantRow(
                name=name.strip(), location=location.strip(), table_count=table_count
            )
            session.add(row)
            session.flush()
            return Restaurant.model_validate(row)

    def update_restaurant(
        self, restaurant_id: int, name: str, location: str, table_count: int,
        remove_tables: list[int] | None = None,
    ) -> Restaurant | None:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return None
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            row = session.get(_RestaurantRow, restaurant_id, with_for_update=True)
            if row is None or row.is_archived:
                return None
            self._resize_tables(session, row, table_count, remove_tables)
            row.name, row.location, row.table_count = name.strip(), location.strip(), table_count
            return Restaurant.model_validate(row)

    def archive_restaurant(self, restaurant_id: int) -> bool:
        from menus import _RestaurantMenuRow
        from orders import OrderConflict, _OrderRow, active_orders_query

        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return False
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            row = session.get(_RestaurantRow, restaurant_id, with_for_update=True)
            if row is None:
                return False
            if row.is_archived:
                return True
            active = active_orders_query().where(_OrderRow.restaurant_id == restaurant_id)
            if session.scalar(active.with_only_columns(_OrderRow.id).limit(1)) is not None:
                raise OrderConflict("This restaurant has an in-progress order or an unpaid bill.")
            session.execute(delete(_RestaurantMenuRow).where(_RestaurantMenuRow.restaurant_id == restaurant_id))
            row.is_archived = True
            return True

    @staticmethod
    def _resize_tables(
        session: Session, restaurant: _RestaurantRow, table_count: int, remove_tables: list[int] | None,
    ) -> None:
        from orders import highest_ordered_table, occupied_table_numbers

        reduction = restaurant.table_count - table_count
        selected = set(remove_tables or ())
        if remove_tables is not None and len(remove_tables) != len(selected):
            raise TableChangeConflict("Choose each table to remove only once.")
        if remove_tables is not None and len(selected) != max(reduction, 0):
            raise TableChangeConflict("The table count has changed or the selection is incomplete. Reopen the editor and try again.")
        if reduction == 0:
            return

        layout = session.get(_TableLayoutRow, restaurant.id)
        ranges = _table_ranges(restaurant.table_count, layout)
        last_number = layout.last_table_number if layout else max(
            restaurant.table_count, highest_ordered_table(session, restaurant.id),
        )
        if reduction < 0:
            new_last = last_number - reduction
            if new_last > SQLITE_INTEGER_MAX:
                raise TableChangeConflict("There are no more table numbers available.")
            ranges = [*ranges, (last_number + 1, new_last)]
            last_number = new_last
        else:
            occupied = occupied_table_numbers(session, restaurant.id)
            if remove_tables is None:
                occupied = {number for number in occupied if _includes_table(ranges, number)}
                if table_count < len(occupied):
                    raise TableChangeConflict("There are too many occupied tables to reduce the count.")
                free = _without_tables(ranges, occupied)
                ranges = sorted([*_first_tables(free, table_count - len(occupied)), *((n, n) for n in occupied)])
            else:
                if any(not _includes_table(ranges, number) for number in selected):
                    raise TableChangeConflict("One or more selected tables are no longer available.")
                if selected & occupied:
                    raise TableChangeConflict("An occupied table cannot be removed.")
                ranges = _without_tables(ranges, selected)

        merged: TableRanges = []
        for first, last in ranges:
            if merged and first == merged[-1][1] + 1:
                merged[-1] = (merged[-1][0], last)
            else:
                merged.append((first, last))
        if layout is None:
            session.add(_TableLayoutRow(restaurant_id=restaurant.id, ranges=merged, last_table_number=last_number))
        else:
            layout.ranges, layout.last_table_number = merged, last_number

    @staticmethod
    def table_is_configured(session: Session, restaurant: Restaurant, number: int) -> bool:
        return _includes_table(_table_ranges(restaurant.table_count, session.get(_TableLayoutRow, restaurant.id)), number)

    def get_table_layout(self, restaurant_id: int, *, include_archived: bool = False) -> TableLayout:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            raise TableNotFound("Restaurant not found")
        with Session(self._engine) as session:
            query = (
                select(_RestaurantRow.table_count, _TableLayoutRow)
                .outerjoin(_TableLayoutRow)
                .where(_RestaurantRow.id == restaurant_id)
            )
            if not include_archived:
                query = query.where(_RestaurantRow.is_archived.is_(False))
            result = session.execute(query).one_or_none()
            if result is None:
                raise TableNotFound("Restaurant not found")
            table_count, layout = result
            names = session.execute(
                select(TableNameRow.table_number, TableNameRow.name).where(TableNameRow.restaurant_id == restaurant_id)
            )
            return TableLayout(ranges=_table_ranges(table_count, layout), names={number: name for number, name in names})

    @staticmethod
    def _lock_table_restaurant(session: Session, restaurant_id: int, number: int) -> _RestaurantRow:
        lock_sqlite_writer(session)
        restaurant = (
            session.get(_RestaurantRow, restaurant_id, with_for_update=True)
            if SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX else None
        )
        if restaurant is None or restaurant.is_archived:
            raise TableNotFound("Restaurant not found")
        ranges = _table_ranges(restaurant.table_count, session.get(_TableLayoutRow, restaurant_id))
        if not _includes_table(ranges, number):
            raise TableNotFound("Table not found")
        return restaurant

    def rename_table(self, restaurant_id: int, number: int, name: str | None) -> None:
        with Session(self._engine) as session, session.begin():
            self._lock_table_restaurant(session, restaurant_id, number)
            row = session.get(TableNameRow, (restaurant_id, number))
            if name is None:
                if row is not None:
                    session.delete(row)
            elif row is None:
                session.add(TableNameRow(restaurant_id=restaurant_id, table_number=number, name=name))
            else:
                row.name = name

    def delete_table(self, restaurant_id: int, number: int) -> None:
        with Session(self._engine) as session, session.begin():
            restaurant = self._lock_table_restaurant(session, restaurant_id, number)
            self._resize_tables(session, restaurant, restaurant.table_count - 1, [number])
            restaurant.table_count -= 1

    def list_restaurants(self, *, include_archived: bool = False) -> list[Restaurant]:
        with Session(self._engine) as session:
            query = select(_RestaurantRow).order_by(_RestaurantRow.id)
            if not include_archived:
                query = query.where(_RestaurantRow.is_archived.is_(False))
            rows = session.scalars(query)
            return [Restaurant.model_validate(row) for row in rows]

    @staticmethod
    def lock_restaurant(session: Session, restaurant_id: int) -> Restaurant | None:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return None
        row = session.get(_RestaurantRow, restaurant_id, with_for_update=True)
        return Restaurant.model_validate(row) if row is not None and not row.is_archived else None

    def get_restaurant(self, restaurant_id: int, *, include_archived: bool = False) -> Restaurant | None:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return None

        with Session(self._engine) as session:
            row = session.get(_RestaurantRow, restaurant_id)
            if row is None or (row.is_archived and not include_archived):
                return None
            return Restaurant.model_validate(row)
