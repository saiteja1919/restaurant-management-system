from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_serializer,
    field_validator,
    with_config,
)
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Engine,
    Enum as DatabaseEnum,
    ForeignKey,
    Index,
    Select,
    UniqueConstraint,
    and_,
    func,
    or_,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, joinedload, mapped_column, relationship
from typing_extensions import TypedDict

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN, lock_sqlite_writer
from restaurants import Restaurant, RestaurantMenuRepository

if TYPE_CHECKING:
    from menus import MenuRepository


class OrderStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    ABANDONED = "abandoned"
    CHECKED_OUT = "checked_out"


class PaymentMethod(StrEnum):
    CARD = "card"
    UPI = "upi"
    CASH = "cash"


_NonblankText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
_PositiveInteger = Annotated[int, Field(strict=True, gt=0, le=SQLITE_INTEGER_MAX)]


def _strip_optional_text(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


_OptionalText = Annotated[str | None, BeforeValidator(_strip_optional_text)]


class OrderItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_item_id: _PositiveInteger
    portion: _NonblankText
    quantity: _PositiveInteger


class OrderItemAddition(OrderItemInput):
    comment: _OptionalText = None


class OrderItemRemoval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: _OptionalText = None


class OrderItemQuantityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: _PositiveInteger


class OrderAbandonment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: _NonblankText


@with_config(ConfigDict(extra="forbid"))
class OrderCustomerUpdate(TypedDict, total=False):
    customer_name: _OptionalText
    customer_phone: _OptionalText
    customer_email: _OptionalText


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_name: _OptionalText = None
    customer_phone: _OptionalText = None
    customer_email: _OptionalText = None
    items: Annotated[list[OrderItemInput], Field(min_length=1)]


class OrderTableTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_number: _PositiveInteger


def _normalize_rupees(value: str) -> str:
    rupees, _, paise = value.partition(".")
    return f"{rupees.lstrip('0') or '0'}.{paise.ljust(2, '0')}"


_RupeeAmount = Annotated[
    str,
    StringConstraints(strict=True, pattern=r"^[0-9]+(?:\.[0-9]{1,2})?$"),
    AfterValidator(_normalize_rupees),
]


def _rupees_to_paise(amount: str) -> int:
    return int(amount.replace(".", ""))


def _format_rupees(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02d}"


class OrderCheckoutInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_total: _RupeeAmount
    amount_due: _RupeeAmount | None = None


class PromoCodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: _NonblankText
    discount: _RupeeAmount

    @field_validator("discount")
    @classmethod
    def validate_discount(cls, discount: str) -> str:
        if not 0 < _rupees_to_paise(discount) <= SQLITE_INTEGER_MAX:
            raise ValueError("Discount must be positive and within the supported rupee range")
        return discount


class BillPromoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: _NonblankText | None


class OrderPaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: PaymentMethod
    amount: _RupeeAmount

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, amount: str) -> str:
        if amount == "0.00":
            raise ValueError("Payment amount must be positive")
        return amount


class OrderItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_item_id: int
    portion: str
    quantity: int
    unit_price: int = Field(validation_alias="unit_price_paise")
    comment: str | None

    @field_serializer("unit_price", when_used="json")
    def serialize_unit_price(self, paise: int) -> str:
        return _format_rupees(paise)


