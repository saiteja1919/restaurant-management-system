from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Discriminator,
    Field,
    StringConstraints,
    Tag,
    field_serializer,
    field_validator,
    model_validator,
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
    String,
    UniqueConstraint,
    and_,
    cast,
    func,
    inspect,
    or_,
    select,
    union_all,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, joinedload, mapped_column, relationship
from typing_extensions import TypedDict

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN, lock_sqlite_writer
from money import RupeeAmount as _RupeeAmount
from money import format_rupees as _format_rupees
from money import rupees_to_paise as _rupees_to_paise
from restaurants import Restaurant, RestaurantMenuRepository, TableNameRow

if TYPE_CHECKING:
    from menus import MenuRepository
    from users import UserRepository


class OrderStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    ABANDONED = "abandoned"
    CHECKED_OUT = "checked_out"


OrderType = Literal["takeaway", "dine_in"]
OrderStatusFilter = OrderStatus | Literal["awaiting_payment", "settled"]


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


class OrderItemBatchAddition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: Annotated[list[OrderItemAddition], Field(min_length=1)]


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


class OrderCheckoutInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_total: _RupeeAmount
    amount_due: _RupeeAmount | None = None


class BillChargesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    packaging_charge: _RupeeAmount = "0.00"
    delivery_charge: _RupeeAmount = "0.00"

    @field_validator("packaging_charge", "delivery_charge")
    @classmethod
    def validate_charge(cls, amount: str) -> str:
        if _rupees_to_paise(amount) > SQLITE_INTEGER_MAX:
            raise ValueError("Charge must be within the supported rupee range")
        return amount


def _validate_minimum_bill(amount: str) -> str:
    if _rupees_to_paise(amount) > SQLITE_INTEGER_MAX:
        raise ValueError("Minimum bill must be within the supported rupee range")
    return amount


_PromoMinimumBill = Annotated[_RupeeAmount, AfterValidator(_validate_minimum_bill)]


class _PromoCodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: _NonblankText
    restaurant_id: _PositiveInteger | None = None
    description: _OptionalText = None


class FlatPromoCodeInput(_PromoCodeInput):
    discount: _RupeeAmount
    minimum_bill: _PromoMinimumBill | None = None

    @field_validator("discount")
    @classmethod
    def validate_discount(cls, discount: str) -> str:
        if not 0 < _rupees_to_paise(discount) <= SQLITE_INTEGER_MAX:
            raise ValueError("Discount must be positive and within the supported rupee range")
        return discount


class PercentagePromoCodeInput(_PromoCodeInput):
    type: Literal["percentage"]
    percentage: Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]+(?:\.[0-9]+)?$")]
    minimum_bill: _PromoMinimumBill
    maximum_discount: _RupeeAmount

    @field_validator("percentage")
    @classmethod
    def validate_percentage(cls, percentage: str) -> str:
        if not 0 < Decimal(percentage) <= 100:
            raise ValueError("Percentage must be greater than 0 and at most 100")
        return percentage

    @field_validator("maximum_discount")
    @classmethod
    def validate_maximum_discount(cls, amount: str) -> str:
        if not 0 < _rupees_to_paise(amount) <= SQLITE_INTEGER_MAX:
            raise ValueError("Maximum discount must be positive and within the supported rupee range")
        return amount


def _promo_code_type(value: object) -> str:
    if isinstance(value, dict):
        return value.get("type", "flat")
    return "percentage" if isinstance(value, PercentagePromoCodeInput) else "flat"


PromoCodeInput = Annotated[
    Annotated[FlatPromoCodeInput, Tag("flat")] | Annotated[PercentagePromoCodeInput, Tag("percentage")],
    Discriminator(_promo_code_type),
]


class BillPromoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: _NonblankText | None


_UpiReference = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]


class UpiReferenceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upi_reference: _UpiReference | None


class UpiReferenceSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upi_reference: _UpiReference


class UpiReferenceDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["approved", "rejected"]


class OrderPaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: PaymentMethod
    amount: _RupeeAmount
    upi_reference: _UpiReference | None = None

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, amount: str) -> str:
        if amount == "0.00":
            raise ValueError("Payment amount must be positive")
        return amount

    @model_validator(mode="after")
    def reference_requires_upi(self) -> OrderPaymentInput:
        if self.upi_reference is not None and self.method != PaymentMethod.UPI:
            raise ValueError("A UPI reference is only allowed for UPI payments")
        return self


class SplitPaymentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payments: Annotated[list[OrderPaymentInput], Field(min_length=2, max_length=3)]

    @field_validator("payments")
    @classmethod
    def unique_methods(cls, payments: list[OrderPaymentInput]) -> list[OrderPaymentInput]:
        if len({payment.method for payment in payments}) != len(payments):
            raise ValueError("Each payment method can only be used once")
        return payments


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


