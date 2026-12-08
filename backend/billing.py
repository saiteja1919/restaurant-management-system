import re
from collections.abc import Iterable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, PlainSerializer, StringConstraints
from sqlalchemy import CheckConstraint, Engine, ForeignKey, Index, Select, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from database import Base, SQLITE_INTEGER_MAX, SQLITE_INTEGER_MIN
from menus import MenuRepository, PriceInPaise
from restaurants import RestaurantMenuRepository
from users import UserRepository


class PaymentMethod(StrEnum):
    UPI = "upi"
    CASH = "cash"


class BillStatus(StrEnum):
    OPEN = "open"
    PAID = "paid"
    # Every item was removed before payment, which frees the table.
    VOID = "void"


def _normalize_phone(value: str) -> str:
    digits = re.sub(r"[\s().-]", "", value)
    if match := re.fullmatch(r"(?:\+?91|0)?([6-9][0-9]{9})", digits):
        return f"+91{match[1]}"
    if re.fullmatch(r"\+[1-9][0-9]{7,14}", digits) and not digits.startswith("+91"):
        return digits
    raise ValueError("Enter a 10-digit mobile number, or start with + and the country code")


def _as_utc(value: object) -> object:
    # SQLite drops the time zone; every stored time is UTC.
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


_Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
_Phone = Annotated[str, AfterValidator(_normalize_phone)]
_UtcTime = Annotated[datetime, BeforeValidator(_as_utc)]
_Rupees = Annotated[
    int,
    PlainSerializer(lambda paise: f"{paise // 100}.{paise % 100:02d}", return_type=str, when_used="json"),
]
MAX_QUANTITY = 999


class OrderItem(BaseModel):
    menu_item_id: Annotated[int, Field(strict=True, ge=SQLITE_INTEGER_MIN, le=SQLITE_INTEGER_MAX)]
    portion: str
    quantity: Annotated[int, Field(strict=True, ge=1, le=MAX_QUANTITY)]


class OrderInput(BaseModel):
    items: Annotated[list[OrderItem], Field(min_length=1, max_length=200)]


class BillItemReduction(BaseModel):
    quantity: Annotated[int, Field(strict=True, ge=0, le=MAX_QUANTITY)]
    reason: _Text


class CustomerInput(BaseModel):
    name: _Text
    phone: _Phone


class PaymentInput(BaseModel):
    method: PaymentMethod
    customer: CustomerInput
    # The total the guest was shown. Payment is refused if the bill has changed since.
    expected_total: PriceInPaise
    upi_reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None


class BillItem(BaseModel):
    id: int
    menu_item_id: int
    name: str
    portion: str
    unit_price: _Rupees
    quantity: int
    amount: _Rupees


class Customer(BaseModel):
    id: int
    name: str
    phone: str


class AccountingEntry(BaseModel):
    id: int
    bill_id: int
    restaurant_id: int
    table_number: int
    customer: Customer
    method: PaymentMethod
    amount: _Rupees
    upi_reference: str | None
    received_by: str
    received_at: _UtcTime


class Bill(BaseModel):
    id: int
    restaurant_id: int
    table_number: int
    status: BillStatus
    opened_at: _UtcTime
    opened_by: str
    items: list[BillItem]
    total: _Rupees
    payment: AccountingEntry | None


class AccountingPage(BaseModel):
    """Totals cover every entry that matches the filters, not only the ones on this page."""

    entries: list[AccountingEntry]
    count: int
    cash_total: _Rupees
    upi_total: _Rupees
    total: _Rupees


class BillingResourceNotFound(LookupError):
    pass


class BillingConflict(ValueError):
    """The request is valid but the bill or table is no longer in the state it needs."""


class InvalidOrder(ValueError):
    pass


class _CustomerRow(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    phone: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[datetime]


class _BillRow(Base):
    __tablename__ = "bills"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'paid', 'void')", name="ck_bills_status"),
        # One open bill per table, even when two people start it at the same moment.
        Index(
            "uq_bills_open_table",
            "restaurant_id",
            "table_number",
            unique=True,
            sqlite_where=text("status = 'open'"),
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), index=True)
    table_number: Mapped[int]
    status: Mapped[str]
    opened_at: Mapped[datetime]
    opened_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class _BillItemRow(Base):
    """Name and price are copied from the menu, so later menu edits don't change a bill."""

    __tablename__ = "bill_items"
    __table_args__ = (CheckConstraint("quantity >= 0", name="ck_bill_items_quantity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"), index=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id"))
    name: Mapped[str]
    portion: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]


