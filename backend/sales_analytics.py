"""Read-only reporting over finalized invoices and their saved order details."""

import re
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import CTE, Engine, and_, func, select
from sqlalchemy.orm import Session

from menus import RestaurantItemStatus, _MenuItemRow, _MenuRow, _RestaurantItemRow, _RestaurantMenuRow
from money import format_rupees, rupees_to_paise
from orders import (
    OrderStatus, PaymentMethod, _OrderBillRow, _OrderItemRow, _OrderRow,
    _accounting_payments, _filter_accounting_orders, _use_utc_for_naive_timestamp,
)
from restaurants import TableNameRow, _RestaurantRow

TIME_ZONE = ZoneInfo("Asia/Kolkata")
SalesGrouping = Literal["day", "week", "month"]
MAX_TREND_BUCKETS = 366


class InvalidSalesRange(ValueError):
    pass


class SalesTrend(BaseModel):
    start: date
    billed: str
    bills: int


class SalesItem(BaseModel):
    id: int
    name: str
    units: int
    sales: str


class SalesTable(BaseModel):
    restaurant_id: int
    restaurant: str
    location: str
    number: int
    name: str
    bills: int


class SalesCustomer(BaseModel):
    name: str
    contact: str
    visits: int
    billed: str


class CustomerInsights(BaseModel):
    identified_bills: int
    repeat_customers: int
    customers: list[SalesCustomer]


class SalesReport(BaseModel):
    billed: str
    collected: str
    outstanding: str
    bills: int
    average_bill: str
    undated_bills: int
    payments: dict[PaymentMethod, str]
    trend: list[SalesTrend]
    hourly_orders: list[int]
    top_items: list[SalesItem]
    slow_items: list[SalesItem]
    zero_sales_items: list[SalesItem]
    tables: list[SalesTable]
    customers: CustomerInsights


def checkout_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    if end < start:
        raise InvalidSalesRange("End date must be on or after the start date.")
    try:
        return (
            datetime.combine(start, time.min, TIME_ZONE).astimezone(UTC),
            datetime.combine(end + timedelta(days=1), time.min, TIME_ZONE).astimezone(UTC),
        )
    except OverflowError as error:
        raise InvalidSalesRange("Date is outside the supported range.") from error


def _bucket(day: date, grouping: SalesGrouping) -> date:
    if grouping == "week":
        return day - timedelta(days=day.weekday())
    if grouping == "month":
        return day.replace(day=1)
    return day


def _buckets(start: date, end: date, grouping: SalesGrouping) -> Iterator[date]:
    current = _bucket(start, grouping)
    last = _bucket(end, grouping)
    while current < last:
        yield current
        if grouping == "month":
            current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
        else:
            current += timedelta(days=7 if grouping == "week" else 1)
    yield last


def _local(timestamp: datetime) -> datetime:
    return _use_utc_for_naive_timestamp(timestamp).astimezone(TIME_ZONE)


def _customer_key(phone: str | None, email: str | None) -> tuple[str, str] | None:
    if phone and re.fullmatch(r"[+0-9 ().-]+", phone):
        digits = re.sub(r"[^0-9]", "", phone)
        if digits.startswith("00"):
            digits = digits[2:]
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if 7 <= len(digits) <= 15:
            return "phone", digits
    email = (email or "").strip().lower()
    if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return "email", email
    return None


def _mask(key: tuple[str, str]) -> str:
    kind, value = key
    return "•••• " + value[-4:] if kind == "phone" else value[0] + "•••@•••"


def _item_rankings(session: Session, cohort: CTE, restaurant_id: int | None) -> tuple[list[SalesItem], list[SalesItem], list[SalesItem]]:
    item_name = _MenuItemRow.name if restaurant_id is None else func.coalesce(_RestaurantItemRow.name, _MenuItemRow.name)
    sales = (
        select(
            _MenuItemRow.id, item_name.label("name"),
            _OrderItemRow.quantity, _OrderItemRow.unit_price_paise,
        )
        .select_from(_OrderItemRow)
        .join(cohort, cohort.c.id == _OrderItemRow.order_id)
        .join(_MenuItemRow, _MenuItemRow.id == _OrderItemRow.menu_item_id)
        .where(_OrderItemRow.removed.is_(False))
    )
    if restaurant_id is not None:
        sales = sales.outerjoin(
            _RestaurantItemRow,
            and_(_RestaurantItemRow.menu_item_id == _MenuItemRow.id, _RestaurantItemRow.restaurant_id == restaurant_id),
        )
    units: Counter[int] = Counter()
    value: Counter[int] = Counter()
    names = {}
    # A report can exceed the database's integer range even when every bill fits.
    for row in session.execute(sales.execution_options(yield_per=256)):
        units[row.id] += row.quantity
        value[row.id] += row.quantity * row.unit_price_paise
        names[row.id] = row.name

    def rank(direction: int) -> list[SalesItem]:
        ids = sorted(units, key=lambda item_id: (direction * units[item_id], names[item_id], item_id))[:10]
        return [SalesItem(id=item, name=names[item], units=units[item], sales=format_rupees(value[item]))
                for item in ids]

    available = (
        select(_MenuItemRow.id, item_name.label("name"))
        .join(_MenuRow, _MenuRow.id == _MenuItemRow.menu_id)
        .join(_RestaurantMenuRow, _RestaurantMenuRow.menu_id == _MenuRow.id)
        .join(_RestaurantRow, _RestaurantRow.id == _RestaurantMenuRow.restaurant_id)
        .outerjoin(_RestaurantItemRow, and_(
            _RestaurantItemRow.menu_item_id == _MenuItemRow.id,
            _RestaurantItemRow.restaurant_id == _RestaurantRow.id,
        ))
        .where(
            _RestaurantRow.is_archived.is_(False), _MenuRow.is_archived.is_(False),
            _MenuItemRow.is_discontinued.is_(False),
            func.coalesce(_RestaurantItemRow.status, RestaurantItemStatus.AVAILABLE) == RestaurantItemStatus.AVAILABLE,
        )
        .distinct().order_by(item_name, _MenuItemRow.id)
    )
    if restaurant_id is not None:
        available = available.where(_RestaurantRow.id == restaurant_id)
    zero = [SalesItem(id=row.id, name=row.name, units=0, sales="0.00")
            for row in session.execute(available) if row.id not in units]
    return rank(-1), rank(1), zero


class SalesAnalyticsRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def report(self, restaurant_id: int | None, start: date, end: date, grouping: SalesGrouping) -> SalesReport:
        after, before = checkout_bounds(start, end)
        trend_dates = []
        for bucket in _buckets(start, end, grouping):
            if len(trend_dates) >= MAX_TREND_BUCKETS:
                raise InvalidSalesRange("Choose a shorter date range or a coarser grouping.")
            trend_dates.append(bucket)
        finalized = (
            select(
                _OrderRow.id, _OrderRow.restaurant_id, _OrderRow.table_number, _OrderRow.customer_phone,
                _OrderRow.customer_email, _OrderRow.customer_name, _OrderRow.created_at,
                _OrderBillRow.checked_out_at, _OrderBillRow.amount_due,
            )
            .join(_OrderBillRow, _OrderBillRow.order_id == _OrderRow.id)
            .where(_OrderRow.status == OrderStatus.CHECKED_OUT)
        )
        cohort = _filter_accounting_orders(finalized, restaurant_id, after, before).cte("sales_cohort")
        undated = _filter_accounting_orders(
            finalized.with_only_columns(func.count()).where(_OrderBillRow.checked_out_at.is_(None)),
            restaurant_id, None, None,
        )
        bill_rows = (
            select(cohort, _RestaurantRow.name.label("restaurant"), _RestaurantRow.location,
                   TableNameRow.name.label("table_name"))
            .join(_RestaurantRow, _RestaurantRow.id == cohort.c.restaurant_id)
            .outerjoin(TableNameRow, and_(
                TableNameRow.restaurant_id == cohort.c.restaurant_id,
                TableNameRow.table_number == cohort.c.table_number,
            ))
        )
        payments = _accounting_payments()
        payment_rows = select(payments.c.method, payments.c.amount).join(cohort, cohort.c.id == payments.c.order_id)

        billed = bill_count = 0
        daily_sales: Counter[date] = Counter()
        daily_bills: Counter[date] = Counter()
        hours = [0] * 24
        tables: Counter[tuple[int, str, str, int, str]] = Counter()
        visits: Counter[tuple[str, str]] = Counter()
        spend: Counter[tuple[str, str]] = Counter()
        names: dict[tuple[str, str], tuple[datetime, int, str]] = {}
        collections = dict.fromkeys(PaymentMethod, 0)

        with Session(self._engine) as session:
            # Each section must see the same bills and payment state.
            if self._engine.dialect.name == "postgresql":
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            else:
                session.connection().exec_driver_sql("BEGIN")
            for row in session.execute(bill_rows.execution_options(yield_per=256)):
                amount = rupees_to_paise(row.amount_due)
                bucket = _bucket(_local(row.checked_out_at).date(), grouping)
                billed += amount
                bill_count += 1
                daily_sales[bucket] += amount
                daily_bills[bucket] += 1
                hours[_local(row.created_at).hour] += 1
                if row.table_number is not None:
                    label = row.table_name or f"Table {row.table_number}"
                    tables[row.restaurant_id, row.restaurant, row.location, row.table_number, label] += 1
                key = _customer_key(row.customer_phone, row.customer_email)
                if key is not None:
                    visits[key] += 1
                    spend[key] += amount
                    if row.customer_name and row.customer_name.strip():
                        candidate = (row.checked_out_at, row.id, row.customer_name.strip())
                        names[key] = max(candidate, names.get(key, candidate))
            for method, amount in session.execute(payment_rows.execution_options(yield_per=256)):
                collections[PaymentMethod(method)] += rupees_to_paise(amount)
            top_items, slow_items, zero_sales_items = _item_rankings(session, cohort, restaurant_id)
            undated_count = session.execute(undated).scalar_one()

        customers = [
            SalesCustomer(name=names[key][2] if key in names else "Customer", contact=_mask(key),
                          visits=visits[key], billed=format_rupees(spend[key]))
            for key in sorted(visits, key=lambda key: (-visits[key], -spend[key], key))
        ]
        collected = sum(collections.values())
        return SalesReport(
            billed=format_rupees(billed), collected=format_rupees(collected),
            outstanding=format_rupees(billed - collected), bills=bill_count,
            average_bill=format_rupees((billed * 2 + bill_count) // (2 * bill_count) if bill_count else 0),
            undated_bills=undated_count,
            payments={method: format_rupees(amount) for method, amount in collections.items()},
            trend=[SalesTrend(start=day, billed=format_rupees(daily_sales[day]), bills=daily_bills[day])
                   for day in trend_dates],
            hourly_orders=hours, top_items=top_items, slow_items=slow_items, zero_sales_items=zero_sales_items,
            tables=[SalesTable(restaurant_id=restaurant, restaurant=label, location=location, number=number, name=name, bills=count)
                    for (restaurant, label, location, number, name), count in sorted(tables.items(), key=lambda pair: (-pair[1], pair[0]))],
            customers=CustomerInsights(identified_bills=sum(visits.values()), customers=customers,
                                       repeat_customers=sum(count > 1 for count in visits.values())),
        )
