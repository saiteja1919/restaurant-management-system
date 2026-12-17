import re
from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated

from pydantic import (
    model_validator,
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
    with_config,
)
from sqlalchemy import JSON, BigInteger, CheckConstraint, Engine, ForeignKey, delete, false, inspect, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from typing_extensions import TypedDict

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN, lock_sqlite_writer
from orders import (
    OrderConflict,
    _OrderItemRow,
    _OrderRow,
    active_orders_query,
    reject_active_menu_item_changes,
)
from restaurants import RestaurantMenuRepository


class MenuNameInput(BaseModel):
    name: str = Field(pattern=r"\S")


class MenuInput(MenuNameInput):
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


_RestaurantPrices = Annotated[
    dict[Annotated[int, Field(ge=SQLITE_INTEGER_MIN, le=SQLITE_INTEGER_MAX)], dict[str, _PriceInPaise]],
    Field(max_length=500),
]


@with_config(ConfigDict(extra="forbid"))
class MenuItemUpdate(TypedDict, total=False):
    menu_id: Annotated[int, Field(strict=True)] | None
    is_discontinued: Annotated[bool, Field(strict=True)]
    # False while the item is off the default menu but still sold at restaurants that had it.
    in_default: Annotated[bool, Field(strict=True)]
    # Each listed restaurant's own prices by portion; a portion left out sells at the menu price there.
    restaurant_prices: _RestaurantPrices
    name: _ItemText
    category: _ItemText
    image_url: str | None
    description: str | None
    prices: _PortionPrices


def _format_prices(prices: dict[str, int]) -> dict[str, str]:
    return {label: f"{paise // 100}.{paise % 100:02d}" for label, paise in prices.items()}


class MenuItem(_MenuItemFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_id: int | None
    in_default: bool = True
    is_discontinued: bool = False
    prices: dict[str, int]

    @field_serializer("prices", when_used="json")
    def serialize_prices(self, prices: dict[str, int]) -> dict[str, str]:
        return _format_prices(prices)


class RestaurantItemStatus(StrEnum):
    AVAILABLE = "available"
    OUT_OF_STOCK = "out_of_stock"
    DISCONTINUED = "discontinued"


class MenuItemValues(_MenuItemFields):
    """An item's values on its menu, shared by every restaurant that has not changed them."""

    prices: dict[str, int]

    @field_serializer("prices", when_used="json")
    def serialize_prices(self, prices: dict[str, int]) -> dict[str, str]:
        return _format_prices(prices)


CUSTOMIZABLE_FIELDS = ("name", "category", "description", "image_url")


class RestaurantMenuItem(MenuItem):
    """A menu item as one restaurant sells it: its fields are that restaurant's values."""

    menu_name: str
    status: RestaurantItemStatus
    menu_values: MenuItemValues = Field(description="The item as its menu has it, before this restaurant's changes")
    customized: list[str] = Field(description="Fields this restaurant has changed: name, category, description, image_url, prices")
    price_overrides: dict[str, int] = Field(description="Portions this restaurant sells at its own price")

    @field_serializer("price_overrides", when_used="json")
    def serialize_price_overrides(self, prices: dict[str, int]) -> dict[str, str]:
        return _format_prices(prices)


class RestaurantItemInput(_MenuItemFields):
    """The item as this restaurant should sell it. Values equal to the menu's follow the menu from then on.

    A menu portion left out of `prices` uses the menu price. A portion the menu lacks is sold only at this restaurant,
    and leaving it out stops selling it there.
    """

    prices: Annotated[dict[str, _PriceInPaise], AfterValidator(_normalize_portion_labels)]


class RestaurantItemStatusInput(BaseModel):
    status: RestaurantItemStatus



class InvalidRestaurantItem(ValueError):
    pass


class MenuWithItems(Menu):
    items: list[MenuItem]


MAX_BATCH_ITEMS = 1000

_ItemId = Annotated[
    int, Field(strict=True, ge=SQLITE_INTEGER_MIN, le=SQLITE_INTEGER_MAX)
]


_RestaurantIds = Annotated[list[_ItemId], Field(min_length=1, max_length=500)]


class RestaurantsItemInput(RestaurantItemInput):
    """The same version of an item for each listed restaurant."""

    restaurant_ids: _RestaurantIds


class RestaurantsItemStatusInput(RestaurantItemStatusInput):
    restaurant_ids: Annotated[list[_ItemId], Field(max_length=500)]
    in_default: bool | None = Field(
        None, description="False also takes the item off the default menu; restaurants not listed keep selling it"
    )

    @model_validator(mode="after")
    def _names_somewhere(self) -> "RestaurantsItemStatusInput":
        if not self.restaurant_ids and self.in_default is None:
            raise ValueError("Choose the default menu or at least one restaurant")
        return self


class NewMenuItem(MenuItemInput):
    only_at: Annotated[list[_ItemId], Field(max_length=500)] | None = Field(
        None,
        description="Sell the item only at these restaurants; the menu's other restaurants get it discontinued. "
        "An empty list adds it to the default menu only.",
    )
    restaurant_prices: _RestaurantPrices | None = Field(
        None, description="Each listed restaurant's own prices by portion; others sell at the menu prices"
    )



class MenuItemBatchEntry(MenuItemInput):
    """A new item when `id` is omitted, otherwise a full replacement of that item."""

    id: _ItemId | None = None


class MenuItemBatch(BaseModel):
    items: Annotated[
        list[MenuItemBatchEntry], Field(min_length=1, max_length=MAX_BATCH_ITEMS)
    ]
    restaurant_ids: Annotated[list[_ItemId], Field(max_length=500)] | None = Field(
        None,
        description="Apply the rows only at these restaurants serving the menu. Leave out to apply them at every one.",
    )
    update_default: bool = Field(
        True,
        description="With `restaurant_ids`, also change the menu itself. The restaurants not listed keep what they sell now.",
    )


class MenuItemBatchResult(BaseModel):
    created: int
    updated: int
    skipped: list[int] = Field(
        description="Zero-based indexes of new entries skipped because of a duplicate name and category"
    )
    items: list[MenuItem]


class MenuItemBatchRejected(ValueError):
    """Raised when batch entries cannot be saved; nothing in the batch is saved."""

    def __init__(self, errors: list[tuple[int, str]], field: str = "id") -> None:
        super().__init__("; ".join(message for _, message in errors))
        self.errors = errors
        self.field = field


class _MenuRow(Base):
    __tablename__ = "menus"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    brand: Mapped[str | None]
    is_archived: Mapped[bool] = mapped_column(server_default=false())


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
    in_default: Mapped[bool] = mapped_column(server_default=true())
    name: Mapped[str]
    category: Mapped[str]
    image_url: Mapped[str | None]
    description: Mapped[str | None]
    prices: Mapped[dict[str, int]] = mapped_column(JSON)


class _RestaurantItemPriceRow(Base):
    """A restaurant's own price for one portion of a menu item it serves."""

    __tablename__ = "restaurant_item_prices"
    __table_args__ = (CheckConstraint("price_paise >= 0", name="ck_restaurant_item_prices_price"),)

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), primary_key=True)
    portion: Mapped[str] = mapped_column(primary_key=True)
    price_paise: Mapped[int] = mapped_column(BigInteger)


