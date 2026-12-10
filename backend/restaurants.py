from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import CheckConstraint, Engine, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN, create_database_engine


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
        self, restaurant_id: int, name: str, location: str, table_count: int
    ) -> Restaurant | None:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return None
        with Session(self._engine) as session, session.begin():
            row = session.get(_RestaurantRow, restaurant_id)
            if row is None:
                return None
            row.name, row.location, row.table_count = name.strip(), location.strip(), table_count
            return Restaurant.model_validate(row)

    def list_restaurants(self) -> list[Restaurant]:
        with Session(self._engine) as session:
            rows = session.scalars(select(_RestaurantRow).order_by(_RestaurantRow.id))
            return [Restaurant.model_validate(row) for row in rows]

    @staticmethod
    def lock_restaurant(session: Session, restaurant_id: int) -> Restaurant | None:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return None
        row = session.get(_RestaurantRow, restaurant_id, with_for_update=True)
        return Restaurant.model_validate(row) if row is not None else None

    def get_restaurant(self, restaurant_id: int) -> Restaurant | None:
        if not SQLITE_INTEGER_MIN <= restaurant_id <= SQLITE_INTEGER_MAX:
            return None

        with Session(self._engine) as session:
            row = session.get(_RestaurantRow, restaurant_id)
            if row is None:
                return None
            return Restaurant.model_validate(row)
