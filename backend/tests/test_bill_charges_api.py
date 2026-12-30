import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from database import SQLITE_INTEGER_MAX, create_database_engine
from orders import migrate_bill_charges
from test_takeaway_order_api import assign_lunch_at_location, create_menu, create_sandwich, order_line


scenarios("bill_charges.feature")


@given(parsers.parse("an in-progress {order_type} order with a subtotal of 199.00"), target_fixture="order")
def make_order(client, order_type):
    menu_id = create_menu(client, "Lunch")
    item = create_sandwich(client, menu_id, "99.50", "175.00")
    restaurant_id = assign_lunch_at_location(client, "Central", menu_id, table_count=2)
    path = f"/restaurants/{restaurant_id}"
    path += "/tables/1/orders" if order_type == "dine_in" else "/orders"
    response = client.post(path, json={"items": [order_line(item["id"])]})
    assert response.status_code == 201, response.text
    return response.json()


@when(parsers.parse('packaging is set to "{packaging}" and delivery is set to "{delivery}"'), target_fixture="charge_update")
def update_charges(client, order, packaging, delivery):
    return client.put(f"/orders/{order['id']}/charges", json={"packaging_charge": packaging, "delivery_charge": delivery})


@when("the charge fields are omitted from the update")
def clear_charges(client, order, charge_update):
    assert charge_update.status_code == 200, charge_update.text
    response = client.put(f"/orders/{order['id']}/charges", json={})
    assert response.status_code == 200, response.text


@then(parsers.parse('billing shows packaging "{packaging}", delivery "{delivery}", and amount due "{due}"'))
def verify_charges(client, order, packaging, delivery, due):
    response = client.get(f"/orders/{order['id']}/billing")
    assert response.status_code == 200, response.text
    bill = response.json()
    assert (bill["total"], bill["packaging_charge"], bill["delivery_charge"], bill["amount_due"]) == (
        "199.00", packaging, delivery, due,
    )


@when(parsers.parse('the bill is finalized and paid for "{due}"'), target_fixture="finalized")
def finalize_and_pay(client, order, charge_update, due):
    assert charge_update.status_code == 200, charge_update.text
    charges = charge_update.json()
    response = client.post(f"/orders/{order['id']}/checkout", json={"order_total": "199.00", "amount_due": due})
    assert response.status_code == 200, response.text
    bill = response.json()
    assert bill["amount_due"] == due
    for field in ("packaging_charge", "delivery_charge"):
        assert bill[field] == charges[field]
    payment = client.post(f"/orders/{order['id']}/payment", json={"method": "cash", "amount": due})
    assert payment.status_code == 200, payment.text
    return bill


@then("the saved bill retains its charges and cannot be edited")
def verify_locked_bill(client, order, finalized):
    bill = client.get(f"/orders/{order['id']}/billing").json()
    assert bill["settled"] is True
    for field in ("total", "discount", "packaging_charge", "delivery_charge", "amount_due"):
        assert bill[field] == finalized[field]
    retry = client.post(
        f"/orders/{order['id']}/checkout", json={"order_total": "199.00", "amount_due": finalized["amount_due"]},
    )
    assert retry.status_code == 200, retry.text
    assert retry.json() == finalized
    assert client.put(f"/orders/{order['id']}/charges", json={}).status_code == 409


@then(parsers.parse("the charge update is rejected with status {status:d}"))
def verify_rejected(charge_update, status):
    assert charge_update.status_code == status, charge_update.text


@given("a flat promo reduces the item subtotal by 50.00")
def apply_promo(client, order):
    response = client.post("/promo-codes", json={"code": "LUNCH50", "discount": "50.00"})
    assert response.status_code == 201, response.text
    response = client.put(f"/orders/{order['id']}/promo-code", json={"code": "LUNCH50"})
    assert response.status_code == 200, response.text


def test_charges_survive_item_and_promo_changes_and_do_not_qualify_for_promos(client):
    order = make_order(client, "takeaway")
    assert update_charges(client, order, "10", "20.5").status_code == 200
    assert client.post("/promo-codes", json={"code": "MIN220", "discount": "50", "minimum_bill": "220"}).status_code == 201
    assert client.put(f"/orders/{order['id']}/promo-code", json={"code": "MIN220"}).status_code == 422
    promo = {"code": "TENPERCENT", "type": "percentage", "percentage": "10", "minimum_bill": "0", "maximum_discount": "100"}
    assert client.post("/promo-codes", json=promo).status_code == 201
    preview = client.put(f"/orders/{order['id']}/promo-code", json={"code": "TENPERCENT"}).json()
    assert (preview["discount"], preview["amount_due"]) == ("19.90", "209.60")
    response = client.patch(f"/orders/{order['id']}/items/{order['items'][0]['id']}", json={"quantity": 3})
    assert response.status_code == 200, response.text
    bill = client.get(f"/orders/{order['id']}/billing").json()
    assert (bill["total"], bill["discount"], bill["packaging_charge"], bill["delivery_charge"], bill["amount_due"]) == (
        "298.50", "29.85", "10.00", "20.50", "299.15",
    )


def test_checkout_rejects_missing_or_stale_amount_due_after_charge_change(client):
    order = make_order(client, "takeaway")
    assert update_charges(client, order, "10", "20").status_code == 200
    path = f"/orders/{order['id']}/checkout"
    assert client.post(path, json={"order_total": "199.00"}).status_code == 422
    assert client.post(path, json={"order_total": "199.00", "amount_due": "199.00"}).status_code == 409
    assert client.get(f"/orders/{order['id']}").json()["status"] == "in_progress"


