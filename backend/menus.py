import re
from collections.abc import Iterable
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
    with_config,
)
from sqlalchemy import JSON, Engine, ForeignKey, false, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from typing_extensions import TypedDict

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN, lock_sqlite_writer
from orders import (
    OrderStatus,
    _OrderBillRow,
    _OrderItemRow,
    _OrderPaymentRow,
    _OrderRow,
    reject_active_menu_item_changes,
)
from restaurants import RestaurantMenuRepository


class MenuInput(BaseModel):
    name: str = Field(pattern=r"\S")
    brand: str | None = None


class Menu(MenuInput):
    model_config = ConfigDict(from_attributes=True)

    id: int


def _parse_rupee_price(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
        raise ValueError("Enter a nonnegative rupee amount with up to two decimal places")
    rupees, _, paise = value.partition(".")
    return int(rupees) * 100 + int(paise.ljust(2, "0"))


def _normalize_portion_labels(prices: dict[str, int]) -> dict[str, int]:
    normalized: dict[str, int] = {}
    seen: set[str] = set()
    for label, price in prices.items():
        label = " ".join(label.split()) or "standard"
        key = label.casefold()
        if key in seen:
            raise ValueError(f"Duplicate portion label: {label}")
        seen.add(key)
        normalized[label] = price
    return normalized


_ItemText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
_PriceInPaise = Annotated[
    int,
    Field(le=SQLITE_INTEGER_MAX),
    BeforeValidator(_parse_rupee_price, json_schema_input_type=str),
]
_PortionPrices = Annotated[
    dict[str, _PriceInPaise], Field(min_length=1), AfterValidator(_normalize_portion_labels)
]


class _MenuItemFields(BaseModel):
    name: _ItemText
    category: _ItemText
    image_url: str | None = None
    description: str | None = None


class MenuItemInput(_MenuItemFields):
    prices: _PortionPrices


@with_config(ConfigDict(extra="forbid"))
class MenuItemUpdate(TypedDict, total=False):
    menu_id: Annotated[int, Field(strict=True)] | None
    is_discontinued: Annotated[bool, Field(strict=True)]
    name: _ItemText
    category: _ItemText
    image_url: str | None
    description: str | None
    prices: _PortionPrices


class MenuItem(_MenuItemFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_id: int | None
    is_discontinued: bool = False
    prices: dict[str, int]

    @field_serializer("prices", when_used="json")
    def serialize_prices(self, prices: dict[str, int]) -> dict[str, str]:
        return {
            label: f"{paise // 100}.{paise % 100:02d}" for label, paise in prices.items()
        }


class MenuWithItems(Menu):
    items: list[MenuItem]


MAX_BATCH_ITEMS = 1000

_ItemId = Annotated[
    int, Field(strict=True, ge=SQLITE_INTEGER_MIN, le=SQLITE_INTEGER_MAX)
]


class MenuItemBatchEntry(MenuItemInput):
    """A new item when `id` is omitted, otherwise a full replacement of that item."""

    id: _ItemId | None = None


class MenuItemBatch(BaseModel):
    items: Annotated[
        list[MenuItemBatchEntry], Field(min_length=1, max_length=MAX_BATCH_ITEMS)
    ]


class MenuItemBatchResult(BaseModel):
    created: int
    updated: int
    skipped: list[int] = Field(
        description="Zero-based indexes of new entries skipped because of a duplicate name and category"
    )
    items: list[MenuItem]


class MenuItemBatchRejected(ValueError):
    """Raised when batch entries cannot be saved; nothing in the batch is saved."""

    def __init__(self, errors: list[tuple[int, str]]) -> None:
        super().__init__("; ".join(message for _, message in errors))
        self.errors = errors


class _MenuRow(Base):
    __tablename__ = "menus"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    brand: Mapped[str | None]


class _RestaurantMenuRow(Base):
    __tablename__ = "restaurant_menus"

    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id"), primary_key=True
    )
    menu_id: Mapped[int] = mapped_column(ForeignKey("menus.id"), primary_key=True)


class _MenuItemRow(Base):
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    menu_id: Mapped[int | None] = mapped_column(ForeignKey("menus.id"), index=True)
    is_discontinued: Mapped[bool] = mapped_column(server_default=false())
    name: Mapped[str]
    category: Mapped[str]
    image_url: Mapped[str | None]
    description: Mapped[str | None]
    prices: Mapped[dict[str, int]] = mapped_column(JSON)


def migrate_menu_items(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        if all(column["name"] != "is_discontinued" for column in inspect(connection).get_columns("menu_items")):
            connection.exec_driver_sql("ALTER TABLE menu_items ADD COLUMN is_discontinued BOOLEAN NOT NULL DEFAULT 0")


class MenuResourceNotFound(LookupError):
    pass


class PendingMenuBill(ValueError):
    pass


def _duplicate_key(name: str, category: str) -> tuple[str, str]:
    return " ".join(name.split()).casefold(), " ".join(category.split()).casefold()


class MenuRepository:
    def __init__(self, engine: Engine, restaurants: RestaurantMenuRepository) -> None:
        self._engine = engine
        self._restaurants = restaurants

    def create_menu(self, name: str, brand: str | None = None) -> Menu:
        with Session(self._engine) as session, session.begin():
            row = _MenuRow(
                name=name.strip(), brand=brand.strip() if brand is not None else None
            )
            session.add(row)
            session.flush()
            return Menu.model_validate(row)

    def _require_restaurant(self, restaurant_id: int) -> None:
        if self._restaurants.get_restaurant(restaurant_id) is None:
            raise MenuResourceNotFound("Restaurant not found")

    @staticmethod
    def _require_menu(session: Session, menu_id: int) -> _MenuRow:
        if not SQLITE_INTEGER_MIN <= menu_id <= SQLITE_INTEGER_MAX:
            raise MenuResourceNotFound("Menu not found")
        menu = session.get(_MenuRow, menu_id)
        if menu is None:
            raise MenuResourceNotFound("Menu not found")
        return menu

    def list_menus(self) -> list[Menu]:
        with Session(self._engine) as session:
            rows = session.scalars(select(_MenuRow).order_by(_MenuRow.id))
            return [Menu.model_validate(row) for row in rows]

    def is_served_at_any(self, menu_id: int, restaurant_ids: Iterable[int]) -> bool:
        if not SQLITE_INTEGER_MIN <= menu_id <= SQLITE_INTEGER_MAX:
            return False
        query = select(_RestaurantMenuRow.menu_id).where(
            _RestaurantMenuRow.menu_id == menu_id,
            _RestaurantMenuRow.restaurant_id.in_(restaurant_ids),
        )
        with Session(self._engine) as session:
            return session.scalars(query).first() is not None

    def assign_menu_to_restaurant(self, restaurant_id: int, menu_id: int) -> None:
        self._require_restaurant(restaurant_id)
        with Session(self._engine) as session:
            self._require_menu(session, menu_id)
            session.add(_RestaurantMenuRow(restaurant_id=restaurant_id, menu_id=menu_id))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                if session.get(_RestaurantMenuRow, (restaurant_id, menu_id)) is None:
                    raise

    def unassign_menu_from_restaurant(self, restaurant_id: int, menu_id: int) -> None:
        self._require_restaurant(restaurant_id)
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            self._require_menu(session, menu_id)
            assignment = session.get(_RestaurantMenuRow, (restaurant_id, menu_id))
            if assignment is None:
                return

            pending_bill = (
                select(_OrderRow.id)
                .join(_OrderBillRow)
                .join(_OrderItemRow, _OrderItemRow.order_id == _OrderRow.id)
                .join(_MenuItemRow, _MenuItemRow.id == _OrderItemRow.menu_item_id)
                .outerjoin(_OrderPaymentRow, _OrderPaymentRow.order_id == _OrderRow.id)
                .where(
                    _OrderRow.restaurant_id == restaurant_id,
                    _OrderRow.status == OrderStatus.CHECKED_OUT,
                    _OrderBillRow.amount_due != "0.00",
                    _OrderPaymentRow.order_id.is_(None),
                    _MenuItemRow.menu_id == menu_id,
                    _OrderItemRow.removed.is_(False),
                )
                .limit(1)
            )
            if session.scalars(pending_bill).first() is not None:
                raise PendingMenuBill("Menu has an unpaid bill")

            session.delete(assignment)

    def list_menus_by_restaurant(self, restaurant_id: int) -> list[Menu]:
        self._require_restaurant(restaurant_id)
        query = (
            select(_MenuRow)
            .join(_RestaurantMenuRow)
            .where(_RestaurantMenuRow.restaurant_id == restaurant_id)
            .order_by(_MenuRow.id)
        )
        with Session(self._engine) as session:
            return [Menu.model_validate(row) for row in session.scalars(query)]

    def add_menu_item(self, menu_id: int, item: MenuItemInput) -> MenuItem:
        with Session(self._engine) as session, session.begin():
            self._require_menu(session, menu_id)
            row = _MenuItemRow(menu_id=menu_id, **item.model_dump())
            session.add(row)
            session.flush()
            return MenuItem.model_validate(row)

    def get_menu_with_items(self, menu_id: int, *, include_discontinued: bool = False) -> MenuWithItems:
        with Session(self._engine) as session:
            menu = self._require_menu(session, menu_id)
            query = (
                select(_MenuItemRow)
                .where(_MenuItemRow.menu_id == menu_id)
                .order_by(_MenuItemRow.id)
            )
            if not include_discontinued:
                query = query.where(_MenuItemRow.is_discontinued.is_(False))
            return MenuWithItems(
                id=menu.id,
                name=menu.name,
                brand=menu.brand,
                items=[MenuItem.model_validate(row) for row in session.scalars(query)],
            )

    def get_order_item_names(self, order_id: int) -> dict[int, str]:
        query = (
            select(_MenuItemRow.id, _MenuItemRow.name)
            .join(_OrderItemRow, _OrderItemRow.menu_item_id == _MenuItemRow.id)
            .where(_OrderItemRow.order_id == order_id, _OrderItemRow.removed.is_(False))
            .distinct()
        )
        with Session(self._engine) as session:
            return dict(session.execute(query).all())

    @staticmethod
    def lock_order_prices(
        session: Session, restaurant_id: int, item_ids: set[int]
    ) -> dict[int, dict[str, int]]:
        query = (
            select(_MenuItemRow.id, _MenuItemRow.prices)
            .join(_RestaurantMenuRow, _RestaurantMenuRow.menu_id == _MenuItemRow.menu_id)
            .where(
                _RestaurantMenuRow.restaurant_id == restaurant_id,
                _MenuItemRow.id.in_(item_ids),
                _MenuItemRow.is_discontinued.is_(False),
            )
            .order_by(_MenuItemRow.id)
            .with_for_update(of=_MenuItemRow)
        )
        return {item_id: prices for item_id, prices in session.execute(query)}

    def save_menu_items(
        self, menu_id: int, entries: list[MenuItemBatchEntry]
    ) -> MenuItemBatchResult:
        """Create and replace items on one menu in a single transaction, skipping duplicates."""
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            self._require_menu(session, menu_id)

            ids = {entry.id for entry in entries if entry.id is not None}
            existing = {
                row.id: row
                for row in session.scalars(
                    select(_MenuItemRow)
                    .where(_MenuItemRow.id.in_(ids))
                    .order_by(_MenuItemRow.id)
                    .with_for_update()
                )
            }

            errors: list[tuple[int, str]] = []
            seen: set[int] = set()
            for index, entry in enumerate(entries):
                if entry.id is None:
                    continue
                if entry.id in seen:
                    errors.append((index, f"Item {entry.id} appears more than once"))
                elif (row := existing.get(entry.id)) is None or row.menu_id != menu_id or row.is_discontinued:
                    errors.append((index, f"Item {entry.id} is not on this menu"))
                seen.add(entry.id)
            if errors:
                raise MenuItemBatchRejected(errors)

            updates = {
                entry.id: entry.model_dump(exclude={"id"})
                for entry in entries
                if entry.id is not None
            }
            changed_item_names = {
                item_id: existing[item_id].name
                for item_id, changes in updates.items()
                if any(getattr(existing[item_id], field) != value for field, value in changes.items())
            }
            reject_active_menu_item_changes(session, changed_item_names)

            for item_id, changes in updates.items():
                for field, value in changes.items():
                    setattr(existing[item_id], field, value)
            session.flush()

            # Compare new entries against the menu after applying the updates.
            taken = {
                _duplicate_key(name, category)
                for name, category in session.execute(
                    select(_MenuItemRow.name, _MenuItemRow.category).where(
                        _MenuItemRow.menu_id == menu_id,
                        _MenuItemRow.is_discontinued.is_(False),
                    )
                )
            }
            rows: list[_MenuItemRow] = []
            skipped: list[int] = []
            for index, entry in enumerate(entries):
                if entry.id is not None:
                    rows.append(existing[entry.id])
                    continue
                key = _duplicate_key(entry.name, entry.category)
                if key in taken:
                    skipped.append(index)
                    continue
                taken.add(key)
                row = _MenuItemRow(menu_id=menu_id, **entry.model_dump(exclude={"id"}))
                session.add(row)
                rows.append(row)
            session.flush()

            updated = len(ids)
            return MenuItemBatchResult(
                created=len(rows) - updated,
                updated=updated,
                skipped=skipped,
                items=[MenuItem.model_validate(row) for row in rows],
            )

    def update_menu_item(self, item_id: int, changes: MenuItemUpdate) -> MenuItem:
        if not SQLITE_INTEGER_MIN <= item_id <= SQLITE_INTEGER_MAX:
            raise MenuResourceNotFound("Menu item not found")
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            row = session.get(_MenuItemRow, item_id, with_for_update=True)
            if row is None:
                raise MenuResourceNotFound("Menu item not found")

            menu_id = changes.get("menu_id")
            if menu_id is not None:
                self._require_menu(session, menu_id)
            if any(getattr(row, field) != value for field, value in changes.items()):
                reject_active_menu_item_changes(session, {item_id: row.name})

            for field, value in changes.items():
                setattr(row, field, value)
            return MenuItem.model_validate(row)
