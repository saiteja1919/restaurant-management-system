"""Create a standalone, fictional sales database for a local demo."""

from datetime import UTC, datetime, time, timedelta
from getpass import getpass
from os import getenv, link
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from sqlalchemy.orm import Session

from database import create_database_engine
from main import Base
from menus import _MenuItemRow, _MenuRow, _RestaurantMenuRow
from money import format_rupees
from orders import (
    OrderStatus, PaymentMethod, _OrderBillRow, _OrderItemRow, _OrderPaymentRow, _OrderRow,
    _SplitPaymentRow,
)
from restaurants import TableNameRow, _RestaurantRow
from sales_analytics import TIME_ZONE
from users import Role, UserInput, _UserRow, hash_password

TARGET = Path(__file__).with_name("sales-demo.sqlite3")
MENU = (
    ("Paneer tikka bowl", "Mains", 30000, 22),
    ("Coastal fish curry", "Mains", 42000, 14),
    ("Masala dosa", "Mains", 18000, 26),
    ("Jackfruit biryani", "Mains", 28000, 12),
    ("Pepper chicken", "Starters", 36000, 16),
    ("Ghee podi idli", "Starters", 15000, 12),
    ("Filter coffee", "Drinks", 9000, 24),
    ("Mango lassi", "Drinks", 13000, 10),
    ("Tender coconut pudding", "Dessert", 16000, 2),
    ("Ragi brownie", "Dessert", 14000, 1),
    ("Rose milk sundae", "Dessert", 18000, 0),
)


def add_demo_orders(session: Session, restaurant, items, admin_id: int, rng: Random) -> int:
    latest = datetime.now(TIME_ZONE).date() - timedelta(days=1)
    invoice = 0
    for offset in range(44, -1, -1):
        day = latest - timedelta(days=offset)
        demand = (11 if restaurant.table_count == 12 else 8) + rng.randrange(6)
        demand += 6 if day.weekday() >= 5 else 0
        for _ in range(demand):
            invoice += 1
            hour = rng.choices([11, 12, 13, 14, 16, 18, 19, 20, 21], [2, 8, 16, 10, 2, 8, 19, 15, 5])[0]
            opened = datetime.combine(day, time(hour, rng.randrange(60)), TIME_ZONE).astimezone(UTC)
            takeaway = rng.random() < 0.38
            contact = rng.randrange(1, 69) if rng.random() < 0.68 else None
            picks = rng.choices(items, weights=[entry[3] for entry in MENU], k=rng.randint(1, 4))
            lines = [
                _OrderItemRow(menu_item_id=item.id, portion="Regular", quantity=rng.choice([1, 1, 2, 3]),
                              unit_price_paise=item.prices["Regular"])
                for item in picks
            ]
            subtotal = sum(line.quantity * line.unit_price_paise for line in lines)
            packaging = 1500 if takeaway and rng.random() < 0.65 else 0
            delivery = 3500 if takeaway and rng.random() < 0.4 else 0
            discount = subtotal // 10 if rng.random() < 0.09 else 0
            due = subtotal + packaging + delivery - discount
            order = _OrderRow(
                restaurant_id=restaurant.id, type="takeaway" if takeaway else "dine_in",
                table_number=None if takeaway else rng.randint(1, restaurant.table_count),
                status=OrderStatus.CHECKED_OUT, invoice_number=invoice, created_at=opened,
                customer_name=f"Demo Guest {contact:02}" if contact else None,
                customer_email=f"guest{contact:02}@example.test" if contact else None,
                packaging_charge=format_rupees(packaging), delivery_charge=format_rupees(delivery),
                items=lines,
                bill=_OrderBillRow(
                    total=format_rupees(subtotal), discount=format_rupees(discount), amount_due=format_rupees(due),
                    packaging_charge=format_rupees(packaging), delivery_charge=format_rupees(delivery),
                    checked_out_at=opened + timedelta(minutes=rng.randint(5, 20) if takeaway else rng.randint(30, 80)),
                    checked_out_by_user_id=admin_id,
                ),
            )
            session.add(order)
            session.flush()
            if takeaway and rng.random() < 0.12:
                continue
            if rng.random() < 0.14:
                cash = due // 3
                session.add(_OrderPaymentRow(order_id=order.id, method=PaymentMethod.CASH, amount=format_rupees(cash)))
                session.flush()
                session.add_all([
                    _SplitPaymentRow(order_id=order.id, method=PaymentMethod.CASH, amount=format_rupees(cash)),
                    _SplitPaymentRow(order_id=order.id, method=PaymentMethod.UPI, amount=format_rupees(due - cash)),
                ])
            else:
                method = rng.choices([PaymentMethod.CASH, PaymentMethod.UPI, PaymentMethod.CARD], [31, 54, 15])[0]
                session.add(_OrderPaymentRow(order_id=order.id, method=method, amount=format_rupees(due)))
    return invoice


def seed(path: Path, admin: UserInput) -> int:
    engine = create_database_engine(f"sqlite:///{path}")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as session, session.begin():
            user = _UserRow(name=admin.name, username=admin.username, role=admin.role, password_hash=hash_password(admin.password))
            menu = _MenuRow(name="Demo Kitchen")
            branches = [
                _RestaurantRow(name="Copper Leaf · Demo", location="Jubilee Hills", table_count=12),
                _RestaurantRow(name="Coconut Yard · Demo", location="Banjara Hills", table_count=8),
            ]
            session.add_all([user, menu, *branches])
            session.flush()
            items = [_MenuItemRow(menu_id=menu.id, name=name, category=category, prices={"Regular": price})
                     for name, category, price, _ in MENU]
            session.add_all(items)
            for branch in branches:
                session.add(_RestaurantMenuRow(restaurant_id=branch.id, menu_id=menu.id))
                session.add(TableNameRow(restaurant_id=branch.id, table_number=1, name="Window 1"))
            session.flush()
            rng = Random(47)
            return sum(add_demo_orders(session, branch, items, user.id, rng) for branch in branches)
    finally:
        engine.dispose()


def main() -> None:
    if TARGET.exists():
        print(f"Demo database already exists at {TARGET}.")
        return
    password = getenv("SALES_DEMO_PASSWORD") or getpass("Demo admin password (8+ characters): ")
    admin = UserInput(name="Demo Admin", username="sales-demo", password=password, role=Role.ADMIN)
    with TemporaryDirectory(prefix="sales-demo-", dir=TARGET.parent) as directory:
        staged = Path(directory) / TARGET.name
        count = seed(staged, admin)
        # Publish only the completed database and never replace an existing file.
        try:
            link(staged, TARGET)
        except FileExistsError:
            print(f"Demo database already exists at {TARGET}.")
            return
    print(f"Created {count} fictional bills at {TARGET}. Sign in as {admin.username}.")


if __name__ == "__main__":
    main()