class _RestaurantItemRow(Base):
    """How one restaurant sells an item from a menu it serves. A null field uses the menu's value."""

    __tablename__ = "restaurant_menu_items"
    __table_args__ = (
        CheckConstraint(
            "status IN ('available', 'out_of_stock', 'discontinued')", name="ck_restaurant_menu_items_status"
        ),
    )

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), primary_key=True)
    name: Mapped[str | None]
    category: Mapped[str | None]
    # An empty string means "none here" even when the menu has one.
    description: Mapped[str | None]
    image_url: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default=RestaurantItemStatus.AVAILABLE.value)

    def is_default(self) -> bool:
        return self.status == RestaurantItemStatus.AVAILABLE and all(
            getattr(self, field) is None for field in CUSTOMIZABLE_FIELDS
        )


def _forget(session: Session, own: _RestaurantItemRow) -> None:
    """Drop a row that holds nothing but defaults, whether or not it was saved yet."""
    if inspect(own).persistent:
        session.delete(own)
    else:
        session.expunge(own)


def _restaurant_rows(
    session: Session, restaurant_id: int, item_ids: Iterable[int] | None = None
) -> dict[int, _RestaurantItemRow]:
    query = select(_RestaurantItemRow).where(_RestaurantItemRow.restaurant_id == restaurant_id)
    if item_ids is not None:
        query = query.where(_RestaurantItemRow.menu_item_id.in_(list(item_ids)))
    return {row.menu_item_id: row for row in session.scalars(query)}


def _price_overrides(
    session: Session, restaurant_id: int, item_ids: Iterable[int] | None = None
) -> dict[int, dict[str, int]]:
    query = select(_RestaurantItemPriceRow).where(_RestaurantItemPriceRow.restaurant_id == restaurant_id)
    if item_ids is not None:
        query = query.where(_RestaurantItemPriceRow.menu_item_id.in_(list(item_ids)))
    overrides: dict[int, dict[str, int]] = {}
    for row in session.scalars(query):
        overrides.setdefault(row.menu_item_id, {})[row.portion] = row.price_paise
    return overrides