class Order(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    type: Literal["takeaway", "dine_in"]
    status: OrderStatus
    pickup_number: int | None
    table_number: int | None
    customer_name: str | None
    customer_phone: str | None
    customer_email: str | None
    abandonment_reason: str | None
    created_at: datetime
    items: list[OrderItem]

    @field_validator("created_at")
    @classmethod
    def use_utc_for_naive_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class OrderBill(BaseModel):
    order_id: int
    total: str
    items: list[OrderItem]
    promo_code: str | None
    discount: str
    amount_due: str
    settled: bool


class BillAmounts(BaseModel):
    code: str | None
    total: str
    discount: str
    amount_due: str


class OrderPayment(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    order_id: int
    method: PaymentMethod
    amount: str


class TableOrderSummary(BaseModel):
    order_id: int
    table_number: int
    status: OrderStatus
    item_count: int
    total: str


class TableOrderBilling(BaseModel):
    order_id: int
    status: OrderStatus
    total: str
    promo_code: str | None
    discount: str
    amount_due: str
    settled: bool
    payment: OrderPayment | None


class _OrderRow(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "pickup_number"),
        Index("ix_orders_restaurant_table", "restaurant_id", "table_number"),
        CheckConstraint(
            "(type = 'takeaway' AND pickup_number IS NOT NULL AND table_number IS NULL) OR "
            "(type = 'dine_in' AND pickup_number IS NULL AND table_number IS NOT NULL AND table_number > 0)",
            name="ck_orders_type_and_lookup",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    type: Mapped[str] = mapped_column(default="takeaway")
    status: Mapped[OrderStatus] = mapped_column(
        DatabaseEnum(
            OrderStatus,
            values_callable=lambda statuses: [status.value for status in statuses],
            name="ck_orders_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        default=OrderStatus.IN_PROGRESS,
    )
    pickup_number: Mapped[int | None] = mapped_column(BigInteger)
    table_number: Mapped[int | None] = mapped_column(BigInteger)
    customer_name: Mapped[str | None]
    customer_phone: Mapped[str | None]
    customer_email: Mapped[str | None]
    promo_code: Mapped[str | None] = mapped_column(ForeignKey("promo_codes.code"))
    abandonment_reason: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    items: Mapped[list[_OrderItemRow]] = relationship(order_by="_OrderItemRow.id")
    bill: Mapped[_OrderBillRow | None] = relationship()


class _OrderBillRow(Base):
    __tablename__ = "order_bills"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    total: Mapped[str]
    discount: Mapped[str]
    amount_due: Mapped[str]


class _PromoCodeRow(Base):
    __tablename__ = "promo_codes"

    code: Mapped[str] = mapped_column(primary_key=True)
    discount_paise: Mapped[int] = mapped_column(BigInteger)


class _OrderPaymentRow(Base):
    __tablename__ = "order_payments"

    order_id: Mapped[int] = mapped_column(ForeignKey("order_bills.order_id"), primary_key=True)
    method: Mapped[PaymentMethod] = mapped_column(
        DatabaseEnum(
            PaymentMethod,
            values_callable=lambda methods: [method.value for method in methods],
            name="ck_order_payments_method",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        )
    )
    amount: Mapped[str]


class _OrderItemRow(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        CheckConstraint("unit_price_paise >= 0", name="ck_order_items_unit_price"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"), index=True)
    portion: Mapped[str]
    quantity: Mapped[int] = mapped_column(BigInteger)
    unit_price_paise: Mapped[int] = mapped_column(BigInteger)
    comment: Mapped[str | None]
    removed: Mapped[bool] = mapped_column(default=False)
    removal_comment: Mapped[str | None]


class _RestaurantPickupCounterRow(Base):
    __tablename__ = "restaurant_pickup_counters"

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)
    last_pickup_number: Mapped[int] = mapped_column(BigInteger)


class OrderResourceNotFound(LookupError):
    pass


class InvalidOrderItem(ValueError):
    pass


class InvalidTableNumber(ValueError):
    pass


class InvalidPromoCode(ValueError):
    pass


class InvalidCheckout(ValueError):
    pass


class OrderConflict(ValueError):
    pass


def reject_ordered_price_changes(session: Session, changed_portions: dict[int, set[str]]) -> None:
    changed_portions = {item_id: portions for item_id, portions in changed_portions.items() if portions}
    if not changed_portions:
        return

    query = (
        select(_OrderItemRow.menu_item_id, _OrderItemRow.portion)
        .join(_OrderRow)
        .where(
            _OrderRow.status == OrderStatus.IN_PROGRESS,
            _OrderItemRow.removed.is_(False),
            _OrderItemRow.menu_item_id.in_(changed_portions),
        )
        .distinct()
    )
    for item_id, portion in session.execute(query):
        if portion in changed_portions[item_id]:
            raise OrderConflict(
                f"Cannot change the price of portion '{portion}' for menu item {item_id} "
                "while it is used by an in-progress order"
            )


class OrderRepository:
    def __init__(self, engine: Engine, menus: MenuRepository) -> None:
        self._engine = engine
        self._menus = menus

    @staticmethod
    def _next_pickup_number(session: Session, restaurant_id: int) -> int:
        # The caller locks the restaurant before allocating its pickup number.
        counter = session.get(_RestaurantPickupCounterRow, restaurant_id)
        if counter is None:
            counter = _RestaurantPickupCounterRow(restaurant_id=restaurant_id, last_pickup_number=0)
            session.add(counter)
        counter.last_pickup_number += 1
        return counter.last_pickup_number

    @staticmethod
    def _make_order_item(item: OrderItemInput, menu_prices: dict[int, dict[str, int]]) -> _OrderItemRow:
        prices = menu_prices.get(item.menu_item_id)
        if prices is None:
            raise InvalidOrderItem(f"Menu item {item.menu_item_id} is unavailable at this restaurant")

        price = prices.get(item.portion)
        if price is None:
            raise InvalidOrderItem(
                f"Portion '{item.portion}' is unavailable for menu item {item.menu_item_id}"
            )

        return _OrderItemRow(
            menu_item_id=item.menu_item_id,
            portion=item.portion,
            quantity=item.quantity,
            unit_price_paise=price,
        )

    @staticmethod
    def _lock_restaurant(session: Session, restaurant_id: int) -> Restaurant:
        restaurant = RestaurantMenuRepository.lock_restaurant(session, restaurant_id)
        if restaurant is None:
            raise OrderResourceNotFound("Restaurant not found")
        return restaurant

    @staticmethod
    def _current_table_orders(restaurant_id: int) -> Select[tuple[_OrderRow]]:
        return (
            select(_OrderRow)
            .outerjoin(_OrderBillRow, _OrderBillRow.order_id == _OrderRow.id)
            .outerjoin(_OrderPaymentRow, _OrderPaymentRow.order_id == _OrderRow.id)
            .where(
                _OrderRow.restaurant_id == restaurant_id,
                _OrderRow.table_number.is_not(None),
                or_(
                    _OrderRow.status == OrderStatus.IN_PROGRESS,
                    and_(
                        _OrderRow.status == OrderStatus.CHECKED_OUT,
                        _OrderBillRow.amount_due != "0.00",
                        _OrderPaymentRow.order_id.is_(None),
                    ),
                ),
            )
        )

    def _require_available_table(
        self, session: Session, restaurant: Restaurant, table_number: int, moving_order_id: int | None = None
    ) -> None:
        if not 1 <= table_number <= restaurant.table_count:
            raise InvalidTableNumber("Table number is outside the restaurant's table count")

        # Creation and transfers both hold the restaurant lock before checking availability.
        query = (
            self._current_table_orders(restaurant.id)
            .where(_OrderRow.table_number == table_number)
            .with_only_columns(_OrderRow.id)
        )
        occupant_id = session.scalar(query)
        if occupant_id is not None and occupant_id != moving_order_id:
            raise OrderConflict("Table already has an active order")

    def place_order(self, restaurant_id: int, order: OrderInput, *, table_number: int | None = None) -> Order:
        with Session(self._engine) as session, session.begin():
            lock_sqlite_writer(session)
            restaurant = self._lock_restaurant(session, restaurant_id)
            if table_number is not None:
                self._require_available_table(session, restaurant, table_number)

            item_ids = {item.menu_item_id for item in order.items}
            menu_prices = self._menus.lock_order_prices(session, restaurant_id, item_ids)
            items = [self._make_order_item(item, menu_prices) for item in order.items]
            row = _OrderRow(
                restaurant_id=restaurant_id,
                type="takeaway" if table_number is None else "dine_in",
                pickup_number=self._next_pickup_number(session, restaurant_id) if table_number is None else None,
                table_number=table_number,
                customer_name=order.customer_name,
                customer_phone=order.customer_phone,
                customer_email=order.customer_email,
                items=items,
            )
            session.add(row)
            session.flush()
            return Order.model_validate(row)

    @staticmethod
    def _order_query(order_id: int) -> Select[tuple[_OrderRow]]:
        if not SQLITE_INTEGER_MIN <= order_id <= SQLITE_INTEGER_MAX:
            raise OrderResourceNotFound("Order not found")
        return select(_OrderRow).where(_OrderRow.id == order_id)

    def get_order(self, order_id: int) -> Order:
        return self._load_order(self._order_query(order_id))

    def get_order_by_pickup(self, restaurant_id: int, pickup_number: int) -> Order:
        if not (1 <= restaurant_id <= SQLITE_INTEGER_MAX and 1 <= pickup_number <= SQLITE_INTEGER_MAX):
            raise OrderResourceNotFound("Order not found")

        query = select(_OrderRow).where(
            _OrderRow.restaurant_id == restaurant_id, _OrderRow.pickup_number == pickup_number
        )
        return self._load_order(query)

    def get_current_table_order(self, restaurant_id: int, table_number: int) -> Order:
        if not (1 <= restaurant_id <= SQLITE_INTEGER_MAX and 1 <= table_number <= SQLITE_INTEGER_MAX):
            raise OrderResourceNotFound("Order not found")
        query = self._current_table_orders(restaurant_id).where(_OrderRow.table_number == table_number)
        return self._load_order(query)

    def list_current_table_orders(self, restaurant_id: int) -> list[TableOrderSummary]:
        query = (
            self._current_table_orders(restaurant_id)
            .options(joinedload(_OrderRow.items.and_(_OrderItemRow.removed.is_(False))))
            .order_by(_OrderRow.table_number)
        )
        with Session(self._engine) as session:
            return [
                TableOrderSummary(
                    order_id=order.id,
                    table_number=order.table_number,
                    status=order.status,
                    item_count=sum(item.quantity for item in order.items),
                    total=self._bill_amounts(order, None).total,
                )
                for order in session.scalars(query).unique()
            ]

    def get_table_order_billing(self, order_id: int) -> TableOrderBilling:
        query = (
            self._order_query(order_id)
            .where(_OrderRow.type == "dine_in")
            .add_columns(_PromoCodeRow, _OrderPaymentRow)
            .outerjoin(_PromoCodeRow, _PromoCodeRow.code == _OrderRow.promo_code)
            .outerjoin(_OrderPaymentRow, _OrderPaymentRow.order_id == _OrderRow.id)
            .options(joinedload(_OrderRow.bill), joinedload(_OrderRow.items))
        )
        with Session(self._engine) as session:
            result = session.execute(query).unique().one_or_none()
            if result is None:
                raise OrderResourceNotFound("Order not found")
            order, promo, payment = result
            amounts = order.bill or self._bill_amounts(order, promo)
            return TableOrderBilling(
                order_id=order.id,
                status=order.status,
                total=amounts.total,
                promo_code=order.promo_code,
                discount=amounts.discount,
                amount_due=amounts.amount_due,
                settled=payment is not None or (order.bill is not None and amounts.amount_due == "0.00"),
                payment=OrderPayment.model_validate(payment) if payment is not None else None,
            )

    def _load_order(self, query: Select[tuple[_OrderRow]]) -> Order:
        query = query.options(joinedload(_OrderRow.items.and_(_OrderItemRow.removed.is_(False))))
        with Session(self._engine) as session:
            row = session.scalars(query).unique().one_or_none()
            if row is None:
                raise OrderResourceNotFound("Order not found")
            return Order.model_validate(row)

    def _lock_order(self, session: Session, order_id: int) -> _OrderRow:
        lock_sqlite_writer(session)
        row = session.scalar(self._order_query(order_id).with_for_update())
        if row is None:
            raise OrderResourceNotFound("Order not found")
        return row

    def _lock_in_progress_order(self, session: Session, order_id: int) -> _OrderRow:
        order = self._lock_order(session, order_id)
        if order.status != OrderStatus.IN_PROGRESS:
            raise OrderConflict("Order is no longer in progress")
        return order

    def update_customer(self, order_id: int, changes: OrderCustomerUpdate) -> None:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)
            for field, value in changes.items():
                setattr(order, field, value)

    def transfer_table(self, order_id: int, table_number: int) -> None:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)
            if order.type != "dine_in":
                raise OrderConflict("Only dine-in orders can be transferred")
            restaurant = self._lock_restaurant(session, order.restaurant_id)
            self._require_available_table(session, restaurant, table_number, moving_order_id=order.id)
            order.table_number = table_number

    def add_item(self, order_id: int, item: OrderItemAddition) -> OrderItem:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)
            prices = self._menus.lock_order_prices(session, order.restaurant_id, {item.menu_item_id})
            row = self._make_order_item(item, prices)
            row.order_id = order.id
            row.comment = item.comment
            session.add(row)
            session.flush()
            return OrderItem.model_validate(row)

    @staticmethod
    def _get_item(session: Session, order_id: int, line_id: int) -> _OrderItemRow:
        if not SQLITE_INTEGER_MIN <= line_id <= SQLITE_INTEGER_MAX:
            raise OrderResourceNotFound("Order item not found")
        item = session.get(_OrderItemRow, line_id)
        if item is None or item.order_id != order_id:
            raise OrderResourceNotFound("Order item not found")
        return item

    def update_quantity(self, order_id: int, line_id: int, quantity: int) -> OrderItem:
        with Session(self._engine) as session, session.begin():
            self._lock_in_progress_order(session, order_id)
            item = self._get_item(session, order_id, line_id)
            if item.removed:
                raise OrderResourceNotFound("Order item not found")
            item.quantity = quantity
            return OrderItem.model_validate(item)

    def remove_item(self, order_id: int, line_id: int, comment: str | None) -> None:
        with Session(self._engine) as session, session.begin():
            self._lock_in_progress_order(session, order_id)
            item = self._get_item(session, order_id, line_id)
            if not item.removed:
                item.removed = True
                item.removal_comment = comment

    def abandon_order(self, order_id: int, reason: str) -> None:
        with Session(self._engine) as session, session.begin():
            order = self._lock_order(session, order_id)
            if order.status not in (OrderStatus.IN_PROGRESS, OrderStatus.ABANDONED):
                raise OrderConflict("Order is no longer in progress")
            order.status = OrderStatus.ABANDONED
            order.abandonment_reason = reason

    def checkout_order(self, order_id: int, order_total: str, amount_due: str | None = None) -> OrderBill:
        with Session(self._engine) as session, session.begin():
            order = self._lock_order(session, order_id)
            if order.status not in (OrderStatus.IN_PROGRESS, OrderStatus.CHECKED_OUT):
                raise OrderConflict("Order is no longer in progress")

            items = [OrderItem.model_validate(item) for item in order.items if not item.removed]
            first_checkout = order.status == OrderStatus.IN_PROGRESS
            if first_checkout:
                if not items:
                    raise OrderConflict("Order has no items to check out")
                promo = session.get(_PromoCodeRow, order.promo_code) if order.promo_code is not None else None
                amounts = self._bill_amounts(order, promo)
                bill = _OrderBillRow(total=amounts.total, discount=amounts.discount, amount_due=amounts.amount_due)
            else:
                bill = order.bill
                if bill is None:
                    raise OrderConflict("Order has no finalized bill")

            if order_total != bill.total:
                raise OrderConflict(f"Submitted order total does not match the order total of {bill.total}")
            if amount_due is None and order.promo_code is not None:
                raise InvalidCheckout("amount_due is required when a promo code is applied")
            if amount_due is not None and amount_due != bill.amount_due:
                raise OrderConflict(f"Submitted amount due does not match the amount due of {bill.amount_due}")

            if first_checkout:
                order.bill = bill
                order.status = OrderStatus.CHECKED_OUT

            return OrderBill(
                order_id=order.id,
                total=bill.total,
                items=items,
                promo_code=order.promo_code,
                discount=bill.discount,
                amount_due=bill.amount_due,
                settled=bill.amount_due == "0.00",
            )

    def create_promo_code(self, promo: PromoCodeInput) -> PromoCodeInput:
        try:
            with Session(self._engine) as session, session.begin():
                session.add(_PromoCodeRow(code=promo.code, discount_paise=_rupees_to_paise(promo.discount)))
        except IntegrityError as error:
            raise OrderConflict("Promo code already exists") from error
        return promo

    @staticmethod
    def _bill_amounts(order: _OrderRow, promo: _PromoCodeRow | None) -> BillAmounts:
        total_paise = sum(item.unit_price_paise * item.quantity for item in order.items if not item.removed)
        discount_paise = min(total_paise, promo.discount_paise) if promo is not None else 0
        return BillAmounts(
            code=promo.code if promo is not None else None,
            total=_format_rupees(total_paise),
            discount=_format_rupees(discount_paise),
            amount_due=_format_rupees(total_paise - discount_paise),
        )

    def set_bill_promo(self, order_id: int, code: str | None) -> BillAmounts:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)

            promo = session.get(_PromoCodeRow, code) if code is not None else None
            if code is not None and promo is None:
                raise InvalidPromoCode("Unknown promo code")

            order.promo_code = code
            return self._bill_amounts(order, promo)

    def record_payment(self, order_id: int, payment: OrderPaymentInput) -> OrderPayment:
        with Session(self._engine) as session, session.begin():
            order = self._lock_order(session, order_id)
            if order.status != OrderStatus.CHECKED_OUT or order.bill is None:
                raise OrderConflict("Order has no finalized bill")
            bill = order.bill

            saved = session.get(_OrderPaymentRow, order_id)
            if saved is not None:
                if (saved.method, saved.amount) != (payment.method, payment.amount):
                    raise OrderConflict("A different payment is already recorded for this bill")
                return OrderPayment.model_validate(saved)

            if payment.amount != bill.amount_due:
                raise OrderConflict(f"Submitted amount does not match the amount due of {bill.amount_due}")

            saved = _OrderPaymentRow(order_id=order_id, method=payment.method, amount=payment.amount)
            session.add(saved)
            return OrderPayment.model_validate(saved)