def _use_utc_for_naive_timestamp(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


_OrderTimestamp = Annotated[datetime, AfterValidator(_use_utc_for_naive_timestamp)]


class OrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    type: OrderType
    status: OrderStatus
    invoice_number: int
    table_number: int | None
    customer_name: str | None
    created_at: _OrderTimestamp


class CheckoutDetails(BaseModel):
    checked_out_at: _OrderTimestamp | None
    checked_out_by: str | None = None


class OrderListEntry(OrderSummary, CheckoutDetails):
    settled: bool
    table_name: str | None = None


class OrderPage(BaseModel):
    orders: list[OrderListEntry]
    has_more: bool


class Order(OrderSummary):
    customer_phone: str | None
    customer_email: str | None
    abandonment_reason: str | None
    items: list[OrderItem]


class OrderBill(BaseModel):
    order_id: int
    total: str
    items: list[OrderItem]
    promo_code: str | None
    discount: str
    packaging_charge: str
    delivery_charge: str
    amount_due: str
    settled: bool


class BillAmounts(BaseModel):
    code: str | None
    total: str
    discount: str
    packaging_charge: str
    delivery_charge: str
    amount_due: str


class PromoCodeSuggestion(BaseModel):
    code: str
    description: str | None
    minimum_bill: str
    eligible: bool
    ineligibility_reason: str | None = None
    discount: str | None = None
    percentage: str | None = None
    maximum_discount: str | None = None


class OrderPayment(OrderPaymentInput):
    model_config = ConfigDict(from_attributes=True)

    order_id: int


class UpiReferenceRequest(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    upi_reference: str
    status: Literal["pending", "approved", "rejected"]


class AccountingEntry(BaseModel):
    id: int
    restaurant_id: int
    invoice_number: int
    type: OrderType
    table_number: int | None
    customer_name: str | None
    amount_due: str
    checked_out_at: _OrderTimestamp | None
    method: PaymentMethod | None
    amount: str | None
    upi_reference: str | None
    upi_reference_request: UpiReferenceRequest | None = None


class AccountingPage(BaseModel):
    entries: list[AccountingEntry]
    has_more: bool
    payment_count: int
    totals_by_method: dict[PaymentMethod, str]
    total: str


class TableOrderSummary(BaseModel):
    order_id: int
    table_number: int
    status: OrderStatus
    item_count: int
    total: str


class OrderBilling(CheckoutDetails):
    order_id: int
    status: OrderStatus
    total: str
    promo_code: str | None
    promo_ineligibility_reason: str | None = None
    discount: str
    packaging_charge: str
    delivery_charge: str
    amount_due: str
    settled: bool
    payment: OrderPayment | None
    payments: list[OrderPaymentInput] = []
    upi_reference_request: UpiReferenceRequest | None = None
    abandoned_at: _OrderTimestamp | None = None
    abandoned_by: str | None = None


class _OrderRow(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "invoice_number"),
        Index("ix_orders_restaurant_table", "restaurant_id", "table_number"),
        CheckConstraint("invoice_number > 0", name="ck_orders_invoice_number"),
        CheckConstraint(
            "(type = 'takeaway' AND table_number IS NULL) OR "
            "(type = 'dine_in' AND table_number IS NOT NULL AND table_number > 0)",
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
    invoice_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    table_number: Mapped[int | None] = mapped_column(BigInteger)
    customer_name: Mapped[str | None]
    customer_phone: Mapped[str | None]
    customer_email: Mapped[str | None]
    promo_code: Mapped[str | None] = mapped_column(ForeignKey("promo_codes.code"))
    packaging_charge: Mapped[str] = mapped_column(default="0.00", server_default="0.00")
    delivery_charge: Mapped[str] = mapped_column(default="0.00", server_default="0.00")
    abandonment_reason: Mapped[str | None]
    abandoned_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    abandoned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    items: Mapped[list[_OrderItemRow]] = relationship(order_by="_OrderItemRow.id")
    bill: Mapped[_OrderBillRow | None] = relationship()


class _OrderBillRow(Base):
    __tablename__ = "order_bills"

    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    total: Mapped[str]
    discount: Mapped[str]
    packaging_charge: Mapped[str] = mapped_column(default="0.00", server_default="0.00")
    delivery_charge: Mapped[str] = mapped_column(default="0.00", server_default="0.00")
    amount_due: Mapped[str]
    checked_out_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class _PromoCodeRow(Base):
    __tablename__ = "promo_codes"

    code: Mapped[str] = mapped_column(primary_key=True)
    # The fixed discount for a flat promo, or the discount cap for a percentage promo.
    discount_paise: Mapped[int] = mapped_column(BigInteger)
    percentage: Mapped[str | None]
    minimum_bill_paise: Mapped[int] = mapped_column(BigInteger, server_default="0")
    restaurant_id: Mapped[int | None] = mapped_column(ForeignKey("restaurants.id"))
    description: Mapped[str | None]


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


class _SplitPaymentRow(Base):
    __tablename__ = "order_payment_parts"

    order_id: Mapped[int] = mapped_column(ForeignKey("order_payments.order_id"), primary_key=True)
    method: Mapped[str] = mapped_column(primary_key=True)
    amount: Mapped[str]


def _accounting_payments():
    # A split payment has a parent row for settlement and one row per actual payment method.
    has_parts = select(_SplitPaymentRow.order_id).where(
        _SplitPaymentRow.order_id == _OrderPaymentRow.order_id
    ).exists()
    return union_all(
        select(_OrderPaymentRow.order_id, cast(_OrderPaymentRow.method, String).label("method"), _OrderPaymentRow.amount)
        .where(~has_parts),
        select(_SplitPaymentRow.order_id, _SplitPaymentRow.method, _SplitPaymentRow.amount),
    ).cte("accounting_payments")


def _filter_accounting_orders(
    query: Select, restaurant_id: int | None, checked_out_from: datetime | None, checked_out_before: datetime | None,
) -> Select:
    if restaurant_id is not None:
        query = query.where(_OrderRow.restaurant_id == restaurant_id)
    if checked_out_from is not None:
        query = query.where(_OrderBillRow.checked_out_at >= checked_out_from)
    if checked_out_before is not None:
        query = query.where(_OrderBillRow.checked_out_at < checked_out_before)
    return query


class _UpiReferenceRow(Base):
    __tablename__ = "order_upi_references"

    order_id: Mapped[int] = mapped_column(ForeignKey("order_payments.order_id"), primary_key=True)
    reference: Mapped[str | None]
    edited_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class _UpiReferenceRequestRow(Base):
    __tablename__ = "order_upi_reference_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_upi_request_status"),
        Index("ix_upi_request_order", "order_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("order_payments.order_id"))
    upi_reference: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _latest_upi_reference_request(session: Session, order_id: int) -> _UpiReferenceRequestRow | None:
    return session.scalar(
        select(_UpiReferenceRequestRow).where(_UpiReferenceRequestRow.order_id == order_id)
        .order_by(_UpiReferenceRequestRow.id.desc()).limit(1)
    )


def _payment_parts(session: Session, order_id: int) -> list[_SplitPaymentRow]:
    return list(session.scalars(select(_SplitPaymentRow).where(_SplitPaymentRow.order_id == order_id)))


def _payment_fields(payment: _OrderPaymentRow | _SplitPaymentRow, reference: str | None) -> dict:
    fields = {"method": payment.method, "amount": payment.amount}
    if payment.method == PaymentMethod.UPI and reference is not None:
        fields["upi_reference"] = reference
    return fields


def _upi_reference(session: Session, order_id: int) -> str | None:
    record = session.get(_UpiReferenceRow, order_id)
    return record.reference if record is not None else None


def _require_upi_payment(session: Session, order_id: int) -> None:
    payment = session.get(_OrderPaymentRow, order_id)
    if payment is None or not any(
        part.method == PaymentMethod.UPI for part in (_payment_parts(session, order_id) or [payment])
    ):
        raise OrderConflict("No UPI payment is recorded for this invoice")


def _save_upi_reference(session: Session, order_id: int, reference: str | None, user_id: int) -> None:
    record = session.get(_UpiReferenceRow, order_id)
    if (record.reference if record is not None else None) == reference:
        return
    if record is None:
        record = _UpiReferenceRow(order_id=order_id)
        session.add(record)
    record.reference = reference
    record.edited_by_user_id = user_id
    record.edited_at = datetime.now(UTC)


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


class _RestaurantInvoiceCounterRow(Base):
    __tablename__ = "restaurant_invoice_counters"

    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), primary_key=True)
    last_invoice_number: Mapped[int] = mapped_column(BigInteger)


def migrate_bill_charges(engine: Engine) -> None:
    """Preserve existing invoices while adding optional charges on either database."""
    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        for table in ("orders", "order_bills"):
            columns = {column["name"] for column in inspect(connection).get_columns(table)}
            for column in ("packaging_charge", "delivery_charge"):
                if column not in columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN {column} VARCHAR NOT NULL DEFAULT '0.00'"
                    )


