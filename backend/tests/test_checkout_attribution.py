from contextlib import closing
from datetime import UTC, datetime
from sqlite3 import connect

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from conftest import PASSWORD
from database import create_database_engine
from orders import migrate_checkout_attribution
from test_takeaway_order_api import assign_lunch_at_location, check_out, create_menu, create_sandwich, get_order, order_line


scenarios("checkout_attribution.feature")


@pytest.fixture
def restaurant_menu(client):
    menu_id = create_menu(client, "Lunch")
    restaurant_id = assign_lunch_at_location(client, "Central", menu_id, table_count=1)
    sandwich = create_sandwich(client, menu_id, "99.50", "175.00")
    return restaurant_id, sandwich["id"]


@pytest.fixture
def captain(client, sign_in, restaurant_menu):
    response = client.post(
        "/users",
        json={
            "name": "Ravi",
            "username": "ravi",
            "password": PASSWORD,
            "role": "captain",
            "restaurant_ids": [restaurant_menu[0]],
        },
    )
    assert response.status_code == 201, response.text
    return sign_in("ravi"), response.json()["id"]


def open_order(client, restaurant_menu, order_type="takeaway"):
    restaurant_id, item_id = restaurant_menu
    path = "tables/1/orders" if order_type == "dine-in" else "orders"
    response = client.post(f"/restaurants/{restaurant_id}/{path}", json={"items": [order_line(item_id)]})
    assert response.status_code == 201, response.text
    return response.json()


def saved_attribution(database, order_id):
    return database.execute(
        "SELECT checked_out_by_user_id, checked_out_at FROM order_bills WHERE order_id = ?", (order_id,)
    ).fetchone()


@given("I am signed in as the user assigned to the restaurant")
def verify_captain_session(captain):
    client, user_id = captain
    assert client.get("/auth/me").json()["id"] == user_id


@given(parsers.parse("the restaurant has an in-progress {order_type} order"), target_fixture="order")
def opened_order(client, restaurant_menu, order_type):
    return open_order(client, restaurant_menu, order_type)


@when("I successfully check out the order", target_fixture="checkout_started_at")
def checkout_as_captain(captain, order):
    started_at = datetime.now(UTC)
    response = check_out(captain[0], order, "199.00")
    assert response.status_code == 200, response.text
    return started_at


@then("the finalized bill records my user ID and the server's checkout time")
def verify_attribution(captain, order, saved_database, checkout_started_at):
    user_id, timestamp = saved_attribution(saved_database, order["id"])
    assert user_id == captain[1]
    assert checkout_started_at <= datetime.fromisoformat(timestamp).replace(tzinfo=UTC) <= datetime.now(UTC)


@given("an order has been checked out with a recorded user ID and checkout time", target_fixture="finalized")
def finalized_order(client, captain, restaurant_menu, saved_database):
    order = open_order(client, restaurant_menu)
    response = check_out(captain[0], order, "199.00")
    assert response.status_code == 200, response.text
    attribution = saved_attribution(saved_database, order["id"])
    assert attribution[0] == captain[1] and attribution[1] is not None
    return order, response.json(), attribution


@when("checkout is retried with the same amounts", target_fixture="retry")
def retry_as_admin(client, finalized):
    return check_out(client, finalized[0], "199.00")


@then("the backend returns the same finalized bill")
def verify_same_bill(retry, finalized):
    assert retry.status_code == 200, retry.text
    assert retry.json() == finalized[1]


@then("its recorded user ID and checkout time stay the same")
def verify_preserved_attribution(saved_database, finalized):
    assert saved_attribution(saved_database, finalized[0]["id"]) == finalized[2]


@given("an in-progress order has a subtotal of 199.00", target_fixture="order")
def open_order_for_rejected_checkout(client, restaurant_menu):
    return open_order(client, restaurant_menu)


@when("I try to check out with a subtotal of 175.00", target_fixture="rejected_checkout")
def try_stale_checkout(captain, order):
    return check_out(captain[0], order, "175.00")


@then("checkout is rejected")
def verify_checkout_rejected(rejected_checkout):
    assert rejected_checkout.status_code == 409, rejected_checkout.text