def _drop_overrides_for_missing_portions(
    session: Session, items: Iterable[tuple[_MenuItemRow, Iterable[str]]]
) -> None:
    """A portion removed from the menu takes its restaurant prices with it. Portions only a restaurant sells stay."""
    for item, old_portions in items:
        removed = [portion for portion in old_portions if portion not in item.prices]
        if removed:
            session.execute(
                delete(_RestaurantItemPriceRow).where(
                    _RestaurantItemPriceRow.menu_item_id == item.id,
                    _RestaurantItemPriceRow.portion.in_(removed),
                )
            )


def _restaurant_prices(menu_prices: dict[str, int], own: dict[str, int]) -> dict[str, int]:
    """What a restaurant charges: the menu's portions at its own or the menu price, then portions only it sells."""
    return {portion: own.get(portion, price) for portion, price in menu_prices.items()} | {
        portion: price for portion, price in own.items() if portion not in menu_prices
    }


def _menu_label(menu_prices: dict[str, int], label: str) -> str:
    """The menu's spelling of a portion label, ignoring case, or the label itself for a portion the menu lacks."""
    return next((portion for portion in menu_prices if portion.casefold() == label.casefold()), label)


def _follow_menu_changes(
    session: Session, item: _MenuItemRow, old_values: dict[str, object], old_prices: dict[str, int]
) -> None:
    """A change made for all restaurants replaces what each restaurant changed in those same details.

    Details nobody edited keep each restaurant's own value, and stock states stay as they are.
    """
    changed = [field for field in CUSTOMIZABLE_FIELDS if old_values[field] != getattr(item, field)]
    if changed:
        for own in session.scalars(select(_RestaurantItemRow).where(_RestaurantItemRow.menu_item_id == item.id)):
            for field in changed:
                setattr(own, field, None)
            if own.is_default():
                session.delete(own)
    repriced = [portion for portion, price in item.prices.items() if old_prices.get(portion) != price]
    if repriced:
        session.execute(
            delete(_RestaurantItemPriceRow).where(
                _RestaurantItemPriceRow.menu_item_id == item.id,
                _RestaurantItemPriceRow.portion.in_(repriced),
            )
        )


def _snapshot(item: _MenuItemRow) -> tuple[dict[str, object], dict[str, int]]:
    return {field: getattr(item, field) for field in CUSTOMIZABLE_FIELDS}, dict(item.prices)


def migrate_archived_menus(engine: Engine) -> None:
    with engine.begin() as connection:
        if all(column["name"] != "is_archived" for column in inspect(connection).get_columns("menus")):
            connection.exec_driver_sql("ALTER TABLE menus ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT FALSE")


