import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from conftest import PASSWORD
from test_takeaway_order_api import (
    assign_lunch_at_location,
    check_out,
    create_menu,
    create_sandwich,
    customer_details,
    get_order,
    order_line,
    register_promo_code,
)

scenarios("dine_in_orders.feature")


@given("a captain is assigned to a restaurant with two tables and a menu", target_fixture="restaurant_id")
def prepare_restaurant(client, dining_menu_id):
    restaurant_id = assign_lunch_at_location(client, "Central", dining_menu_id, table_count=2)
    response = client.post(
        "/users",
        json={
            "name": "Ravi",
            "username": "ravi",
            "password": PASSWORD,
            "role": "captain",
            "restaurant_ids": [restaurant_id],
        },
    )
    assert response.status_code == 201, response.text
    return restaurant_id


@pytest.fixture
def captain(sign_in, restaurant_id):
    return sign_in("ravi")


@pytest.fixture
def sandwich(client, dining_menu_id):
    return create_sandwich(client, dining_menu_id, "99.50", "175.00")


@pytest.fixture
def dining_menu_id(client):
    return create_menu(client, "Lunch")


def table_orders_path(restaurant_id, table_number):
    return f"/restaurants/{restaurant_id}/tables/{table_number}/orders"


def current_order(captain, restaurant_id, table_number=1):
    return captain.get(f"{table_orders_path(restaurant_id, table_number)}/current")


@when(
    parsers.parse("the captain tries to open an order at table {table_number:d}"),
    target_fixture="new_order",
)
def open_order(captain, restaurant_id, sandwich, table_number):
    return captain.post(
        table_orders_path(restaurant_id, table_number),
        json={"items": [order_line(sandwich["id"])]},
    )


@given("the captain has opened an order at table 1", target_fixture="order")
def open_first_order(captain, restaurant_id, sandwich):
    response = open_order(captain, restaurant_id, sandwich, table_number=1)
    assert response.status_code == 201, response.text
    return response.json()


@then("the order is in progress with table number 1 and no pickup number or customer details")
def verify_dine_in_order(order, restaurant_id):
    assert order["restaurant_id"] == restaurant_id
    assert order["type"] == "dine_in"
    assert order["status"] == "in_progress"
    assert order["table_number"] == 1
    assert order.get("pickup_number") is None
    assert customer_details(order) == {"name": None, "phone": None, "email": None}


@then("table 1 and the order ID both show the saved order")
def verify_order_lookups(captain, restaurant_id, order):
    response = current_order(captain, restaurant_id)
    assert response.status_code == 200, response.text
    assert response.json() == get_order(captain, order["id"]) == order


@when("the captain adds another item by order ID")
def add_item(captain, order, sandwich):
    line = order_line(sandwich["id"], "Full", 1)
    response = captain.post(f"/orders/{order['id']}/items", json=line)
    assert response.status_code == 201, response.text


@then("table 1 shows both order lines")
def verify_order_items(captain, restaurant_id):
    response = current_order(captain, restaurant_id)
    assert response.status_code == 200, response.text
    assert {item["portion"] for item in response.json()["items"]} == {"Half", "Full"}


@then(parsers.parse("the new order request returns {status:d}"))
def verify_order_response(new_order, status):
    assert new_order.status_code == status, new_order.text


@when(
    parsers.parse("the captain tries to transfer the order to table {table_number:d}"),
    target_fixture="transfer",
)
def transfer_order(captain, order, table_number):
    return captain.patch(f"/orders/{order['id']}/table", json={"table_number": table_number})


@then(parsers.parse("the transfer returns {status:d}"))
def verify_transfer(transfer, status):
    assert transfer.status_code == status, transfer.text


@then("the same order is now at table 2")
def verify_moved_order(captain, restaurant_id, order):
    old_table = current_order(captain, restaurant_id)
    assert old_table.status_code == 404, old_table.text
    new_table = current_order(captain, restaurant_id, table_number=2)
    assert new_table.status_code == 200, new_table.text
    assert new_table.json() == get_order(captain, order["id"]) == {**order, "table_number": 2}


@then("table 2 still shows its original order")
def verify_destination_order(captain, restaurant_id, new_order):
    response = current_order(captain, restaurant_id, table_number=2)
    assert response.status_code == 200, response.text
    assert response.json() == new_order.json()


@when("the captain checks out the table order with a balance due")
def finalize_bill(captain, order):
    response = check_out(captain, order, "199.00")
    assert response.status_code == 200, response.text
    assert response.json()["amount_due"] == "199.00"
    assert response.json()["settled"] is False


@then("table 1 still shows the checked-out order")
def verify_unpaid_table(captain, restaurant_id, order):
    response = current_order(captain, restaurant_id)
    assert response.status_code == 200, response.text
    assert response.json()["id"] == order["id"]
    assert response.json()["status"] == "checked_out"


@when("the captain records full payment for the table order")
def pay_bill(captain, order):
    response = captain.post(f"/orders/{order['id']}/payment", json={"method": "cash", "amount": "199.00"})
    assert response.status_code == 200, response.text


@when("the captain applies a full discount and checks out the table order")
def finalize_zero_balance_bill(client, captain, order):
    register_promo_code(client, "FULLDISCOUNT", "199.00")
    response = captain.put(f"/orders/{order['id']}/promo-code", json={"code": "FULLDISCOUNT"})
    assert response.status_code == 200, response.text
    response = check_out(captain, order, "199.00", "0.00")
    assert response.status_code == 200, response.text
    assert response.json()["settled"] is True


@when("the captain abandons the table order")
def abandon_order(captain, order):
    response = captain.post(f"/orders/{order['id']}/abandon", json={"reason": "Customer left"})
    assert response.status_code == 204, response.text


@then("table 1 has no current order")
def verify_released_table(captain, restaurant_id, order):
    response = current_order(captain, restaurant_id)
    assert response.status_code == 404, response.text
    assert get_order(captain, order["id"])["status"] in {"abandoned", "checked_out"}


@then("the captain can open a new order at table 1")
def verify_table_can_reopen(captain, restaurant_id, sandwich, order):
    response = open_order(captain, restaurant_id, sandwich, table_number=1)
    assert response.status_code == 201, response.text
    assert response.json()["id"] != order["id"]
