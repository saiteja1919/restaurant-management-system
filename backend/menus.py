from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, ForeignKey, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN
from restaurants import RestaurantMenuRepository


class MenuInput(BaseModel):
    name: str = Field(pattern=r"\S")
    brand: str | None = None


class Menu(MenuInput):
    model_config = ConfigDict(from_attributes=True)

    id: int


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


class MenuResourceNotFound(LookupError):
    pass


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

    def assign_menu_to_restaurant(self, restaurant_id: int, menu_id: int) -> None:
        self._require_restaurant(restaurant_id)
        if not SQLITE_INTEGER_MIN <= menu_id <= SQLITE_INTEGER_MAX:
            raise MenuResourceNotFound("Menu not found")

        with Session(self._engine) as session:
            if session.get(_MenuRow, menu_id) is None:
                raise MenuResourceNotFound("Menu not found")

            session.add(_RestaurantMenuRow(restaurant_id=restaurant_id, menu_id=menu_id))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                if session.get(_RestaurantMenuRow, (restaurant_id, menu_id)) is None:
                    raise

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