def migrate_menu_items(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        if all(column["name"] != "is_discontinued" for column in inspect(connection).get_columns("menu_items")):
            connection.exec_driver_sql("ALTER TABLE menu_items ADD COLUMN is_discontinued BOOLEAN NOT NULL DEFAULT 0")
        if all(column["name"] != "in_default" for column in inspect(connection).get_columns("menu_items")):
            connection.exec_driver_sql("ALTER TABLE menu_items ADD COLUMN in_default BOOLEAN NOT NULL DEFAULT 1")
        # An earlier development build kept "not sold here" items in their own table.
        if inspect(connection).has_table("restaurant_unsold_items"):
            connection.exec_driver_sql(
                "INSERT OR REPLACE INTO restaurant_menu_items (restaurant_id, menu_item_id, status) "
                "SELECT restaurant_id, menu_item_id, 'discontinued' FROM restaurant_unsold_items"
            )
            connection.exec_driver_sql("DROP TABLE restaurant_unsold_items")


class MenuResourceNotFound(LookupError):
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

    def rename_menu(self, menu_id: int, name: str) -> Menu:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            menu = self._require_menu(session, menu_id, for_update=True)
            menu.name = name.strip()
            return Menu.model_validate(menu)

    def delete_menu(self, menu_id: int) -> None:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            menu = self._require_menu(session, menu_id, for_update=True)
            # Orders lock these same items before saving new lines.
            items = list(session.scalars(
                select(_MenuItemRow)
                .where(_MenuItemRow.menu_id == menu_id)
                .order_by(_MenuItemRow.id)
                .with_for_update()
            ))
            reject_active_menu_item_changes(session, {item.id: item.name for item in items})
            for item in items:
                item.is_discontinued = True
            session.execute(delete(_RestaurantMenuRow).where(_RestaurantMenuRow.menu_id == menu_id))
            menu.is_archived = True

    def _require_restaurant(self, restaurant_id: int) -> None:
        if self._restaurants.get_restaurant(restaurant_id) is None:
            raise MenuResourceNotFound("Restaurant not found")

    @staticmethod
    def _require_menu(session: Session, menu_id: int, *, for_update: bool = False) -> _MenuRow:
        if not SQLITE_INTEGER_MIN <= menu_id <= SQLITE_INTEGER_MAX:
            raise MenuResourceNotFound("Menu not found")
        menu = session.get(_MenuRow, menu_id, with_for_update=for_update)
        if menu is None or menu.is_archived:
            raise MenuResourceNotFound("Menu not found")
        return menu

    def list_menus(self) -> list[Menu]:
        with Session(self._engine) as session:
            rows = session.scalars(select(_MenuRow).where(_MenuRow.is_archived.is_(False)).order_by(_MenuRow.id))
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
        with Session(self._engine) as session:
            lock_sqlite_writer(session)
            if self._restaurants.lock_restaurant(session, restaurant_id) is None:
                raise MenuResourceNotFound("Restaurant not found")
            self._require_menu(session, menu_id, for_update=True)
            # Items taken off the default menu are not sold at a restaurant that gets the menu later.
            off_default = list(
                session.scalars(
                    select(_MenuItemRow.id).where(
                        _MenuItemRow.menu_id == menu_id,
                        _MenuItemRow.in_default.is_(False),
                        _MenuItemRow.is_discontinued.is_(False),
                    )
                )
            )
            session.add(_RestaurantMenuRow(restaurant_id=restaurant_id, menu_id=menu_id))
            session.add_all(
                _RestaurantItemRow(
                    restaurant_id=restaurant_id, menu_item_id=item_id, status=RestaurantItemStatus.DISCONTINUED.value
                )
                for item_id in off_default
            )
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                if session.get(_RestaurantMenuRow, (restaurant_id, menu_id)) is None:
                    raise

    def unassign_menu_from_restaurant(self, restaurant_id: int, menu_id: int) -> None:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            # Order creation and item additions hold the same lock while checking menu availability.
            if self._restaurants.lock_restaurant(session, restaurant_id) is None:
                raise MenuResourceNotFound("Restaurant not found")
            self._require_menu(session, menu_id)
            assignment = session.get(_RestaurantMenuRow, (restaurant_id, menu_id))
            if assignment is None:
                return

            active_order = (
                active_orders_query()
                .join(_OrderItemRow, _OrderItemRow.order_id == _OrderRow.id)
                .join(_MenuItemRow, _MenuItemRow.id == _OrderItemRow.menu_item_id)
                .where(
                    _OrderRow.restaurant_id == restaurant_id,
                    _MenuItemRow.menu_id == menu_id,
                    _OrderItemRow.removed.is_(False),
                )
                .with_only_columns(_OrderRow.id)
                .limit(1)
            )
            if session.scalar(active_order) is not None:
                raise OrderConflict("This menu is in use by an in-progress order or an unpaid bill at this restaurant.")

            session.delete(assignment)
            # This restaurant's changes to the menu's items would otherwise return if the menu is assigned again.
            menu_item_ids = select(_MenuItemRow.id).where(_MenuItemRow.menu_id == menu_id)
            for table in (_RestaurantItemPriceRow, _RestaurantItemRow):
                session.execute(
                    delete(table).where(table.restaurant_id == restaurant_id, table.menu_item_id.in_(menu_item_ids))
                )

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

    def add_menu_item(self, menu_id: int, item: MenuItemInput, only_at: Iterable[int] | None = None) -> MenuItem:
        """Add an item to a menu. With `only_at`, the other restaurants serving the menu get it as discontinued."""
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            self._require_menu(session, menu_id, for_update=True)
            row = _MenuItemRow(menu_id=menu_id, **item.model_dump(exclude={"only_at", "restaurant_prices"}))
            session.add(row)
            session.flush()
            if getattr(item, "restaurant_prices", None):
                self._set_restaurant_prices(session, row.id, item.restaurant_prices)
            if only_at is not None:
                serving = set(
                    session.scalars(select(_RestaurantMenuRow.restaurant_id).where(_RestaurantMenuRow.menu_id == menu_id))
                )
                wanted = set(only_at)
                if not wanted <= serving:
                    raise InvalidRestaurantItem("Choose restaurants that serve this menu")
                session.add_all(
                    _RestaurantItemRow(
                        restaurant_id=restaurant_id, menu_item_id=row.id, status=RestaurantItemStatus.DISCONTINUED.value
                    )
                    for restaurant_id in sorted(serving - wanted)
                )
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
        """The restaurant's prices for items it sells. Raises when one of them is out of stock here."""
        query = (
            select(_MenuItemRow)
            .join(_RestaurantMenuRow, _RestaurantMenuRow.menu_id == _MenuItemRow.menu_id)
            .where(
                _RestaurantMenuRow.restaurant_id == restaurant_id,
                _MenuItemRow.id.in_(item_ids),
                _MenuItemRow.is_discontinued.is_(False),
            )
            .order_by(_MenuItemRow.id)
            .with_for_update(of=_MenuItemRow)
        )
        rows = list(session.scalars(query))
        here = _restaurant_rows(session, restaurant_id, [row.id for row in rows])
        overrides = _price_overrides(session, restaurant_id, [row.id for row in rows])
        prices: dict[int, dict[str, int]] = {}
        for row in rows:
            own = here.get(row.id)
            if own is not None and own.status == RestaurantItemStatus.DISCONTINUED:
                continue
            if own is not None and own.status == RestaurantItemStatus.OUT_OF_STOCK:
                raise OrderConflict(f"{own.name or row.name} is out of stock.")
            prices[row.id] = _restaurant_prices(row.prices, overrides.get(row.id, {}))
        return prices

    def list_restaurant_menu_items(
        self, restaurant_id: int, *, include_discontinued: bool = False
    ) -> list[RestaurantMenuItem]:
        """Every item the restaurant sells, from all its menus, as the restaurant sells it."""
        self._require_restaurant(restaurant_id)
        query = (
            select(_MenuItemRow, _MenuRow.name)
            .join(_MenuRow, _MenuRow.id == _MenuItemRow.menu_id)
            .join(_RestaurantMenuRow, _RestaurantMenuRow.menu_id == _MenuItemRow.menu_id)
            .where(
                _RestaurantMenuRow.restaurant_id == restaurant_id,
                _MenuItemRow.is_discontinued.is_(False),
            )
            .order_by(_MenuItemRow.menu_id, _MenuItemRow.id)
        )
        with Session(self._engine) as session:
            rows = session.execute(query).all()
            here = _restaurant_rows(session, restaurant_id)
            overrides = _price_overrides(session, restaurant_id)
            items = [
                self._restaurant_item(row, menu_name, here.get(row.id), overrides.get(row.id, {}))
                for row, menu_name in rows
            ]
        return [item for item in items if include_discontinued or item.status != RestaurantItemStatus.DISCONTINUED]

    @staticmethod
    def _restaurant_item(
        row: _MenuItemRow, menu_name: str, own: _RestaurantItemRow | None, overrides: dict[str, int]
    ) -> RestaurantMenuItem:
        item = MenuItem.model_validate(row)
        own_prices = dict(overrides)
        values = {field: getattr(item, field) for field in CUSTOMIZABLE_FIELDS}
        customized = []
        for field in CUSTOMIZABLE_FIELDS:
            value = getattr(own, field) if own is not None else None
            if value is not None:
                values[field] = value or None
                customized.append(field)
        if own_prices:
            customized.append("prices")
        return RestaurantMenuItem(
            id=item.id,
            menu_id=item.menu_id,
            is_discontinued=item.is_discontinued,
            **values,
            prices=_restaurant_prices(item.prices, own_prices),
            menu_name=menu_name,
            status=own.status if own is not None else RestaurantItemStatus.AVAILABLE,
            menu_values=MenuItemValues(**item.model_dump(include={*CUSTOMIZABLE_FIELDS, "prices"})),
            customized=customized,
            price_overrides=own_prices,
        )

    def set_restaurant_item(self, restaurant_id: int, item_id: int, values: RestaurantItemInput) -> RestaurantMenuItem:
        """Change how one restaurant sells an item. Other restaurants and the menu are unchanged."""
        (item,) = self.set_restaurant_items([restaurant_id], item_id, values)
        return item

    def set_restaurant_items(
        self, restaurant_ids: Iterable[int], item_id: int, values: RestaurantItemInput
    ) -> list[RestaurantMenuItem]:
        """Give several restaurants the same version of an item, all or nothing."""
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            return [
                self._apply_values(session, restaurant_id, item_id, values)
                for restaurant_id in sorted(set(restaurant_ids))
            ]

    def _apply_values(
        self, session: Session, restaurant_id: int, item_id: int, values: RestaurantItemInput
    ) -> RestaurantMenuItem:
        row, menu_name, restaurant_name = self._lock_served_item(session, restaurant_id, item_id)

        # A portion the menu lacks is sold only at this restaurant.
        asked = {_menu_label(row.prices, portion): price for portion, price in values.prices.items()}

        own = session.get(_RestaurantItemRow, (restaurant_id, item_id))
        current_prices = _price_overrides(session, restaurant_id, [item_id]).get(item_id, {})
        before = self._restaurant_item(row, menu_name, own, current_prices)

        wanted_prices = {
            portion: price for portion, price in asked.items() if price != row.prices.get(portion)
        }
        wanted: dict[str, str | None] = {}
        for field in CUSTOMIZABLE_FIELDS:
            value = getattr(values, field)
            if field in ("description", "image_url"):
                value = (value or "").strip()
                menu_value = (getattr(row, field) or "").strip()
            else:
                menu_value = getattr(row, field)
            wanted[field] = None if value == menu_value else value

        if own is None:
            own = _RestaurantItemRow(restaurant_id=restaurant_id, menu_item_id=item_id, status=RestaurantItemStatus.AVAILABLE.value)
            session.add(own)
        for field, value in wanted.items():
            setattr(own, field, value)
        after = self._restaurant_item(row, menu_name, own, wanted_prices)
        if after.model_dump(exclude={"status"}) != before.model_dump(exclude={"status"}):
            self._reject_active_item_at_restaurant(session, restaurant_id, restaurant_name, row, "change")
        if own.is_default():
            _forget(session, own)

        session.execute(
            delete(_RestaurantItemPriceRow).where(
                _RestaurantItemPriceRow.restaurant_id == restaurant_id,
                _RestaurantItemPriceRow.menu_item_id == item_id,
            )
        )
        session.add_all(
            _RestaurantItemPriceRow(restaurant_id=restaurant_id, menu_item_id=item_id, portion=portion, price_paise=price)
            for portion, price in wanted_prices.items()
        )
        return after

    def set_item_status(
        self, restaurant_id: int, item_id: int, status: RestaurantItemStatus, *, can_see_discontinued: bool
    ) -> RestaurantMenuItem:
        """Mark an item available, out of stock or discontinued at one restaurant."""
        (item,) = self.set_item_statuses([restaurant_id], item_id, status, can_see_discontinued=can_see_discontinued)
        return item

    def set_item_statuses(
        self,
        restaurant_ids: Iterable[int],
        item_id: int,
        status: RestaurantItemStatus,
        *,
        can_see_discontinued: bool,
        in_default: bool | None = None,
    ) -> list[RestaurantMenuItem]:
        """Set an item's state at several restaurants, all or nothing. `in_default` also puts it on or off the default menu."""
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            items = [
                self._apply_status(session, restaurant_id, item_id, status, can_see_discontinued)
                for restaurant_id in sorted(set(restaurant_ids))
            ]
            if in_default is not None:
                row = session.get(_MenuItemRow, item_id, with_for_update=True) if SQLITE_INTEGER_MIN <= item_id <= SQLITE_INTEGER_MAX else None
                if row is None or row.is_discontinued:
                    raise MenuResourceNotFound("Menu item not found")
                row.in_default = in_default
            return items

    def _apply_status(
        self, session: Session, restaurant_id: int, item_id: int, status: RestaurantItemStatus, can_see_discontinued: bool
    ) -> RestaurantMenuItem:
        row, menu_name, restaurant_name = self._lock_served_item(session, restaurant_id, item_id)
        own = session.get(_RestaurantItemRow, (restaurant_id, item_id))
        current = RestaurantItemStatus(own.status) if own is not None else RestaurantItemStatus.AVAILABLE
        if current == RestaurantItemStatus.DISCONTINUED and not can_see_discontinued:
            raise MenuResourceNotFound("Menu item not found")
        if status == RestaurantItemStatus.DISCONTINUED and current != status:
            self._reject_active_item_at_restaurant(session, restaurant_id, restaurant_name, row, "discontinue")

        if own is None:
            own = _RestaurantItemRow(restaurant_id=restaurant_id, menu_item_id=item_id)
            session.add(own)
        own.status = status.value
        overrides = _price_overrides(session, restaurant_id, [item_id]).get(item_id, {})
        item = self._restaurant_item(row, menu_name, own, overrides)
        if own.is_default():
            _forget(session, own)
        return item

    def _lock_served_item(self, session: Session, restaurant_id: int, item_id: int) -> tuple[_MenuItemRow, str, str]:
        """Lock the restaurant and an active item on one of its menus. Returns the item, menu name and restaurant name."""
        if not SQLITE_INTEGER_MIN <= item_id <= SQLITE_INTEGER_MAX:
            raise MenuResourceNotFound("Menu item not found")
        restaurant = self._restaurants.lock_restaurant(session, restaurant_id)
        if restaurant is None:
            raise MenuResourceNotFound("Restaurant not found")
        found = session.execute(
            select(_MenuItemRow, _MenuRow.name)
            .join(_MenuRow, _MenuRow.id == _MenuItemRow.menu_id)
            .join(_RestaurantMenuRow, _RestaurantMenuRow.menu_id == _MenuItemRow.menu_id)
            .where(
                _RestaurantMenuRow.restaurant_id == restaurant_id,
                _MenuItemRow.id == item_id,
                _MenuItemRow.is_discontinued.is_(False),
            )
            .with_for_update(of=_MenuItemRow)
        ).first()
        if found is None:
            raise MenuResourceNotFound(f"{restaurant.name} does not serve this item")
        return found[0], found[1], restaurant.name

    @staticmethod
    def _reject_active_item_at_restaurant(
        session: Session, restaurant_id: int, restaurant_name: str, row: _MenuItemRow, action: str
    ) -> None:
        query = (
            active_orders_query()
            .join(_OrderItemRow, _OrderItemRow.order_id == _OrderRow.id)
            .where(
                _OrderRow.restaurant_id == restaurant_id,
                _OrderItemRow.menu_item_id == row.id,
                _OrderItemRow.removed.is_(False),
            )
            .with_only_columns(_OrderRow.id)
            .limit(1)
        )
        if session.scalar(query) is not None:
            raise OrderConflict(
                f"Cannot {action} “{row.name}” at {restaurant_name} while it is on an in-progress order or an unpaid bill there."
            )

    def save_menu_items(
        self,
        menu_id: int,
        entries: list[MenuItemBatchEntry],
        restaurant_ids: Iterable[int] | None = None,
        *,
        update_default: bool = True,
    ) -> MenuItemBatchResult:
        """Create and replace items on one menu in a single transaction, skipping duplicates.

        With `restaurant_ids`, updates reach only those restaurants, and new items are discontinued at the
        menu's other restaurants. `update_default=False` leaves the menu as it is and changes the listed
        restaurants' own versions; with it, the menu changes and the restaurants not listed keep what they sell.
        """
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            self._require_menu(session, menu_id, for_update=True)
            serving = set(
                session.scalars(select(_RestaurantMenuRow.restaurant_id).where(_RestaurantMenuRow.menu_id == menu_id))
            )
            if restaurant_ids is None:
                chosen, update_default = serving, True
            else:
                chosen = set(restaurant_ids)
                if not chosen <= serving:
                    raise InvalidRestaurantItem("Choose restaurants that serve this menu")
                if not chosen and not update_default:
                    raise InvalidRestaurantItem("Choose the default menu or at least one restaurant")
            others = sorted(serving - chosen)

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
            if update_default:
                self._update_menu_rows(session, existing, updates, others)
            else:
                self._update_restaurant_versions(session, entries, chosen)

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
            if others:
                session.add_all(
                    _RestaurantItemRow(
                        restaurant_id=restaurant_id, menu_item_id=row.id, status=RestaurantItemStatus.DISCONTINUED.value
                    )
                    for row in rows
                    if row.id not in ids
                    for restaurant_id in others
                )

            updated = len(ids)
            return MenuItemBatchResult(
                created=len(rows) - updated,
                updated=updated,
                skipped=skipped,
                items=[MenuItem.model_validate(row) for row in rows],
            )

    def _update_menu_rows(
        self,
        session: Session,
        existing: dict[int, _MenuItemRow],
        updates: dict[int, dict],
        keep_at: list[int],
    ) -> None:
        """Change the menu's items. The restaurants in `keep_at` go on selling them as they do now."""
        changed = {
            item_id: changes
            for item_id, changes in updates.items()
            if any(getattr(existing[item_id], field) != value for field, value in changes.items())
        }
        reject_active_menu_item_changes(session, {item_id: existing[item_id].name for item_id in changed})

        kept: dict[tuple[int, int], RestaurantMenuItem] = {}
        for restaurant_id in keep_at:
            here = _restaurant_rows(session, restaurant_id, changed)
            overrides = _price_overrides(session, restaurant_id, changed)
            for item_id in changed:
                kept[restaurant_id, item_id] = self._restaurant_item(
                    existing[item_id], "", here.get(item_id), overrides.get(item_id, {})
                )

        old_portions = {item_id: set(existing[item_id].prices) for item_id in updates}
        for item_id, changes in updates.items():
            before = _snapshot(existing[item_id])
            for field, value in changes.items():
                setattr(existing[item_id], field, value)
            _follow_menu_changes(session, existing[item_id], *before)
        _drop_overrides_for_missing_portions(session, ((existing[item_id], old_portions[item_id]) for item_id in updates))
        session.flush()

        for (restaurant_id, item_id), item in kept.items():
            row = existing[item_id]
            values = RestaurantItemInput.model_construct(
                name=item.name,
                category=item.category,
                description=item.description or "",
                image_url=item.image_url or "",
                # A portion removed from the menu cannot stay; a new one sells at the menu price; restaurant-only ones stay.
                prices={
                    portion: price
                    for portion, price in item.prices.items()
                    if portion in row.prices or portion not in old_portions[item_id]
                },
            )
            self._apply_values(session, restaurant_id, item_id, values)

    def _update_restaurant_versions(
        self, session: Session, entries: list[MenuItemBatchEntry], restaurant_ids: set[int]
    ) -> None:
        """Give the listed restaurants each row's values as their own version. The menu is unchanged."""
        errors: list[tuple[int, str]] = []
        for index, entry in enumerate(entries):
            if entry.id is None:
                continue
            values = RestaurantItemInput.model_construct(**entry.model_dump(exclude={"id"}))
            for restaurant_id in sorted(restaurant_ids):
                try:
                    self._apply_values(session, restaurant_id, entry.id, values)
                except InvalidRestaurantItem as error:
                    errors.append((index, str(error)))
                    break
        if errors:
            raise MenuItemBatchRejected(errors, field="prices")

    def update_menu_item(self, item_id: int, changes: MenuItemUpdate) -> MenuItem:
        if not SQLITE_INTEGER_MIN <= item_id <= SQLITE_INTEGER_MAX:
            raise MenuResourceNotFound("Menu item not found")
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            changes = dict(changes)
            restaurant_prices = changes.pop("restaurant_prices", None)
            menu_id = changes.get("menu_id")
            if menu_id is not None:
                # Take the target menu lock before the item lock, as deletion does.
                self._require_menu(session, menu_id, for_update=True)
            row = session.get(_MenuItemRow, item_id, with_for_update=True)
            if row is None:
                raise MenuResourceNotFound("Menu item not found")
            if row.menu_id is not None and row.menu_id != menu_id:
                self._require_menu(session, row.menu_id)
            # Taking an item off the default menu, or back on, changes nothing a restaurant sells.
            if any(getattr(row, field) != value for field, value in changes.items() if field != "in_default"):
                reject_active_menu_item_changes(session, {item_id: row.name})

            before = _snapshot(row)
            for field, value in changes.items():
                setattr(row, field, value)
            _follow_menu_changes(session, row, *before)
            if "prices" in changes:
                _drop_overrides_for_missing_portions(session, [(row, before[1])])
            if restaurant_prices:
                session.flush()
                self._set_restaurant_prices(session, item_id, restaurant_prices)
            return MenuItem.model_validate(row)

    def _set_restaurant_prices(self, session: Session, item_id: int, restaurant_prices: dict[int, dict[str, int]]) -> None:
        """Set each listed restaurant's own prices for an item. A price equal to the menu's follows the menu."""
        for restaurant_id, prices in sorted(restaurant_prices.items()):
            row, _, restaurant_name = self._lock_served_item(session, restaurant_id, item_id)
            unknown = [portion for portion in prices if portion not in row.prices]
            if unknown:
                raise InvalidRestaurantItem(f"{row.name} has no “{unknown[0]}” portion")
            wanted = {portion: price for portion, price in prices.items() if price != row.prices[portion]}
            current = {
                portion: price
                for portion, price in _price_overrides(session, restaurant_id, [item_id]).get(item_id, {}).items()
                if portion in row.prices
            }
            if wanted == current:
                continue
            self._reject_active_item_at_restaurant(session, restaurant_id, restaurant_name, row, "change")
            # Portions only this restaurant sells are not in the grid and stay as they are.
            session.execute(
                delete(_RestaurantItemPriceRow).where(
                    _RestaurantItemPriceRow.restaurant_id == restaurant_id,
                    _RestaurantItemPriceRow.menu_item_id == item_id,
                    _RestaurantItemPriceRow.portion.in_(list(row.prices)),
                )
            )
            session.add_all(
                _RestaurantItemPriceRow(restaurant_id=restaurant_id, menu_item_id=item_id, portion=portion, price_paise=price)
                for portion, price in wanted.items()
            )