@pytest.mark.parametrize("field", ["packaging_charge", "delivery_charge"])
@pytest.mark.parametrize("value", [None, 10, True, "", "1e2", "NaN"])
def test_charge_types_are_validated(client, field, value):
    order = make_order(client, "takeaway")
    assert client.put(f"/orders/{order['id']}/charges", json={field: value}).status_code == 422
    verify_charges(client, order, "0.00", "0.00", "199.00")


def test_combined_charge_overflow_rolls_back(client):
    order = make_order(client, "takeaway")
    maximum = f"{SQLITE_INTEGER_MAX // 100}.{SQLITE_INTEGER_MAX % 100:02}"
    assert update_charges(client, order, maximum, "0").status_code == 422
    verify_charges(client, order, "0.00", "0.00", "199.00")


def test_abandoned_orders_cannot_change_charges(client):
    order = make_order(client, "takeaway")
    assert update_charges(client, order, "10", "20").status_code == 200
    assert client.post(f"/orders/{order['id']}/abandon", json={"reason": "Customer left"}).status_code == 204
    assert client.put(f"/orders/{order['id']}/charges", json={}).status_code == 409
    verify_charges(client, order, "10.00", "20.00", "229.00")


def test_full_item_discount_does_not_waive_charges_or_release_a_dine_in_table(client):
    order = make_order(client, "dine_in")
    assert update_charges(client, order, "10", "0").status_code == 200
    assert client.post("/promo-codes", json={"code": "FREEITEMS", "discount": "199"}).status_code == 201
    assert client.put(f"/orders/{order['id']}/promo-code", json={"code": "FREEITEMS"}).status_code == 200
    checkout = client.post(f"/orders/{order['id']}/checkout", json={"order_total": "199", "amount_due": "10"})
    assert checkout.status_code == 200, checkout.text
    assert checkout.json()["settled"] is False
    occupied = client.get(f"/restaurants/{order['restaurant_id']}/tables/orders/current").json()
    assert [entry["order_id"] for entry in occupied] == [order["id"]]
    payment = client.post(f"/orders/{order['id']}/payment", json={"method": "cash", "amount": "10"})
    assert payment.status_code == 200, payment.text
    assert client.get(f"/restaurants/{order['restaurant_id']}/tables/orders/current").json() == []


def test_split_payment_and_accounting_include_charges(client):
    order = make_order(client, "takeaway")
    assert update_charges(client, order, "10", "20").status_code == 200
    checkout = client.post(f"/orders/{order['id']}/checkout", json={"order_total": "199", "amount_due": "229"})
    assert checkout.status_code == 200, checkout.text
    path = f"/orders/{order['id']}/payments"
    incorrect = [{"method": "cash", "amount": "99"}, {"method": "upi", "amount": "100"}]
    assert client.post(path, json={"payments": incorrect}).status_code == 409
    payments = [{"method": "cash", "amount": "129"}, {"method": "upi", "amount": "100"}]
    response = client.post(path, json={"payments": payments})
    assert response.status_code == 200, response.text
    report = client.get("/accounting").json()
    assert report["total"] == "229.00"
    assert report["totals_by_method"]["cash"] == "129.00"
    assert report["totals_by_method"]["upi"] == "100.00"
    assert all(entry["amount_due"] == "229.00" for entry in report["entries"])


def test_finalized_unpaid_charges_are_locked(client):
    order = make_order(client, "takeaway")
    assert update_charges(client, order, "10", "20").status_code == 200
    response = client.post(f"/orders/{order['id']}/checkout", json={"order_total": "199", "amount_due": "229"})
    assert response.status_code == 200, response.text
    assert client.put(f"/orders/{order['id']}/charges", json={}).status_code == 409
    verify_charges(client, order, "10.00", "20.00", "229.00")


def test_charges_require_access_to_the_order(client, anonymous, sign_in):
    order = make_order(client, "takeaway")
    response = client.post("/users", json={"name": "Other", "username": "other", "password": "correct-horse", "role": "captain"})
    assert response.status_code == 201, response.text
    assert sign_in("other").put(f"/orders/{order['id']}/charges", json={}).status_code == 404
    assert anonymous.put(f"/orders/{order['id']}/charges", json={}).status_code == 401


def test_assigned_captain_can_save_optional_charges(client, sign_in):
    order = make_order(client, "takeaway")
    response = client.post("/users", json={
        "name": "Captain", "username": "captain", "password": "correct-horse", "role": "captain",
        "restaurant_ids": [order["restaurant_id"]],
    })
    assert response.status_code == 201, response.text
    captain = sign_in("captain")
    assert update_charges(captain, order, "10", "20").status_code == 200
    verify_charges(captain, order, "10.00", "20.00", "229.00")


def test_charge_migration_preserves_legacy_amounts_and_is_repeatable(tmp_path):
    engine = create_database_engine(f"sqlite:///{tmp_path / 'legacy-charges.sqlite3'}")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE orders (id INTEGER PRIMARY KEY, status VARCHAR NOT NULL)")
            connection.exec_driver_sql("CREATE TABLE order_bills (order_id INTEGER PRIMARY KEY, total VARCHAR, discount VARCHAR, amount_due VARCHAR)")
            connection.exec_driver_sql("INSERT INTO orders VALUES (1, 'checked_out'), (2, 'in_progress')")
            connection.exec_driver_sql("INSERT INTO order_bills VALUES (1, '199.00', '50.00', '149.00')")
        migrate_bill_charges(engine)
        migrate_bill_charges(engine)
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT * FROM orders ORDER BY id").all() == [
                (1, "checked_out", "0.00", "0.00"), (2, "in_progress", "0.00", "0.00"),
            ]
            assert connection.exec_driver_sql("SELECT * FROM order_bills").one() == (
                1, "199.00", "50.00", "149.00", "0.00", "0.00",
            )
    finally:
        engine.dispose()
