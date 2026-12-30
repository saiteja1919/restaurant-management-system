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
    lookup_invoice,
    order_line,
    place_half_sandwich_order,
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


@then("the order is in progress with table number 1, an invoice number, and no customer details")
def verify_dine_in_order(order, restaurant_id):
    assert order["restaurant_id"] == restaurant_id
    assert order["type"] == "dine_in"
    assert order["status"] == "in_progress"
    assert order["table_number"] == 1
    assert isinstance(order["invoice_number"], int) and order["invoice_number"] > 0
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


def test_batch_additions_keep_separate_line_ids(client, dining_menu_id, sandwich):
    restaurant_id = assign_lunch_at_location(client, "Central", dining_menu_id, table_count=2)
    order = open_first_order(client, restaurant_id, sandwich)
    items = [order_line(sandwich["id"], portion, 1) for portion in ("Half", "Full")]

    response = client.post(f"/orders/{order['id']}/items/batch", json={"items": items})

    assert response.status_code == 201, response.text
    added = response.json()
    assert [(line["portion"], line["quantity"], line["unit_price"]) for line in added] == [
        ("Half", 1, "99.50"),
        ("Full", 1, "175.00"),
    ]
    assert len({line["id"] for line in order["items"] + added}) == 3
    assert get_order(client, order["id"])["items"] == order["items"] + added


def test_invalid_batch_does_not_add_any_lines(client, dining_menu_id, sandwich):
    restaurant_id = assign_lunch_at_location(client, "Central", dining_menu_id, table_count=2)
    order = open_first_order(client, restaurant_id, sandwich)
    items = [order_line(sandwich["id"], portion, 1) for portion in ("Half", "Unavailable")]

    response = client.post(f"/orders/{order['id']}/items/batch", json={"items": items})

    assert response.status_code == 422, response.text
    assert get_order(client, order["id"])["items"] == order["items"]


@given("the captain has placed a takeaway order at this location", target_fixture="takeaway_order")
def place_takeaway_first(captain, restaurant_id, sandwich):
    return place_half_sandwich_order(captain, restaurant_id, sandwich, "Anjali Rao")


@when("the captain opens an order at table 1", target_fixture="order")
def open_dine_in_after_takeaway(captain, restaurant_id, sandwich):
    return open_first_order(captain, restaurant_id, sandwich)


@then("both orders have consecutive invoice numbers")
def verify_shared_invoice_sequence(takeaway_order, order):
    assert order["invoice_number"] == takeaway_order["invoice_number"] + 1


@then("the dine-in order keeps table number 1")
def verify_dine_in_table_number(order):
    assert order["type"] == "dine_in"
    assert order["table_number"] == 1


@then("the invoice number lookup shows the dine-in order")
def verify_dine_in_invoice_lookup(captain, restaurant_id, order):
    response = lookup_invoice(captain, restaurant_id, order["invoice_number"])
    assert response.status_code == 200, response.text
    assert response.json() == order


@when("the captain places another takeaway order at this location", target_fixture="next_takeaway_order")
def place_takeaway_after_dine_in(captain, restaurant_id, sandwich):
    return place_half_sandwich_order(captain, restaurant_id, sandwich, "Ravi Shah")


@then("its invoice number immediately follows the dine-in invoice number")
def verify_next_takeaway_invoice(order, next_takeaway_order):
    assert next_takeaway_order["invoice_number"] == order["invoice_number"] + 1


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


@given("another restaurant has an occupied table", target_fixture="other_restaurant_id")
def open_order_at_another_restaurant(client, dining_menu_id, sandwich):
    restaurant_id = assign_lunch_at_location(client, "Riverside", dining_menu_id, table_count=1)
    response = open_order(client, restaurant_id, sandwich, table_number=1)
    assert response.status_code == 201, response.text
    return restaurant_id


def table_grid(captain, restaurant_id):
    response = captain.get(f"/restaurants/{restaurant_id}/tables/orders/current")
    assert response.status_code == 200, response.text
    return response.json()


@then("the captain cannot list the other restaurant's occupied tables")
def verify_table_grid_access(captain, other_restaurant_id):
    response = captain.get(f"/restaurants/{other_restaurant_id}/tables/orders/current")
    assert response.status_code == 404, response.text


@when("an admin is blocked from reducing the restaurant table count to zero")
def reduce_table_count(client, restaurant_id):
    response = client.put(
        f"/restaurants/{restaurant_id}",
        json={"name": "Paneer House", "location": "Central", "table_count": 0},
    )
    assert response.status_code == 409, response.text


@when(parsers.parse('an admin renames table {number:d} to "{name}"'))
def rename_table(client, restaurant_id, number, name):
    response = client.patch(f"/restaurants/{restaurant_id}/tables/{number}", json={"name": name})
    assert response.status_code == 204, response.text


@then(parsers.parse('the captain sees "{name}" for table {number:d} and its order'))
def verify_table_name(captain, restaurant_id, order, name, number):
    url = f"/restaurants/{restaurant_id}"
    assert captain.get(f"{url}/tables").json()["names"][str(number)] == name
    response = captain.get(f"{url}/orders")
    (entry,) = response.json()["orders"]
    assert (entry["id"], entry["table_name"]) == (order["id"], name)
    assert captain.patch(f"{url}/tables/{number}", json={"name": "New name"}).status_code == 403
    assert captain.delete(f"{url}/tables/{number}").status_code == 403