@then("the order stays in progress with no finalized bill or checkout attribution")
def verify_no_bill(client, order, saved_database):
    assert get_order(client, order["id"])["status"] == "in_progress"
    assert saved_attribution(saved_database, order["id"]) is None


@given("a bill was finalized before checkout attribution was available", target_fixture="order")
def save_legacy_bill(client, restaurant_menu, tmp_path):
    order = open_order(client, restaurant_menu)
    with closing(connect(tmp_path / "restaurants.sqlite3")) as connection, connection:
        connection.execute("UPDATE orders SET status = 'checked_out' WHERE id = ?", (order["id"],))
        connection.execute(
            "INSERT INTO order_bills (order_id, total, discount, amount_due) VALUES (?, '199.00', '0.00', '199.00')",
            (order["id"],),
        )
    return order


@when("the bill is read or its checkout is retried", target_fixture="legacy_responses")
def read_and_retry_legacy_bill(client, order):
    return client.get(f"/orders/{order['id']}/billing"), check_out(client, order, "199.00")


@then("the saved bill is returned")
def verify_legacy_bill(legacy_responses, order):
    for response in legacy_responses:
        assert response.status_code == 200, response.text
        bill = response.json()
        assert (bill["order_id"], bill["total"], bill["amount_due"]) == (order["id"], "199.00", "199.00")
    assert legacy_responses[0].json()["checked_out_at"] is None
    assert "checked_out_by" not in legacy_responses[0].json()


@then("its checkout user and time remain unknown")
def verify_unknown_attribution(saved_database, order):
    assert saved_attribution(saved_database, order["id"]) == (None, None)


def invoice_views(viewer, order):
    views = []
    for path in ("/orders", f"/restaurants/{order['restaurant_id']}/orders"):
        response = viewer.get(path)
        assert response.status_code == 200, response.text
        (entry,) = [entry for entry in response.json()["orders"] if entry["id"] == order["id"]]
        views.append(entry)
    response = viewer.get(f"/orders/{order['id']}/billing")
    assert response.status_code == 200, response.text
    return [*views, response.json()]


@when("an admin views the invoice in the order lists and billing details", target_fixture="views")
def read_as_admin(client, finalized):
    return invoice_views(client, finalized[0])


@when("the assigned captain views the invoice in the order lists and billing details", target_fixture="views")
def read_as_captain(captain, finalized):
    return invoice_views(captain[0], finalized[0])


def verify_checkout_time(views, finalized):
    timestamp = datetime.fromisoformat(finalized[2][1]).replace(tzinfo=UTC)
    for view in views:
        assert datetime.fromisoformat(view["checked_out_at"]) == timestamp
        assert "checked_out_by_user_id" not in view


@then("the responses include the recorded checkout time and the biller's name")
def verify_admin_can_see_name(views, finalized):
    verify_checkout_time(views, finalized)
    assert all(view["checked_out_by"] == "Ravi" for view in views)


@then("the responses include the recorded checkout time without the biller's identity")
def verify_captain_cannot_see_name(views, finalized):
    verify_checkout_time(views, finalized)
    assert all("checked_out_by" not in view for view in views)


def test_migrate_existing_bills_preserves_amounts_and_leaves_attribution_unknown():
    engine = create_database_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE orders (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql(
                "CREATE TABLE order_bills (order_id INTEGER PRIMARY KEY REFERENCES orders(id), "
                "total VARCHAR NOT NULL, discount VARCHAR NOT NULL, amount_due VARCHAR NOT NULL)"
            )
            connection.exec_driver_sql("INSERT INTO orders VALUES (42)")
            connection.exec_driver_sql("INSERT INTO order_bills VALUES (42, '199.00', '50.00', '149.00')")

        migrate_checkout_attribution(engine)
        migrate_checkout_attribution(engine)

        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT * FROM order_bills").all() == [
                (42, "199.00", "50.00", "149.00", None, None)
            ]
            foreign_keys = connection.exec_driver_sql("PRAGMA foreign_key_list(order_bills)").mappings().all()
            assert any(key["from"] == "checked_out_by_user_id" and key["table"] == "users" for key in foreign_keys)
    finally:
        engine.dispose()