class _BillChangeRow(Base):
    """History of every quantity change on a bill, with who made it and why."""

    __tablename__ = "bill_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_item_id: Mapped[int] = mapped_column(ForeignKey("bill_items.id"), index=True)
    old_quantity: Mapped[int]
    new_quantity: Mapped[int]
    reason: Mapped[str]
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime]


class _AccountingRow(Base):
    __tablename__ = "accounting"
    __table_args__ = (
        CheckConstraint("method IN ('upi', 'cash')", name="ck_accounting_method"),
        CheckConstraint("amount >= 0", name="ck_accounting_amount"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bill_id: Mapped[int] = mapped_column(ForeignKey("bills.id"), unique=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    method: Mapped[str]
    amount: Mapped[int]
    upi_reference: Mapped[str | None]
    received_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    received_at: Mapped[datetime] = mapped_column(index=True)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class BillingRepository:
    def __init__(
        self,
        engine: Engine,
        restaurants: RestaurantMenuRepository,
        menus: MenuRepository,
        users: UserRepository,
    ) -> None:
        self._engine = engine
        self._restaurants = restaurants
        self._menus = menus
        self._users = users

    # ---------- reading ----------

    def _entries(
        self, session: Session, query: Select[tuple[_AccountingRow, _CustomerRow, int]]
    ) -> list[AccountingEntry]:
        rows = session.execute(query).all()
        names = self._users.get_names(entry.received_by for entry, _, _ in rows)
        return [
            AccountingEntry(
                id=entry.id,
                bill_id=entry.bill_id,
                restaurant_id=entry.restaurant_id,
                table_number=table_number,
                customer=Customer(id=customer.id, name=customer.name, phone=customer.phone),
                method=PaymentMethod(entry.method),
                amount=entry.amount,
                upi_reference=entry.upi_reference,
                received_by=names[entry.received_by],
                received_at=entry.received_at,
            )
            for entry, customer, table_number in rows
        ]

    @staticmethod
    def _entries_query() -> Select[tuple[_AccountingRow, _CustomerRow, int]]:
        return (
            select(_AccountingRow, _CustomerRow, _BillRow.table_number)
            .join(_CustomerRow, _CustomerRow.id == _AccountingRow.customer_id)
            .join(_BillRow, _BillRow.id == _AccountingRow.bill_id)
        )

    def _to_bills(self, session: Session, rows: list[_BillRow]) -> list[Bill]:
        ids = [row.id for row in rows]
        items: dict[int, list[BillItem]] = {bill_id: [] for bill_id in ids}
        query = (
            select(_BillItemRow)
            .where(_BillItemRow.bill_id.in_(ids), _BillItemRow.quantity > 0)
            .order_by(_BillItemRow.id)
        )
        for item in session.scalars(query):
            items[item.bill_id].append(
                BillItem(
                    id=item.id,
                    menu_item_id=item.menu_item_id,
                    name=item.name,
                    portion=item.portion,
                    unit_price=item.unit_price,
                    quantity=item.quantity,
                    amount=item.unit_price * item.quantity,
                )
            )
        payments = {
            entry.bill_id: entry
            for entry in self._entries(
                session, self._entries_query().where(_AccountingRow.bill_id.in_(ids))
            )
        }
        names = self._users.get_names(row.opened_by for row in rows)
        return [
            Bill(
                id=row.id,
                restaurant_id=row.restaurant_id,
                table_number=row.table_number,
                status=BillStatus(row.status),
                opened_at=row.opened_at,
                opened_by=names[row.opened_by],
                items=items[row.id],
                total=sum(item.amount for item in items[row.id]),
                payment=payments.get(row.id),
            )
            for row in rows
        ]

    def get_bill(self, bill_id: int) -> Bill:
        if not SQLITE_INTEGER_MIN <= bill_id <= SQLITE_INTEGER_MAX:
            raise BillingResourceNotFound("Bill not found")
        with Session(self._engine) as session:
            row = session.get(_BillRow, bill_id)
            if row is None:
                raise BillingResourceNotFound("Bill not found")
            return self._to_bills(session, [row])[0]

    def list_open_bills(self, restaurant_id: int) -> list[Bill]:
        query = (
            select(_BillRow)
            .where(_BillRow.restaurant_id == restaurant_id, _BillRow.status == BillStatus.OPEN)
            .order_by(_BillRow.table_number)
        )
        with Session(self._engine) as session:
            return self._to_bills(session, list(session.scalars(query)))

    def list_accounting(
        self,
        restaurant_id: int | None = None,
        method: PaymentMethod | None = None,
        received_from: datetime | None = None,
        received_before: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AccountingPage:
        filters = []
        if restaurant_id is not None:
            filters.append(_AccountingRow.restaurant_id == restaurant_id)
        if method is not None:
            filters.append(_AccountingRow.method == method)
        if received_from is not None:
            filters.append(
                _AccountingRow.received_at >= received_from.astimezone(UTC).replace(tzinfo=None)
            )
        if received_before is not None:
            filters.append(
                _AccountingRow.received_at < received_before.astimezone(UTC).replace(tzinfo=None)
            )
        totals = (
            select(_AccountingRow.method, func.count(), func.sum(_AccountingRow.amount))
            .where(*filters)
            .group_by(_AccountingRow.method)
        )
        page = (
            self._entries_query()
            .where(*filters)
            .order_by(_AccountingRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        with Session(self._engine) as session:
            by_method = {name: (count, int(total)) for name, count, total in session.execute(totals)}
            _, cash = by_method.get(PaymentMethod.CASH, (0, 0))
            _, upi = by_method.get(PaymentMethod.UPI, (0, 0))
            return AccountingPage(
                entries=self._entries(session, page),
                count=sum(count for count, _ in by_method.values()),
                cash_total=cash,
                upi_total=upi,
                total=cash + upi,
            )

    # ---------- writing ----------

    @staticmethod
    def _lock_open_bill(session: Session, *where: object) -> _BillRow | None:
        """Find an open bill and hold its write lock, so edits and payment can't overlap.

        This must be the first statement of the transaction.
        """
        bill_id = session.scalar(
            update(_BillRow)
            .where(_BillRow.status == BillStatus.OPEN, *where)
            .values(status=BillStatus.OPEN.value)
            .returning(_BillRow.id)
        )
        return None if bill_id is None else session.get(_BillRow, bill_id)

    def _require_open_bill(self, session: Session, bill_id: int) -> _BillRow:
        row = self._lock_open_bill(session, _BillRow.id == bill_id)
        if row is None:
            raise BillingConflict("This bill is already closed")
        return row

    @staticmethod
    def _bill_total(session: Session, bill_id: int) -> int:
        rows = session.scalars(select(_BillItemRow).where(_BillItemRow.bill_id == bill_id))
        return sum(row.unit_price * row.quantity for row in rows)

    def add_items(
        self, restaurant_id: int, table_number: int, items: Iterable[OrderItem], user_id: int
    ) -> Bill:
        """Add items to the table's open bill, opening one if the table is free."""
        restaurant = self._restaurants.get_restaurant(restaurant_id)
        if restaurant is None:
            raise BillingResourceNotFound("Restaurant not found")
        if not 1 <= table_number <= restaurant.table_count:
            raise BillingResourceNotFound("Table not found")

        items = list(items)
        served = self._menus.get_served_items(restaurant_id, {item.menu_item_id for item in items})
        for item in items:
            menu_item = served.get(item.menu_item_id)
            if menu_item is None:
                raise InvalidOrder(f"Item {item.menu_item_id} is not served at this restaurant")
            if item.portion not in menu_item.prices:
                raise InvalidOrder(f"{menu_item.name} has no “{item.portion}” portion")

        now = _now()
        with Session(self._engine) as session, session.begin():
            bill = self._lock_open_bill(
                session,
                _BillRow.restaurant_id == restaurant_id,
                _BillRow.table_number == table_number,
            )
            reason = "Added to the order"
            if bill is None:
                reason = "First order"
                bill = _BillRow(
                    restaurant_id=restaurant_id,
                    table_number=table_number,
                    status=BillStatus.OPEN.value,
                    opened_at=now,
                    opened_by=user_id,
                )
                session.add(bill)
                try:
                    session.flush()
                except IntegrityError as error:
                    raise BillingConflict("Someone else just opened this table. Try again.") from error

            for item in items:
                menu_item = served[item.menu_item_id]
                price = menu_item.prices[item.portion]
                # An item whose name or price changed since it was ordered gets its own line.
                line = session.scalars(
                    select(_BillItemRow).where(
                        _BillItemRow.bill_id == bill.id,
                        _BillItemRow.menu_item_id == menu_item.id,
                        _BillItemRow.name == menu_item.name,
                        _BillItemRow.portion == item.portion,
                        _BillItemRow.unit_price == price,
                    )
                ).first()
                if line is None:
                    line = _BillItemRow(
                        bill_id=bill.id,
                        menu_item_id=menu_item.id,
                        name=menu_item.name,
                        portion=item.portion,
                        unit_price=price,
                        quantity=0,
                    )
                    session.add(line)
                    session.flush()
                old_quantity = line.quantity
                line.quantity += item.quantity
                if line.quantity > MAX_QUANTITY:
                    raise InvalidOrder(f"A bill can have at most {MAX_QUANTITY} of {menu_item.name}")
                session.add(
                    _BillChangeRow(
                        bill_item_id=line.id,
                        old_quantity=old_quantity,
                        new_quantity=line.quantity,
                        reason=reason,
                        changed_by=user_id,
                        changed_at=now,
                    )
                )
                session.flush()
            if self._bill_total(session, bill.id) > SQLITE_INTEGER_MAX:
                raise InvalidOrder("The bill total is too large")
            bill_id = bill.id
        return self.get_bill(bill_id)

    def reduce_item(
        self, bill_id: int, bill_item_id: int, change: BillItemReduction, user_id: int
    ) -> Bill:
        """Lower an item's quantity, or remove it with 0. Removing the last item frees the table."""
        with Session(self._engine) as session, session.begin():
            bill = self._require_open_bill(session, bill_id)
            line = (
                session.get(_BillItemRow, bill_item_id)
                if SQLITE_INTEGER_MIN <= bill_item_id <= SQLITE_INTEGER_MAX
                else None
            )
            if line is None or line.bill_id != bill_id or line.quantity == 0:
                raise BillingResourceNotFound("Bill item not found")
            if change.quantity >= line.quantity:
                raise BillingConflict(f"The bill has only {line.quantity} of {line.name}")
            session.add(
                _BillChangeRow(
                    bill_item_id=line.id,
                    old_quantity=line.quantity,
                    new_quantity=change.quantity,
                    reason=change.reason,
                    changed_by=user_id,
                    changed_at=_now(),
                )
            )
            line.quantity = change.quantity
            session.flush()
            has_items = session.scalar(
                select(_BillItemRow.id)
                .where(_BillItemRow.bill_id == bill_id, _BillItemRow.quantity > 0)
                .limit(1)
            )
            if has_items is None:
                bill.status = BillStatus.VOID.value
        return self.get_bill(bill_id)

    def pay_bill(self, bill_id: int, payment: PaymentInput, user_id: int) -> Bill:
        """Save the customer, record the payment in accounting and close the bill, all or nothing."""
        now = _now()
        with Session(self._engine) as session, session.begin():
            bill = self._require_open_bill(session, bill_id)
            total = self._bill_total(session, bill_id)
            if total != payment.expected_total:
                raise BillingConflict("The bill has changed. Check the new total before collecting payment.")

            customer = session.scalars(
                select(_CustomerRow).where(_CustomerRow.phone == payment.customer.phone)
            ).one_or_none()
            if customer is None:
                customer = _CustomerRow(phone=payment.customer.phone, created_at=now)
                session.add(customer)
            customer.name = payment.customer.name
            session.flush()

            is_upi = payment.method == PaymentMethod.UPI
            session.add(
                _AccountingRow(
                    bill_id=bill_id,
                    restaurant_id=bill.restaurant_id,
                    customer_id=customer.id,
                    method=payment.method.value,
                    amount=total,
                    upi_reference=(payment.upi_reference or None) if is_upi else None,
                    received_by=user_id,
                    received_at=now,
                )
            )
            bill.status = BillStatus.PAID.value
        return self.get_bill(bill_id)