@when(parsers.parse("an admin tries to delete table {number:d}"), target_fixture="table_deletion")
def delete_table(client, restaurant_id, number):
    return client.delete(f"/restaurants/{restaurant_id}/tables/{number}")


@then(parsers.parse("the table deletion returns {code:d}"))
def verify_table_deletion(table_deletion, code):
    assert table_deletion.status_code == code, table_deletion.text


def update_table_count(client, restaurant_id, count, **changes):
    response = client.put(
        f"/restaurants/{restaurant_id}",
        json={"name": "Paneer House", "location": "Central", "table_count": count, **changes},
    )
    assert response.status_code == 200, response.text
    assert response.json()["table_count"] == count


@when("an admin reduces the count to one by removing table 1")
def choose_table_removal(client, restaurant_id):
    update_table_count(client, restaurant_id, 1, remove_tables=[1])


@when("an admin increases the count to two")
@when("an admin reduces the count to two without choosing tables")
def resize_to_two(client, restaurant_id):
    update_table_count(client, restaurant_id, 2)


@when("an admin increases the count to four")
def resize_to_four(client, restaurant_id):
    update_table_count(client, restaurant_id, 4)


@then(parsers.parse("the configured table numbers are {numbers}"))
def verify_configured_tables(client, restaurant_id, numbers):
    url = f"/restaurants/{restaurant_id}"
    response = client.get(f"{url}/tables")
    assert response.status_code == 200, response.text
    actual = [number for first, last in response.json()["ranges"] for number in range(first, last + 1)]
    assert actual == [int(number) for number in numbers.split(",")]
    assert client.get(url).json()["table_count"] == len(actual)


@then(parsers.parse("the table grid lists the {status} order at table 1"))
def verify_occupied_table_summary(captain, restaurant_id, order, status):
    assert table_grid(captain, restaurant_id) == [
        {
            "order_id": order["id"],
            "table_number": 1,
            "status": status.replace("-", "_"),
            "item_count": 2,
            "total": "199.00",
        }
    ]


@then("the table grid is empty")
def verify_empty_table_grid(captain, restaurant_id):
    assert table_grid(captain, restaurant_id) == []


def billing_details(captain, order):
    response = captain.get(f"/orders/{order['id']}/billing")
    assert response.status_code == 200, response.text
    return response.json()


@when("the captain applies a discount of 50.00")
def apply_discount(client, captain, order):
    register_promo_code(client, "LUNCH50", "50.00")
    response = captain.put(f"/orders/{order['id']}/promo-code", json={"code": "LUNCH50"})
    assert response.status_code == 200, response.text


@when("the captain checks out the discounted order")
def finalize_discounted_order(captain, order):
    response = check_out(captain, order, "199.00", "149.00")
    assert response.status_code == 200, response.text


@when("the captain records a card payment of 149.00")
def record_discounted_payment(captain, order):
    response = captain.post(f"/orders/{order['id']}/payment", json={"method": "card", "amount": "149.00"})
    assert response.status_code == 200, response.text


@then(parsers.parse("billing details show the {status} order with 149.00 due"))
def verify_unsettled_billing(captain, order, status):
    status = status.replace("-", "_")
    details = billing_details(captain, order)
    assert (details.pop("checked_out_at") is not None) == (status == "checked_out")
    assert details == {
        "order_id": order["id"],
        "status": status,
        "total": "199.00",
        "promo_code": "LUNCH50",
        "discount": "50.00",
        "packaging_charge": "0.00",
        "delivery_charge": "0.00",
        "amount_due": "149.00",
        "settled": False,
        "payment": None,
        "payments": [],
        "abandoned_at": None,
    }
    assert get_order(captain, order["id"])["status"] == status


@then("billing details show the paid order and its payment")
def verify_paid_billing(captain, order, sandwich):
    details = billing_details(captain, order)
    assert details["status"] == "checked_out"
    assert details["amount_due"] == "149.00"
    assert details["settled"] is True
    assert details["payment"] == {"order_id": order["id"], "method": "card", "amount": "149.00"}
    assert details["payments"] == [{"method": "card", "amount": "149.00"}]
    names = captain.get(f"/orders/{order['id']}/menu-item-names")
    assert names.status_code == 200, names.text
    assert names.json() == {str(sandwich["id"]): sandwich["name"]}


@then("the captain still cannot edit the checked-out order")
def verify_locked_order(captain, order):
    response = captain.patch(f"/orders/{order['id']}", json={"customer_name": "Edited after checkout"})
    assert response.status_code == 409, response.text


@then("billing details show a settled zero balance without a payment")
def verify_zero_balance_billing(captain, order):
    details = billing_details(captain, order)
    assert details["status"] == "checked_out"
    assert details["amount_due"] == "0.00"
    assert details["settled"] is True
    assert details["payment"] is None