def migrate_checkout_attribution(engine: Engine) -> None:
    """Add attribution columns while preserving previously finalized bills."""
    if engine.dialect.name != "sqlite":
        return

    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        columns = {column["name"] for column in inspect(connection).get_columns("order_bills")}
        if "checked_out_by_user_id" not in columns:
            connection.exec_driver_sql(
                "ALTER TABLE order_bills ADD COLUMN checked_out_by_user_id INTEGER REFERENCES users(id)"
            )
        if "checked_out_at" not in columns:
            connection.exec_driver_sql("ALTER TABLE order_bills ADD COLUMN checked_out_at DATETIME")


def migrate_abandonment_attribution(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        columns = {column["name"] for column in inspect(connection).get_columns("orders")}
        if "abandoned_by_user_id" not in columns:
            connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN abandoned_by_user_id INTEGER REFERENCES users(id)")
        if "abandoned_at" not in columns:
            connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN abandoned_at DATETIME")


def migrate_promo_codes(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    with Session(engine) as session, session.begin():
        lock_sqlite_writer(session)
        connection = session.connection()
        columns = {column["name"] for column in inspect(connection).get_columns("promo_codes")}
        if "percentage" not in columns:
            connection.exec_driver_sql("ALTER TABLE promo_codes ADD COLUMN percentage VARCHAR")
        if "minimum_bill_paise" not in columns:
            connection.exec_driver_sql("ALTER TABLE promo_codes ADD COLUMN minimum_bill_paise BIGINT NOT NULL DEFAULT 0")
        if "restaurant_id" not in columns:
            connection.exec_driver_sql("ALTER TABLE promo_codes ADD COLUMN restaurant_id INTEGER REFERENCES restaurants(id)")
        if "description" not in columns:
            connection.exec_driver_sql("ALTER TABLE promo_codes ADD COLUMN description VARCHAR")


def migrate_order_invoice_numbers(engine: Engine) -> None:
    """Replace the old takeaway-only field while preserving saved orders and their lines."""
    if engine.dialect.name != "sqlite":
        return

    with engine.connect() as connection:
        if connection.exec_driver_sql("PRAGMA table_info(orders)").first() is None:
            return

        # Rebuilding the parent table must leave its child rows in place.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        try:
            with connection.begin():
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(orders)")}
                if "pickup_number" in columns:
                    connection.exec_driver_sql(
                        """
                        CREATE TABLE orders_invoice_migration (
                            id INTEGER PRIMARY KEY,
                            restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
                            type VARCHAR NOT NULL,
                            status VARCHAR(11) NOT NULL
                                CHECK (status IN ('in_progress', 'abandoned', 'checked_out')),
                            invoice_number BIGINT NOT NULL CHECK (invoice_number > 0),
                            table_number BIGINT,
                            customer_name VARCHAR,
                            customer_phone VARCHAR,
                            customer_email VARCHAR,
                            promo_code VARCHAR REFERENCES promo_codes(code),
                            abandonment_reason VARCHAR,
                            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            UNIQUE (restaurant_id, invoice_number),
                            CHECK ((type = 'takeaway' AND table_number IS NULL) OR
                                   (type = 'dine_in' AND table_number IS NOT NULL AND table_number > 0))
                        )
                        """
                    )
                    connection.exec_driver_sql(
                        """
                        INSERT INTO orders_invoice_migration
                            (id, restaurant_id, type, status, invoice_number, table_number, customer_name,
                             customer_phone, customer_email, promo_code, abandonment_reason, created_at)
                        SELECT id, restaurant_id, type, status,
                               ROW_NUMBER() OVER (PARTITION BY restaurant_id ORDER BY created_at, id),
                               table_number, customer_name, customer_phone, customer_email, promo_code,
                               abandonment_reason, created_at
                        FROM orders
                        """
                    )
                    connection.exec_driver_sql("DROP TABLE orders")
                    connection.exec_driver_sql("ALTER TABLE orders_invoice_migration RENAME TO orders")
                    connection.exec_driver_sql("DROP TABLE IF EXISTS restaurant_pickup_counters")
                    _RestaurantInvoiceCounterRow.__table__.create(connection, checkfirst=True)
                    connection.exec_driver_sql(
                        """
                        INSERT INTO restaurant_invoice_counters (restaurant_id, last_invoice_number)
                        SELECT restaurant_id, MAX(invoice_number) FROM orders GROUP BY restaurant_id
                        ON CONFLICT (restaurant_id) DO UPDATE SET last_invoice_number =
                            MAX(last_invoice_number, excluded.last_invoice_number)
                        """
                    )
                    if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                        raise RuntimeError("Invoice migration failed the database foreign key check")

                # Recreate the table index even for databases migrated by the development draft.
                for index in _OrderRow.__table__.indexes:
                    index.create(connection, checkfirst=True)
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()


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


def active_orders_query() -> Select[tuple[_OrderRow]]:
    return (
        select(_OrderRow)
        .outerjoin(_OrderBillRow, _OrderBillRow.order_id == _OrderRow.id)
        .outerjoin(_OrderPaymentRow, _OrderPaymentRow.order_id == _OrderRow.id)
        .where(
            or_(
                _OrderRow.status == OrderStatus.IN_PROGRESS,
                and_(
                    _OrderRow.status == OrderStatus.CHECKED_OUT,
                    _OrderBillRow.amount_due != "0.00",
                    _OrderPaymentRow.order_id.is_(None),
                ),
            )
        )
    )


def _current_table_orders(restaurant_id: int) -> Select[tuple[_OrderRow]]:
    return active_orders_query().where(
        _OrderRow.restaurant_id == restaurant_id,
        _OrderRow.table_number.is_not(None),
    )


def occupied_table_numbers(session: Session, restaurant_id: int) -> set[int]:
    return set(session.scalars(_current_table_orders(restaurant_id).with_only_columns(_OrderRow.table_number)))


def highest_ordered_table(session: Session, restaurant_id: int) -> int:
    return session.scalar(select(func.max(_OrderRow.table_number)).where(_OrderRow.restaurant_id == restaurant_id)) or 0


def reject_active_menu_item_changes(session: Session, item_names: dict[int, str]) -> None:
    if not item_names:
        return

    query = (
        active_orders_query()
        .join(_OrderItemRow, _OrderItemRow.order_id == _OrderRow.id)
        .where(_OrderItemRow.menu_item_id.in_(item_names), _OrderItemRow.removed.is_(False))
        .with_only_columns(_OrderItemRow.menu_item_id, maintain_column_froms=True)
        .order_by(_OrderItemRow.menu_item_id)
        .limit(1)
    )
    if (item_id := session.scalar(query)) is not None:
        raise OrderConflict(
            f"Cannot change “{item_names[item_id]}” while it is on an in-progress order or an unpaid bill."
        )


class OrderRepository:
    def __init__(self, engine: Engine, menus: MenuRepository, users: UserRepository) -> None:
        self._engine = engine
        self._menus = menus
        self._users = users

    @staticmethod
    def _next_invoice_number(session: Session, restaurant_id: int) -> int:
        # The caller locks the restaurant before allocating its invoice number.
        counter = session.get(_RestaurantInvoiceCounterRow, restaurant_id)
        if counter is None:
            highest_used = session.scalar(
                select(func.max(_OrderRow.invoice_number)).where(_OrderRow.restaurant_id == restaurant_id)
            ) or 0
            counter = _RestaurantInvoiceCounterRow(restaurant_id=restaurant_id, last_invoice_number=highest_used)
            session.add(counter)
        counter.last_invoice_number += 1
        return counter.last_invoice_number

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

    def _require_available_table(
        self, session: Session, restaurant: Restaurant, table_number: int, moving_order_id: int | None = None
    ) -> None:
        if not RestaurantMenuRepository.table_is_configured(session, restaurant, table_number):
            raise InvalidTableNumber("Table is not configured for this restaurant")

        # Creation and transfers both hold the restaurant lock before checking availability.
        query = (
            _current_table_orders(restaurant.id)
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
                invoice_number=self._next_invoice_number(session, restaurant_id),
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

    def get_order_by_invoice(self, restaurant_id: int, invoice_number: int) -> Order:
        if not (1 <= restaurant_id <= SQLITE_INTEGER_MAX and 1 <= invoice_number <= SQLITE_INTEGER_MAX):
            raise OrderResourceNotFound("Order not found")

        query = select(_OrderRow).where(
            _OrderRow.restaurant_id == restaurant_id, _OrderRow.invoice_number == invoice_number
        )
        return self._load_order(query)

    def list_orders(
        self,
        restaurant_ids: list[int] | None,
        order_type: OrderType | None,
        order_status: OrderStatusFilter | None,
        page: int,
        limit: int,
        *,
        include_biller: bool = False,
    ) -> OrderPage:
        settled = or_(
            _OrderPaymentRow.order_id.is_not(None),
            and_(_OrderBillRow.order_id.is_not(None), _OrderBillRow.amount_due == "0.00"),
        )
        query = (
            select(
                _OrderRow.id,
                _OrderRow.restaurant_id,
                _OrderRow.type,
                _OrderRow.status,
                _OrderRow.invoice_number,
                _OrderRow.table_number,
                TableNameRow.name.label("table_name"),
                _OrderRow.customer_name,
                _OrderRow.created_at,
                _OrderBillRow.checked_out_at,
                settled.label("settled"),
            )
            .outerjoin(
                TableNameRow,
                and_(TableNameRow.restaurant_id == _OrderRow.restaurant_id, TableNameRow.table_number == _OrderRow.table_number),
            )
            .outerjoin(_OrderBillRow, _OrderBillRow.order_id == _OrderRow.id)
            .outerjoin(_OrderPaymentRow, _OrderPaymentRow.order_id == _OrderRow.id)
            .offset((page - 1) * limit)
            .limit(limit + 1)
        )
        if restaurant_ids is not None:
            query = query.where(_OrderRow.restaurant_id.in_(restaurant_ids))
        if restaurant_ids is not None and len(restaurant_ids) == 1:
            query = query.order_by(_OrderRow.invoice_number.desc())
        else:
            query = query.order_by(_OrderRow.created_at.desc(), _OrderRow.id.desc())
        if order_type:
            query = query.where(_OrderRow.type == order_type)
        if order_status in ("awaiting_payment", "settled"):
            query = query.where(
                _OrderRow.status == OrderStatus.CHECKED_OUT,
                settled if order_status == "settled" else ~settled,
            )
        elif order_status is not None:
            query = query.where(_OrderRow.status == order_status)
        if include_biller:
            query = query.add_columns(_OrderBillRow.checked_out_by_user_id)
        with Session(self._engine) as session:
            rows = session.execute(query).mappings().all()
        page_rows = rows[:limit]
        entries = [OrderListEntry.model_validate(row) for row in page_rows]
        if include_biller:
            user_ids = {row["checked_out_by_user_id"] for row in page_rows if row["checked_out_by_user_id"] is not None}
            if user_ids:
                names = self._users.get_names(user_ids)
                for row, entry in zip(page_rows, entries):
                    name = names.get(row["checked_out_by_user_id"])
                    if name is not None:
                        entry.checked_out_by = name
        return OrderPage(orders=entries, has_more=len(rows) > limit)

    def list_accounting(
        self, restaurant_id: int | None, method: PaymentMethod | None, page: int, limit: int, *,
        checked_out_from: datetime | None = None,
        checked_out_before: datetime | None = None,
    ) -> AccountingPage:
        payments = _accounting_payments()
        latest_request_id = (
            select(func.max(_UpiReferenceRequestRow.id))
            .where(_UpiReferenceRequestRow.order_id == _OrderRow.id)
            .correlate(_OrderRow).scalar_subquery()
        )
        query = (
            select(
                _OrderRow.id, _OrderRow.restaurant_id, _OrderRow.invoice_number, _OrderRow.type,
                _OrderRow.table_number, _OrderRow.customer_name, _OrderBillRow.amount_due,
                _OrderBillRow.checked_out_at, payments.c.method, payments.c.amount,
                _UpiReferenceRow.reference.label("upi_reference"),
                _UpiReferenceRequestRow,
            )
            .select_from(_OrderRow)
            .join(_OrderBillRow, _OrderBillRow.order_id == _OrderRow.id)
            .outerjoin(payments, payments.c.order_id == _OrderRow.id)
            .outerjoin(_UpiReferenceRow, and_(
                _UpiReferenceRow.order_id == _OrderRow.id, payments.c.method == PaymentMethod.UPI.value,
            ))
            .outerjoin(_UpiReferenceRequestRow, and_(
                _UpiReferenceRequestRow.id == latest_request_id, payments.c.method == PaymentMethod.UPI.value,
            ))
            .where(_OrderRow.status == OrderStatus.CHECKED_OUT)
            .order_by(_OrderRow.created_at.desc(), _OrderRow.id.desc(), payments.c.method)
        )
        query = _filter_accounting_orders(query, restaurant_id, checked_out_from, checked_out_before)
        if method is not None:
            matching_orders = select(payments.c.order_id).where(payments.c.method == method.value)
            query = query.where(_OrderRow.id.in_(matching_orders))

        start = (page - 1) * limit
        entries = []
        totals = dict.fromkeys(PaymentMethod, 0)
        invoice_count = payment_count = 0
        previous_order_id = None
        # Keep all portions of an invoice on one page. Totals follow the selected method.
        with Session(self._engine) as session:
            for row in session.execute(query.execution_options(yield_per=256)).mappings():
                if row["id"] != previous_order_id:
                    invoice_count += 1
                    previous_order_id = row["id"]
                row_method = row["method"]
                if row_method is not None and (method is None or row_method == method.value):
                    totals[PaymentMethod(row_method)] += _rupees_to_paise(row["amount"])
                    payment_count += 1
                if start < invoice_count <= start + limit:
                    entry = AccountingEntry.model_validate(row)
                    reference_request = row[_UpiReferenceRequestRow]
                    if reference_request is not None:
                        entry.upi_reference_request = UpiReferenceRequest.model_validate(reference_request)
                    entries.append(entry)
        return AccountingPage(
            entries=entries,
            has_more=invoice_count > start + limit,
            payment_count=payment_count,
            totals_by_method={name: _format_rupees(amount) for name, amount in totals.items()},
            total=_format_rupees(sum(totals.values())),
        )

    def collection_totals_paise(
        self,
        restaurant_id: int | None,
        *,
        method: PaymentMethod | None = None,
        checked_out_from: datetime | None = None,
        checked_out_before: datetime | None = None,
    ) -> dict[PaymentMethod, int]:
        payments = _accounting_payments()
        query = (
            select(payments.c.method, payments.c.amount)
            .join(_OrderRow, _OrderRow.id == payments.c.order_id)
            .join(_OrderBillRow, _OrderBillRow.order_id == _OrderRow.id)
            .where(_OrderRow.status == OrderStatus.CHECKED_OUT)
        )
        query = _filter_accounting_orders(query, restaurant_id, checked_out_from, checked_out_before)
        if method is not None:
            query = query.where(payments.c.method == method.value)
        totals = dict.fromkeys(PaymentMethod, 0)
        with Session(self._engine) as session:
            for payment_method, amount in session.execute(query.execution_options(yield_per=256)):
                totals[PaymentMethod(payment_method)] += _rupees_to_paise(amount)
        return totals

    def get_current_table_order(self, restaurant_id: int, table_number: int) -> Order:
        if not (1 <= restaurant_id <= SQLITE_INTEGER_MAX and 1 <= table_number <= SQLITE_INTEGER_MAX):
            raise OrderResourceNotFound("Order not found")
        query = _current_table_orders(restaurant_id).where(_OrderRow.table_number == table_number)
        return self._load_order(query)

    def list_current_table_orders(self, restaurant_id: int) -> list[TableOrderSummary]:
        query = (
            _current_table_orders(restaurant_id)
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

    def get_order_billing(self, order_id: int, *, include_biller: bool = False) -> OrderBilling:
        query = (
            self._order_query(order_id)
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
            payments = (_payment_parts(session, order_id) or [payment]) if payment else []
            reference = _upi_reference(session, order_id) if payment else None
            bill = order.bill
            amounts = bill or self._bill_amounts(order, promo)
            billing = OrderBilling(
                order_id=order.id,
                status=order.status,
                total=amounts.total,
                promo_code=order.promo_code,
                discount=amounts.discount,
                packaging_charge=amounts.packaging_charge,
                delivery_charge=amounts.delivery_charge,
                amount_due=amounts.amount_due,
                settled=payment is not None or (bill is not None and amounts.amount_due == "0.00"),
                payment=OrderPayment(order_id=order_id, **_payment_fields(payment, reference))
                if payment is not None and len(payments) == 1 else None,
                payments=[OrderPaymentInput(**_payment_fields(part, reference)) for part in payments],
                checked_out_at=bill.checked_out_at if bill is not None else None,
                abandoned_at=order.abandoned_at,
            )
            if any(part.method == PaymentMethod.UPI for part in payments):
                reference_request = _latest_upi_reference_request(session, order_id)
                if reference_request is not None:
                    billing.upi_reference_request = UpiReferenceRequest.model_validate(reference_request)
            if order.status == OrderStatus.IN_PROGRESS and promo is not None:
                reason = self._promo_ineligibility_reason(promo, order.restaurant_id, _rupees_to_paise(amounts.total))
                if reason is not None:
                    billing.promo_ineligibility_reason = reason
            biller_id = bill.checked_out_by_user_id if include_biller and bill is not None else None
            abandoned_by_id = order.abandoned_by_user_id if include_biller else None
        if biller_id is not None:
            name = self._users.get_names([biller_id]).get(biller_id)
            if name is not None:
                billing.checked_out_by = name
        if abandoned_by_id is not None:
            name = self._users.get_names([abandoned_by_id]).get(abandoned_by_id)
            if name is not None:
                billing.abandoned_by = name
        return billing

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
        return self.add_items(order_id, [item])[0]

    def add_items(self, order_id: int, items: list[OrderItemAddition]) -> list[OrderItem]:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)
            self._lock_restaurant(session, order.restaurant_id)
            prices = self._menus.lock_order_prices(session, order.restaurant_id, {item.menu_item_id for item in items})
            rows = []
            for item in items:
                row = self._make_order_item(item, prices)
                row.order_id = order.id
                row.comment = item.comment
                rows.append(row)
            session.add_all(rows)
            session.flush()
            return [OrderItem.model_validate(row) for row in rows]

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

    def abandon_order(self, order_id: int, reason: str, *, user_id: int) -> None:
        with Session(self._engine) as session, session.begin():
            order = self._lock_order(session, order_id)
            if order.status != OrderStatus.IN_PROGRESS:
                raise OrderConflict("Order is no longer in progress")
            order.status = OrderStatus.ABANDONED
            order.abandonment_reason = reason
            order.abandoned_by_user_id = user_id
            order.abandoned_at = datetime.now(UTC)

    def checkout_order(
        self, order_id: int, order_total: str, amount_due: str | None = None, *, user_id: int
    ) -> OrderBill:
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
                bill = _OrderBillRow(
                    total=amounts.total, discount=amounts.discount, amount_due=amounts.amount_due,
                    packaging_charge=amounts.packaging_charge, delivery_charge=amounts.delivery_charge,
                )
            else:
                bill = order.bill
                if bill is None:
                    raise OrderConflict("Order has no finalized bill")

            if order_total != bill.total:
                raise OrderConflict(f"Submitted order total does not match the order total of {bill.total}")
            if amount_due is None and order.promo_code is not None:
                raise InvalidCheckout("amount_due is required when a promo code is applied")
            if amount_due is None and (bill.packaging_charge != "0.00" or bill.delivery_charge != "0.00"):
                raise InvalidCheckout("amount_due is required when additional charges are applied")
            if amount_due is not None and amount_due != bill.amount_due:
                raise OrderConflict(f"Submitted amount due does not match the amount due of {bill.amount_due}")

            if first_checkout:
                bill.checked_out_by_user_id = user_id
                bill.checked_out_at = datetime.now(UTC)
                order.bill = bill
                order.status = OrderStatus.CHECKED_OUT

            return OrderBill(
                order_id=order.id,
                total=bill.total,
                items=items,
                promo_code=order.promo_code,
                discount=bill.discount,
                packaging_charge=bill.packaging_charge,
                delivery_charge=bill.delivery_charge,
                amount_due=bill.amount_due,
                settled=bill.amount_due == "0.00",
            )

    def create_promo_code(self, promo: PromoCodeInput) -> PromoCodeInput:
        row = _PromoCodeRow(
            code=promo.code,
            restaurant_id=promo.restaurant_id,
            description=promo.description,
            minimum_bill_paise=_rupees_to_paise(promo.minimum_bill) if promo.minimum_bill is not None else 0,
        )
        if isinstance(promo, PercentagePromoCodeInput):
            row.discount_paise = _rupees_to_paise(promo.maximum_discount)
            row.percentage = promo.percentage
        else:
            row.discount_paise = _rupees_to_paise(promo.discount)

        try:
            with Session(self._engine) as session, session.begin():
                if promo.restaurant_id is not None:
                    lock_sqlite_writer(session)
                    self._lock_restaurant(session, promo.restaurant_id)
                session.add(row)
        except IntegrityError as error:
            raise OrderConflict("Promo code already exists") from error
        return promo

    @staticmethod
    def _order_subtotal_paise(order: _OrderRow) -> int:
        return sum(item.unit_price_paise * item.quantity for item in order.items if not item.removed)

    @staticmethod
    def _promo_minimum_paise(promo: _PromoCodeRow) -> int:
        if promo.percentage is None:
            return max(promo.minimum_bill_paise, promo.discount_paise)
        return promo.minimum_bill_paise

    def _promo_ineligibility_reason(self, promo: _PromoCodeRow, restaurant_id: int, total_paise: int) -> str | None:
        if promo.restaurant_id not in (None, restaurant_id):
            return f'Promo code "{promo.code}" is unavailable at this restaurant'
        minimum = self._promo_minimum_paise(promo)
        if total_paise < minimum:
            return f'Promo code "{promo.code}" requires a minimum bill of ₹{_format_rupees(minimum)}'
        return None

    def list_order_promo_suggestions(self, order_id: int) -> list[PromoCodeSuggestion]:
        with Session(self._engine) as session:
            query = self._order_query(order_id).options(joinedload(_OrderRow.items))
            order = session.scalars(query).unique().one_or_none()
            if order is None:
                raise OrderResourceNotFound("Order not found")
            if order.status != OrderStatus.IN_PROGRESS:
                return []

            total_paise = self._order_subtotal_paise(order)
            promos = session.scalars(
                select(_PromoCodeRow)
                .where(or_(_PromoCodeRow.restaurant_id.is_(None), _PromoCodeRow.restaurant_id == order.restaurant_id))
                .order_by(_PromoCodeRow.code)
            )
            suggestions = []
            for promo in promos:
                reason = self._promo_ineligibility_reason(promo, order.restaurant_id, total_paise)
                amount = _format_rupees(promo.discount_paise)
                terms = {"discount": amount} if promo.percentage is None else {"percentage": promo.percentage, "maximum_discount": amount}
                suggestions.append(PromoCodeSuggestion(
                    code=promo.code,
                    description=promo.description,
                    minimum_bill=_format_rupees(self._promo_minimum_paise(promo)),
                    eligible=reason is None,
                    ineligibility_reason=reason,
                    **terms,
                ))
            return suggestions

    def _bill_amounts(self, order: _OrderRow, promo: _PromoCodeRow | None, *, require_eligible: bool = False) -> BillAmounts:
        total_paise = self._order_subtotal_paise(order)
        discount_paise = 0
        if promo is not None:
            reason = self._promo_ineligibility_reason(promo, order.restaurant_id, total_paise)
            if reason is None:
                discount_paise = promo.discount_paise
                if promo.percentage is not None:
                    numerator, denominator = Decimal(promo.percentage).as_integer_ratio()
                    denominator *= 100
                    # Round half a paise up using exact integer arithmetic.
                    percentage_discount = (total_paise * numerator + denominator // 2) // denominator
                    discount_paise = min(percentage_discount, promo.discount_paise)
            elif require_eligible:
                raise InvalidPromoCode(reason)
        amount_due_paise = (
            total_paise - discount_paise
            + _rupees_to_paise(order.packaging_charge) + _rupees_to_paise(order.delivery_charge)
        )
        if amount_due_paise > SQLITE_INTEGER_MAX:
            raise InvalidCheckout("Amount due must be within the supported rupee range")
        return BillAmounts(
            code=promo.code if promo is not None else None,
            total=_format_rupees(total_paise),
            discount=_format_rupees(discount_paise),
            packaging_charge=order.packaging_charge,
            delivery_charge=order.delivery_charge,
            amount_due=_format_rupees(amount_due_paise),
        )

    def set_bill_charges(self, order_id: int, charges: BillChargesUpdate) -> BillAmounts:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)
            if order.type == "dine_in" and charges.delivery_charge != "0.00":
                raise InvalidCheckout("Delivery charges are only available for takeaway orders")
            order.packaging_charge = charges.packaging_charge
            order.delivery_charge = charges.delivery_charge
            promo = session.get(_PromoCodeRow, order.promo_code) if order.promo_code is not None else None
            return self._bill_amounts(order, promo)

    def set_bill_promo(self, order_id: int, code: str | None) -> BillAmounts:
        with Session(self._engine) as session, session.begin():
            order = self._lock_in_progress_order(session, order_id)

            promo = session.get(_PromoCodeRow, code) if code is not None else None
            if code is not None and promo is None:
                raise InvalidPromoCode("Unknown promo code")
            amounts = self._bill_amounts(order, promo, require_eligible=True)
            order.promo_code = code
            return amounts

    def record_payment(self, order_id: int, payment: OrderPaymentInput) -> OrderPayment:
        with Session(self._engine) as session, session.begin():
            order = self._lock_order(session, order_id)
            if order.status != OrderStatus.CHECKED_OUT or order.bill is None:
                raise OrderConflict("Order has no finalized bill")
            bill = order.bill

            saved = session.get(_OrderPaymentRow, order_id)
            if saved is not None:
                if session.scalar(select(_SplitPaymentRow.order_id).where(_SplitPaymentRow.order_id == order_id)) is not None:
                    raise OrderConflict("A different payment is already recorded for this bill")
                if (saved.method, saved.amount) != (payment.method, payment.amount):
                    raise OrderConflict("A different payment is already recorded for this bill")
                return OrderPayment(order_id=order_id, **_payment_fields(saved, _upi_reference(session, order_id)))

            if payment.amount != bill.amount_due:
                raise OrderConflict(f"Submitted amount does not match the amount due of {bill.amount_due}")

            saved = _OrderPaymentRow(order_id=order_id, method=payment.method, amount=payment.amount)
            session.add(saved)
            if payment.upi_reference is not None:
                session.flush()
                session.add(_UpiReferenceRow(order_id=order_id, reference=payment.upi_reference))
            return OrderPayment(order_id=order_id, **_payment_fields(saved, payment.upi_reference))

    def record_split_payment(self, order_id: int, payment: SplitPaymentInput) -> list[OrderPaymentInput]:
        with Session(self._engine) as session, session.begin():
            order = self._lock_order(session, order_id)
            if order.status != OrderStatus.CHECKED_OUT or order.bill is None:
                raise OrderConflict("Order has no finalized bill")
            saved = session.get(_OrderPaymentRow, order_id)
            if saved is not None:
                parts = {part.method: part for part in _payment_parts(session, order_id)}
                existing = {method: part.amount for method, part in parts.items()}
                if existing != {part.method: part.amount for part in payment.payments}:
                    raise OrderConflict("A different payment is already recorded for this bill")
                reference = _upi_reference(session, order_id)
                return [OrderPaymentInput(**_payment_fields(parts[part.method], reference)) for part in payment.payments]
            if sum(_rupees_to_paise(part.amount) for part in payment.payments) != _rupees_to_paise(order.bill.amount_due):
                raise OrderConflict(f"Submitted amount does not match the amount due of {order.bill.amount_due}")
            session.add(_OrderPaymentRow(order_id=order_id, method=payment.payments[0].method, amount=payment.payments[0].amount))
            session.flush()
            session.add_all(_SplitPaymentRow(order_id=order_id, method=part.method, amount=part.amount) for part in payment.payments)
            reference = next((part.upi_reference for part in payment.payments if part.method == PaymentMethod.UPI), None)
            if reference is not None:
                session.add(_UpiReferenceRow(order_id=order_id, reference=reference))
            return payment.payments

    def update_upi_reference(
        self, order_id: int, reference: str | None, *, user_id: int, is_admin: bool
    ) -> UpiReferenceUpdate:
        with Session(self._engine) as session, session.begin():
            self._lock_order(session, order_id)
            _require_upi_payment(session, order_id)
            latest = _latest_upi_reference_request(session, order_id)
            if latest is not None and latest.status == "pending":
                raise OrderConflict("A UPI reference is already awaiting review")
            if not is_admin and (_upi_reference(session, order_id) is None or reference is None):
                raise OrderConflict("Captains can correct a saved reference or submit a missing one for review")
            _save_upi_reference(session, order_id, reference, user_id)
            return UpiReferenceUpdate(upi_reference=reference)

    def submit_upi_reference(self, order_id: int, reference: str, *, user_id: int) -> UpiReferenceRequest:
        with Session(self._engine) as session, session.begin():
            self._lock_order(session, order_id)
            _require_upi_payment(session, order_id)
            if _upi_reference(session, order_id) is not None:
                raise OrderConflict("This invoice already has a saved UPI reference")
            latest = _latest_upi_reference_request(session, order_id)
            if latest is not None and latest.status == "pending":
                if latest.requested_by_user_id == user_id and latest.upi_reference == reference:
                    return UpiReferenceRequest.model_validate(latest)
                raise OrderConflict("A UPI reference is already awaiting review")
            entry = _UpiReferenceRequestRow(
                order_id=order_id, upi_reference=reference, requested_by_user_id=user_id, requested_at=datetime.now(UTC),
            )
            session.add(entry)
            session.flush()
            return UpiReferenceRequest.model_validate(entry)

    def review_upi_reference(
        self, order_id: int, request_id: int, decision: UpiReferenceDecision, *, user_id: int
    ) -> UpiReferenceRequest:
        if not 1 <= request_id <= SQLITE_INTEGER_MAX:
            raise OrderResourceNotFound("UPI reference request not found")
        with Session(self._engine) as session, session.begin():
            self._lock_order(session, order_id)
            entry = session.get(_UpiReferenceRequestRow, request_id)
            if entry is None or entry.order_id != order_id:
                raise OrderResourceNotFound("UPI reference request not found")
            if entry.status == decision.status:
                return UpiReferenceRequest.model_validate(entry)
            if entry.status != "pending":
                raise OrderConflict("This request has already been reviewed")
            if decision.status == "approved":
                if _upi_reference(session, order_id) is not None:
                    raise OrderConflict("This invoice already has a saved UPI reference")
                _save_upi_reference(session, order_id, entry.upi_reference, user_id)
            entry.status = decision.status
            entry.reviewed_by_user_id = user_id
            entry.reviewed_at = datetime.now(UTC)
            return UpiReferenceRequest.model_validate(entry)
