from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import CheckConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


_MIN_SQLITE_INTEGER = -(2**63)
_MAX_SQLITE_INTEGER = 2**63 - 1


class _RestaurantFields(BaseModel):
    name: str
    location: str
    table_count: int = Field(ge=0, le=_MAX_SQLITE_INTEGER, strict=True)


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


class _Base(DeclarativeBase):
    pass


class _RestaurantRow(_Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("table_count >= 0", name="ck_restaurants_table_count"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    location: Mapped[str]
    table_count: Mapped[int]


class RestaurantMenuRepository:
    def __init__(self, database_url: str) -> None:
        self._engine = create_engine(database_url)

    def initialize(self) -> None:
        _Base.metadata.create_all(self._engine)

    def close(self) -> None:
        self._engine.dispose()

    def create_restaurant(
        self, name: str, location: str, table_count: int
    ) -> Restaurant:
        with Session(self._engine) as session, session.begin():
            row = _RestaurantRow(name=name, location=location, table_count=table_count)
            session.add(row)
            session.flush()
            return Restaurant.model_validate(row)

    def list_restaurants(self) -> list[Restaurant]:
        with Session(self._engine) as session:
            rows = session.scalars(select(_RestaurantRow).order_by(_RestaurantRow.id))
            return [Restaurant.model_validate(row) for row in rows]

    def get_restaurant(self, restaurant_id: int) -> Restaurant | None:
        if not _MIN_SQLITE_INTEGER <= restaurant_id <= _MAX_SQLITE_INTEGER:
            return None

        with Session(self._engine) as session:
            row = session.get(_RestaurantRow, restaurant_id)
            if row is None:
                return None
            return Restaurant.model_validate(row)
