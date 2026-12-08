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
from sqlalchemy import JSON, Engine, ForeignKey, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from typing_extensions import TypedDict

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN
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
PriceInPaise = Annotated[
    int,
    Field(le=SQLITE_INTEGER_MAX),
    BeforeValidator(_parse_rupee_price, json_schema_input_type=str),
]
_PortionPrices = Annotated[
    dict[str, PriceInPaise], Field(min_length=1), AfterValidator(_normalize_portion_labels)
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
    name: _ItemText
    category: _ItemText
    image_url: str | None
    description: str | None
    prices: _PortionPrices


class MenuItem(_MenuItemFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_id: int | None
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
        description="Indexes of new entries not added because the menu already has an item "
        "with the same name and category"
    )
    items: list[MenuItem]


class MenuItemBatchRejected(ValueError):
    """Raised when batch entries cannot be saved; nothing in the batch is saved."""

    def __init__(self, errors: list[tuple[int, str]]) -> None:
        super().__init__("; ".join(message for _, message in errors))
        self.errors = errors


def _duplicate_key(name: str, category: str) -> tuple[str, str]:
    """Items with the same name and category are duplicates, ignoring case and extra spaces."""
    return " ".join(name.split()).casefold(), " ".join(category.split()).casefold()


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
    name: Mapped[str]
    category: Mapped[str]
    image_url: Mapped[str | None]
    description: Mapped[str | None]
    prices: Mapped[dict[str, int]] = mapped_column(JSON)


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

    def get_served_items(self, restaurant_id: int, item_ids: Iterable[int]) -> dict[int, MenuItem]:
        """The requested items that are on a menu assigned to this restaurant, by ID."""
        query = (
            select(_MenuItemRow)
            .join(_RestaurantMenuRow, _RestaurantMenuRow.menu_id == _MenuItemRow.menu_id)
            .where(
                _RestaurantMenuRow.restaurant_id == restaurant_id, _MenuItemRow.id.in_(item_ids)
            )
        )
        with Session(self._engine) as session:
            return {row.id: MenuItem.model_validate(row) for row in session.scalars(query)}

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

    def get_menu_with_items(self, menu_id: int) -> MenuWithItems:
        with Session(self._engine) as session:
            menu = self._require_menu(session, menu_id)
            query = (
                select(_MenuItemRow)
                .where(_MenuItemRow.menu_id == menu_id)
                .order_by(_MenuItemRow.id)
            )
            return MenuWithItems(
                id=menu.id,
                name=menu.name,
                brand=menu.brand,
                items=[MenuItem.model_validate(row) for row in session.scalars(query)],
            )

    def save_menu_items(
        self, menu_id: int, entries: list[MenuItemBatchEntry]
    ) -> MenuItemBatchResult:
        """Create and replace items on one menu in a single transaction, skipping duplicates."""
        with Session(self._engine) as session, session.begin():
            self._require_menu(session, menu_id)

            ids = {entry.id for entry in entries if entry.id is not None}
            existing = {
                row.id: row
                for row in session.scalars(
                    select(_MenuItemRow).where(_MenuItemRow.id.in_(ids))
                )
            }

            errors: list[tuple[int, str]] = []
            seen: set[int] = set()
            for index, entry in enumerate(entries):
                if entry.id is None:
                    continue
                if entry.id in seen:
                    errors.append((index, f"Item {entry.id} appears more than once"))
                elif (row := existing.get(entry.id)) is None or row.menu_id != menu_id:
                    errors.append((index, f"Item {entry.id} is not on this menu"))
                seen.add(entry.id)
            if errors:
                raise MenuItemBatchRejected(errors)

            # Replace first, so new entries are compared with the names the menu ends up with.
            for entry in entries:
                if entry.id is not None:
                    for field, value in entry.model_dump(exclude={"id"}).items():
                        setattr(existing[entry.id], field, value)
            session.flush()

            taken = {
                _duplicate_key(name, category)
                for name, category in session.execute(
                    select(_MenuItemRow.name, _MenuItemRow.category).where(
                        _MenuItemRow.menu_id == menu_id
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
            row = session.get(_MenuItemRow, item_id)
            if row is None:
                raise MenuResourceNotFound("Menu item not found")

            menu_id = changes.get("menu_id")
            if menu_id is not None:
                self._require_menu(session, menu_id)

            for field, value in changes.items():
                setattr(row, field, value)
            return MenuItem.model_validate(row)
