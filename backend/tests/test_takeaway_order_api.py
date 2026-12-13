import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from sqlite3 import IntegrityError, connect
from threading import Barrier

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from orders import OrderCheckoutInput


scenarios("takeaway_orders.feature", "promo_codes.feature")


def create_menu(client, name):
    response = client.post("/menus", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def create_sandwich(client, menu_id, half, full):
    response = client.post(
        f"/menus/{menu_id}/items",
        json={
            "name": "Paneer sandwich",
            "category": "Sandwiches",
            "prices": {"Half": half, "Full": full},
        },
    )
    assert response.status_code == 201
    return response.json()


def assign_lunch_at_location(client, location, menu_id, table_count=0):
    restaurant = client.post(
        "/restaurants", json={"name": "Paneer House", "location": location, "table_count": table_count}
    )
    assert restaurant.status_code == 201
    restaurant_id = restaurant.json()["id"]
    assert client.post(f"/restaurants/{restaurant_id}/menus/{menu_id}").status_code == 204
    return restaurant_id


@given("the Central location of Paneer House uses the Lunch menu", target_fixture="restaurant_menu")
def assign_lunch(client):
    menu_id = create_menu(client, "Lunch")
    return assign_lunch_at_location(client, "Central", menu_id), menu_id


@given("the Riverside location of Paneer House also uses the Lunch menu", target_fixture="riverside_id")
def assign_lunch_to_riverside(client, restaurant_menu):
    return assign_lunch_at_location(client, "Riverside", restaurant_menu[1])


@given(
    parsers.parse("Lunch offers a Paneer sandwich at ₹{half} for Half and ₹{full} for Full"),
    target_fixture="sandwich",
)
def add_sandwich(client, restaurant_menu, half, full):
    _, menu_id = restaurant_menu
    return create_sandwich(client, menu_id, half, full)


def order_line(item_id, portion="Half", quantity=2):
    return {"menu_item_id": item_id, "portion": portion, "quantity": quantity}


def place_order(client, restaurant_id, payload):
    return client.post(f"/restaurants/{restaurant_id}/orders", json=payload)


def place_half_sandwich_order(client, restaurant_id, sandwich, customer_name, **contact_details):
    payload = {
        "items": [order_line(sandwich["id"])],
        "customer_name": customer_name,
        **contact_details,
    }
    response = place_order(client, restaurant_id, payload)
    assert response.status_code == 201, response.text
    return response.json()


@given("Central has an in-progress takeaway order for two Half paneer sandwiches", target_fixture="order")
def place_in_progress_order(client, restaurant_menu, sandwich):
    return place_half_sandwich_order(client, restaurant_menu[0], sandwich, "Anjali Rao")


@given("Riverside has an in-progress takeaway order for two Half paneer sandwiches", target_fixture="order")
def place_in_progress_riverside_order(client, riverside_id, sandwich):
    return place_half_sandwich_order(client, riverside_id, sandwich, "Anjali Rao")


@given(parsers.parse("Central has an in-progress takeaway order with a ₹{subtotal} subtotal"), target_fixture="order")
def place_order_with_subtotal(client, restaurant_menu, subtotal):
    restaurant_id, menu_id = restaurant_menu
    item = client.post(f"/menus/{menu_id}/items", json={
        "name": "Soup", "category": "Starters", "prices": {"standard": subtotal},
    })
    assert item.status_code == 201, item.text
    response = place_order(client, restaurant_id, {"items": [order_line(item.json()["id"], "standard", 1)]})
    assert response.status_code == 201, response.text
    return response.json()


@when(
    parsers.parse('captains place a takeaway order at Central for two Half paneer sandwiches for customer "{name}"'),
    target_fixture="order",
)
def place_takeaway_order(client, restaurant_menu, sandwich, name):
    return place_half_sandwich_order(client, restaurant_menu[0], sandwich, name)


@when("captains place a takeaway order with these customer fields", target_fixture="order")
def place_order_with_customer_fields(client, restaurant_menu, sandwich, docstring):
    payload = {"items": [order_line(sandwich["id"])], **json.loads(docstring)}
    response = place_order(client, restaurant_menu[0], payload)
    assert response.status_code == 201, response.text
    return response.json()


@when(
    parsers.parse('captains place a takeaway order for "{name}" with customer {detail} "{value}"'),
    target_fixture="order",
)
def place_with_contact_detail(client, restaurant_menu, sandwich, name, detail, value):
    return place_half_sandwich_order(
        client, restaurant_menu[0], sandwich, name, **{f"customer_{detail}": value}
    )


@when(
    parsers.parse('captains place the first takeaway order at Riverside for customer "{name}"'),
    target_fixture="riverside_order",
)
def place_riverside_order(client, riverside_id, sandwich, name):
    return place_half_sandwich_order(client, riverside_id, sandwich, name)


@when(
    parsers.parse('captains place another takeaway order at Central for customer "{name}"'),
    target_fixture="second_central_order",
)
def place_another_central_order(client, restaurant_menu, sandwich, name):
    return place_half_sandwich_order(client, restaurant_menu[0], sandwich, name)


@then("the first order at each location has invoice number 1 and a distinct order ID")
def verify_location_scoped_invoice_sequences(order, riverside_order):
    assert order["invoice_number"] == riverside_order["invoice_number"] == 1
    assert order["id"] != riverside_order["id"]


@then("the second Central order has a higher invoice number than the first")
def verify_higher_invoice_number(order, second_central_order):
    assert second_central_order["invoice_number"] > order["invoice_number"]


def lookup_invoice(client, restaurant_id, invoice_number):
    return client.get(f"/restaurants/{restaurant_id}/orders/{invoice_number}")


@then("viewing invoice number 1 at each location shows that location's order")
def verify_invoice_lookup_per_location(client, restaurant_menu, riverside_id, order, riverside_order):
    central = lookup_invoice(client, restaurant_menu[0], 1)
    riverside = lookup_invoice(client, riverside_id, 1)
    assert central.status_code == 200, central.text
    assert riverside.status_code == 200, riverside.text
    assert central.json()["id"] == order["id"]
    assert riverside.json()["id"] == riverside_order["id"]


@then("the second Central invoice number cannot be found at Riverside")
def verify_unknown_invoice_at_location(client, riverside_id, second_central_order):
    response = lookup_invoice(client, riverside_id, second_central_order["invoice_number"])
    assert response.status_code == 404, response.text


def get_order(client, order_id):
    response = client.get(f"/orders/{order_id}")
    assert response.status_code == 200, response.text
    return response.json()


@when("captains view the saved order at Central by its invoice number", target_fixture="viewed_order")
def view_order(client, restaurant_menu, order):
    response = lookup_invoice(client, restaurant_menu[0], order["invoice_number"])
    assert response.status_code == 200, response.text
    return response.json()


@then("the viewed order belongs to Central and is an in-progress takeaway order")
def verify_takeaway(restaurant_menu, viewed_order):
    assert viewed_order["restaurant_id"] == restaurant_menu[0]
    assert viewed_order["type"] == "takeaway"
    assert viewed_order["status"] == "in_progress"
    assert viewed_order.get("table_number") is None


@then(parsers.parse("the order contains two Half paneer sandwiches at ₹{price} each"))
def verify_half_sandwiches(client, order, sandwich, price):
    (line,) = get_order(client, order["id"])["items"]
    assert (line["menu_item_id"], line["portion"], line["quantity"], line["unit_price"]) == (
        sandwich["id"], "Half", 2, price
    )


def customer_details(order):
    return {key: order.get(f"customer_{key}") for key in ("name", "phone", "email")}


@then(parsers.parse('the order has customer name "{name}" and no phone number or email'))
def verify_name_only(viewed_order, name):
    assert customer_details(viewed_order) == {
        "name": name, "phone": None, "email": None
    }


@then("the order has no customer details")
def verify_no_customer_details(order, viewed_order):
    for saved in (order, viewed_order):
        assert all(saved[f"customer_{field}"] is None for field in ("name", "phone", "email"))


@then("the stored customer name is null")
def verify_stored_customer_name(saved_database, order):
    name = saved_database.execute("SELECT customer_name FROM orders WHERE id = ?", (order["id"],)).fetchone()
    assert name == (None,)


@then("looking up the order by its order ID returns the same order")
def verify_lookup_by_order_id(client, order, viewed_order):
    assert get_order(client, order["id"]) == viewed_order


@then("the saved name is empty and the order keeps its phone number and email")
def verify_name_cleared(client, order):
    saved = get_order(client, order["id"])
    assert saved["customer_name"] is None
    assert saved["customer_phone"] == order["customer_phone"]
    assert saved["customer_email"] == order["customer_email"]


@then(
    parsers.parse('the saved order has name "{name}" and customer {detail} "{value}" with the other contact detail empty')
)
def verify_contact_detail(client, order, name, detail, value):
    expected = {"name": name, "phone": None, "email": None}
    expected[detail] = value
    assert customer_details(get_order(client, order["id"])) == expected


@given("Central has an in-progress takeaway order for a customer with a phone and email", target_fixture="order")
def place_order_with_contacts(client, restaurant_menu, sandwich):
    return place_half_sandwich_order(
        client,
        restaurant_menu[0],
        sandwich,
        "Anjali Rao",
        customer_phone="+919876543210",
        customer_email="anjali@example.com",
    )


@when("captains submit this customer update", target_fixture="customer_update")
def update_customer_details(client, order, docstring):
    return client.patch(f"/orders/{order['id']}", json=json.loads(docstring))


@then("the customer update succeeds with no response body")
def verify_customer_update(customer_update):
    assert customer_update.status_code == 204, customer_update.text
    assert customer_update.content == b""


@then("the saved order keeps its original invoice number and items")
def verify_order_after_customer_update(client, order):
    saved = get_order(client, order["id"])
    assert saved["id"] == order["id"]
    assert saved["invoice_number"] == order["invoice_number"]
    assert saved["items"] == order["items"]


@then(parsers.parse('the saved customer is "{name}" with phone "{phone}" and email "{email}"'))
def verify_saved_customer(client, order, name, phone, email):
    assert customer_details(get_order(client, order["id"])) == {"name": name, "phone": phone, "email": email}


@then(parsers.parse("the customer update is rejected with status {status_code:d}"))
def verify_customer_update_rejected(customer_update, status_code):
    assert customer_update.status_code == status_code, customer_update.text


@when(
    parsers.parse("captains try to place a takeaway order at Central with {invalid_input}"),
    target_fixture="rejected_order",
)
def submit_invalid_order(client, restaurant_menu, sandwich, invalid_input):
    line = order_line(sandwich["id"])
    payload = {"items": [line], "customer_name": "Anjali Rao"}
    if invalid_input == "an item from a menu Central does not use":
        other = create_sandwich(client, create_menu(client, "Dinner"), "99.50", "175.00")
        payload["items"].append(order_line(other["id"]))
    elif invalid_input == "a Large portion of the Paneer sandwich":
        line["portion"] = "Large"
    elif invalid_input == "a quantity of zero":
        line["quantity"] = 0
    elif invalid_input == "no items":
        payload["items"] = []
    elif invalid_input == "table number 1":
        payload["table_number"] = 1
    elif invalid_input == "order type dine-in":
        payload["type"] = "dine_in"
    elif invalid_input == "a numeric customer name":
        payload["customer_name"] = 123
    else:
        raise AssertionError(f"Unknown test case: {invalid_input}")
    return place_order(client, restaurant_menu[0], payload)


@then("the order request is rejected as invalid")
def verify_rejected_order(rejected_order):
    assert rejected_order.status_code == 422, rejected_order.text


@when("captains add one Full paneer sandwich without a comment")
@when("captains add a Full paneer sandwich with quantity 1")
def add_line(client, order, sandwich):
    response = client.post(f"/orders/{order['id']}/items", json=order_line(sandwich["id"], "Full", 1))
    assert response.status_code == 201, response.text


@when("captains remove the Half paneer sandwich line without a comment")
@when("captains remove the entire Half paneer sandwich entry")
def remove_line(client, order):
    line_id = order["items"][0]["id"]
    response = client.post(f"/orders/{order['id']}/items/{line_id}/remove")
    assert response.status_code == 204, response.text


@then(parsers.parse("the order contains only one Full paneer sandwich at ₹{price}"))
def verify_full_sandwich(client, order, sandwich, price):
    (line,) = get_order(client, order["id"])["items"]
    assert (line["menu_item_id"], line["portion"], line["quantity"], line["unit_price"]) == (
        sandwich["id"], "Full", 1, price
    )


def update_half_price(client, sandwich, price, method):
    prices = {**sandwich["prices"], "Half": price}
    if method == "a batch update":
        item = {key: sandwich[key] for key in ("id", "name", "category")}
        return client.post(
            f"/menus/{sandwich['menu_id']}/items/batch", json={"items": [{**item, "prices": prices}]}
        )
    assert method == "an individual update"
    return client.patch(f"/menu-items/{sandwich['id']}", json={"prices": prices})


@when(
    parsers.parse("captains try to change the Lunch price of a Half paneer sandwich to ₹{price} through {method}"),
    target_fixture="price_update",
)
def attempt_price_update(client, sandwich, price, method):
    return update_half_price(client, sandwich, price, method)


@then("the menu price update is rejected because the portion is in use")
def verify_price_conflict(price_update):
    assert price_update.status_code == 409, price_update.text


@when(parsers.parse("captains change the Lunch price of a Half paneer sandwich to ₹{price}"))
def change_half_price(client, sandwich, price):
    response = update_half_price(client, sandwich, price, "an individual update")
    assert response.status_code == 200, response.text


@then(parsers.parse("Lunch still lists the Half paneer sandwich at ₹{price}"))
@then(parsers.parse("Lunch immediately lists the Half paneer sandwich at ₹{price}"))
def verify_catalog_price(client, sandwich, price):
    response = client.get(f"/menus/{sandwich['menu_id']}")
    assert response.status_code == 200
    (item,) = response.json()["items"]
    assert item["prices"] == {**sandwich["prices"], "Half": price}


@when(parsers.parse('captains mark that order as abandoned with reason "{reason}"'))
def abandon_order(client, order, reason):
    response = client.post(f"/orders/{order['id']}/abandon", json={"reason": reason})
    assert response.status_code == 204, response.text


@when(parsers.parse('captains try to change the abandonment reason to "{reason}"'), target_fixture="repeat_abandonment")
def repeat_abandon_order(client, order, reason):
    return client.post(f"/orders/{order['id']}/abandon", json={"reason": reason})


@then("the repeated abandonment is rejected")
def verify_repeat_abandonment(repeat_abandonment):
    assert repeat_abandonment.status_code == 409


@then("the saved order is abandoned and keeps its original invoice number")
def verify_abandoned_order(client, order):
    saved = get_order(client, order["id"])
    assert saved["status"] == "abandoned"
    assert saved["invoice_number"] == order["invoice_number"]


@then(parsers.parse('the viewed order is abandoned and shows the reason "{reason}"'))
def verify_abandonment_reason(viewed_order, reason):
    assert viewed_order["status"] == "abandoned"
    assert viewed_order.get("abandonment_reason") == reason


@when(parsers.parse("captains try to abandon the order with {reason_input}"), target_fixture="abandonment")
def attempt_abandonment(client, order, reason_input):
    payloads = {
        "no request body": None,
        "a missing reason": {},
        "a reason of only spaces": {"reason": "   "},
    }
    return client.post(f"/orders/{order['id']}/abandon", json=payloads[reason_input])


@then("the abandonment request is rejected as invalid")
def verify_abandonment_rejected(abandonment):
    assert abandonment.status_code == 422, abandonment.text


@when(parsers.parse("captains change the Half paneer sandwich quantity to {quantity:d}"))
def change_half_quantity(client, order, quantity):
    response = client.patch(
        f"/orders/{order['id']}/items/{order['items'][0]['id']}", json={"quantity": quantity}
    )
    assert response.status_code == 200, response.text


@then(parsers.parse("the saved Half paneer sandwich has quantity {quantity:d} and keeps its original item ID and price"))
def verify_half_quantity(client, order, quantity):
    original_item = order["items"][0]
    saved = get_order(client, order["id"])
    assert saved["invoice_number"] == order["invoice_number"]
    assert saved["items"] == [{**original_item, "quantity": quantity}]


@when(
    "captains try to change the first order using an item from the second order",
    target_fixture="item_update",
)
def try_update_item_from_another_order(client, order, second_central_order):
    line_id = second_central_order["items"][0]["id"]
    return client.patch(f"/orders/{order['id']}/items/{line_id}", json={"quantity": 1})


@then("the item update is rejected and both orders keep their original items")
def verify_item_update_stayed_with_its_order(client, order, second_central_order, item_update):
    assert item_update.status_code == 404, item_update.text
    for saved_order in (order, second_central_order):
        assert get_order(client, saved_order["id"])["items"] == saved_order["items"]


@when(parsers.parse('captains check out the order with total "{total}"'), target_fixture="checkout")
@when(
    parsers.parse('captains check out the order with subtotal "{total}" and amount due "{amount_due}"'),
    target_fixture="checkout",
)
def check_out(client, order, total, amount_due=None):
    amounts = {"order_total": total}
    if amount_due is not None:
        amounts["amount_due"] = amount_due
    return client.post(f"/orders/{order['id']}/checkout", json=amounts)


@when("captains check out without an order total", target_fixture="checkout")
def check_out_without_total(client, order):
    return client.post(f"/orders/{order['id']}/checkout")


@when(
    parsers.parse('two checkout requests submit total "{total}" for the same order together'),
    target_fixture="concurrent_checkouts",
)
def check_out_concurrently(client, order, total):
    start = Barrier(2, timeout=10)

    def submit_checkout():
        start.wait()
        return check_out(client, order, total)

    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(submit_checkout)
        second = workers.submit(submit_checkout)
        return first.result(), second.result()


@then(parsers.parse("the bill totals ₹{total}"))
def verify_bill_total(checkout, order, total):
    assert checkout.status_code == 200, checkout.text
    bill = checkout.json()
    assert bill["order_id"] == order["id"]
    assert bill["total"] == total


@then(parsers.parse("both requests return the same saved bill for ₹{total}"))
def verify_concurrent_checkout_bill(order, concurrent_checkouts, saved_database, total):
    first, second = concurrent_checkouts
    for checkout in (first, second):
        verify_bill_total(checkout, order, total)
    assert first.json() == second.json()
    bills = saved_database.execute("SELECT total FROM order_bills WHERE order_id = ?", (order["id"],))
    assert bills.fetchall() == [(total,)]


@then(parsers.parse("the bill contains only one Full paneer sandwich and totals ₹{total}"))
def verify_bill_lines(checkout, order, sandwich, total):
    verify_bill_total(checkout, order, total)
    (line,) = checkout.json()["items"]
    assert (line["menu_item_id"], line["portion"], line["quantity"], line["unit_price"]) == (
        sandwich["id"], "Full", 1, "175.00"
    )
    assert line["id"] != order["items"][0]["id"]


@then("the saved order is checked out and keeps its original invoice number")
def verify_checked_out_order(client, order):
    response = lookup_invoice(client, order["restaurant_id"], order["invoice_number"])
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["id"] == order["id"]
    assert saved["status"] == "checked_out"
    assert saved["invoice_number"] == order["invoice_number"]


@then("the order's stored status is checked out")
def verify_stored_checkout_status(saved_database, order):
    status = saved_database.execute("SELECT status FROM orders WHERE id = ?", (order["id"],)).fetchone()
    assert status == ("checked_out",)


@then("captains cannot change or abandon the checked-out order")
def verify_checked_out_order_is_closed(client, order, sandwich, checkout):
    path = f"/orders/{order['id']}"
    line_id = checkout.json()["items"][0]["id"]
    customer = client.patch(path, json={"customer_name": "Ravi Shah"})
    add = client.post(f"{path}/items", json=order_line(sandwich["id"]))
    change = client.patch(f"{path}/items/{line_id}", json={"quantity": 2})
    remove = client.post(f"{path}/items/{line_id}/remove")
    abandon = client.post(f"{path}/abandon", json={"reason": "Customer left"})
    for response in (customer, add, change, remove, abandon):
        assert response.status_code == 409, response.text


@then(parsers.parse('retrying checkout with total "{total}" returns the original bill'))
@then(parsers.parse('retrying checkout with subtotal "{total}" and amount due "{amount_due}" returns the original bill'))
def verify_checkout_retry(client, order, checkout, total, amount_due=None):
    retry = check_out(client, order, total, amount_due)
    assert retry.status_code == 200, retry.text
    assert retry.json() == checkout.json()


@then("checkout is rejected")
def verify_checkout_conflict(checkout):
    assert checkout.status_code == 409, checkout.text


@then("the checkout request is rejected as invalid")
def verify_invalid_checkout(checkout):
    assert checkout.status_code == 422, checkout.text


@given(parsers.parse("Central has a finalized takeaway bill for ₹{total}"), target_fixture="order")
def place_finalized_order(client, restaurant_menu, sandwich, total):
    order = place_in_progress_order(client, restaurant_menu, sandwich)
    verify_bill_total(check_out(client, order, total), order, total)
    return order


@when(
    parsers.parse('an admin tries to register promo code "{code}" for a ₹{discount} discount'),
    target_fixture="promo_registration",
)
def submit_promo_registration(client, code, discount):
    return client.post("/promo-codes", json={"code": code, "discount": discount})


@given(parsers.parse('an admin registered promo code "{code}" for a ₹{discount} discount'))
def register_promo_code(client, code, discount):
    response = submit_promo_registration(client, code, discount)
    assert response.status_code == 201, response.text


@when("an admin submits this promo registration", target_fixture="promo_registration")
def submit_promo_registration_body(client, docstring):
    return client.post("/promo-codes", json=json.loads(docstring))


@when("an admin submits this promo registration for Central", target_fixture="promo_registration")
def submit_promo_registration_for_central(client, restaurant_menu, docstring):
    return client.post("/promo-codes", json={**json.loads(docstring), "restaurant_id": restaurant_menu[0]})


@then("the promo registration returns Central as its restaurant")
def verify_central_promo_registration(promo_registration, restaurant_menu):
    assert promo_registration.status_code == 201, promo_registration.text
    assert promo_registration.json()["restaurant_id"] == restaurant_menu[0]


@then("the promo registration returns these details")
def verify_promo_registration_body(promo_registration, docstring):
    assert promo_registration.status_code == 201, promo_registration.text
    assert promo_registration.json() == json.loads(docstring)


@given("these promo codes are registered for suggestions")
def register_promo_suggestions(client, restaurant_menu, riverside_id, datatable):
    restaurant_ids = {"Central": restaurant_menu[0], "Riverside": riverside_id}
    for scope, promo in datatable[1:]:
        payload = json.loads(promo)
        if scope in restaurant_ids:
            payload["restaurant_id"] = restaurant_ids[scope]
        response = client.post("/promo-codes", json=payload)
        assert response.status_code == 201, response.text


@when("captains open the promo suggestions", target_fixture="promo_suggestions")
def get_promo_suggestions(client, order):
    return client.get(f"/orders/{order['id']}/promo-codes")


@then("the suggestions show these codes and conditions")
def verify_promo_suggestions(promo_suggestions, docstring):
    assert promo_suggestions.status_code == 200, promo_suggestions.text
    expected = {row["code"]: row for row in json.loads(docstring)}
    actual = {row["code"]: row for row in promo_suggestions.json()}
    assert actual.keys() == expected.keys()
    for code, values in expected.items():
        assert {key: actual[code][key] for key in values} == values


@when(
    parsers.parse(
        'an admin tries to register percentage promo code "{code}" for {percentage}% off '
        'with a ₹{minimum} minimum bill and a ₹{maximum} maximum discount'
    ),
    target_fixture="promo_registration",
)
def submit_percentage_promo_registration(client, code, percentage, minimum, maximum):
    return client.post("/promo-codes", json={
        "code": code,
        "type": "percentage",
        "percentage": percentage,
        "minimum_bill": minimum,
        "maximum_discount": maximum,
    })


@given(parsers.parse(
    'an admin registered percentage promo code "{code}" for {percentage}% off '
    'with a ₹{minimum} minimum bill and a ₹{maximum} maximum discount'
))
def register_percentage_promo_code(client, code, percentage, minimum, maximum):
    response = submit_percentage_promo_registration(client, code, percentage, minimum, maximum)
    assert response.status_code == 201, response.text


@then(parsers.parse(
    'the registration returns percentage promo code "{code}" for {percentage}% off '
    'with a ₹{minimum} minimum bill and a ₹{maximum} maximum discount'
))
def verify_percentage_promo_registration(promo_registration, code, percentage, minimum, maximum):
    assert promo_registration.status_code == 201, promo_registration.text
    promo = promo_registration.json()
    assert (promo["code"], promo["type"], promo["percentage"], promo["minimum_bill"], promo["maximum_discount"]) == (
        code, "percentage", percentage, minimum, maximum,
    )


@then(parsers.parse("the promo registration is rejected with status {status:d}"))
def verify_promo_registration_rejected(promo_registration, status):
    assert promo_registration.status_code == status, promo_registration.text


@then(parsers.parse('the promo registration flags the invalid field "{field}"'))
def verify_invalid_promo_field(promo_registration, field):
    errors = promo_registration.json()["detail"]
    assert any(error["loc"][-1] == field and error["type"] not in {"extra_forbidden", "missing"} for error in errors), errors


@when(parsers.parse("captains set the promo code to {code}"), target_fixture="promo_update")
def set_promo_code(client, order, code):
    return client.put(f"/orders/{order['id']}/promo-code", json={"code": json.loads(code)})


@given(parsers.parse("captains have applied the promo code {code}"))
def apply_existing_promo_code(client, order, code):
    response = set_promo_code(client, order, code)
    assert response.status_code == 200, response.text


@when("captains view the current bill", target_fixture="promo_update")
def get_current_bill(client, order):
    return client.get(f"/orders/{order['id']}/billing")


@then(parsers.parse("the order subtotal is ₹{total} with ₹{discount} off and ₹{due} due"))
def verify_promo_preview(promo_update, total, discount, due):
    assert promo_update.status_code == 200, promo_update.text
    preview = promo_update.json()
    assert (preview["total"], preview["discount"], preview["amount_due"]) == (total, discount, due)


@then(parsers.parse('the selected promo "{code}" is inactive with a minimum bill of ₹{minimum}'))
def verify_inactive_selected_promo(promo_update, code, minimum):
    bill = promo_update.json()
    assert bill["promo_code"] == code
    assert f"₹{minimum}" in (bill.get("promo_ineligibility_reason") or ""), bill


@then(parsers.parse('the selected promo "{code}" is active'))
def verify_active_selected_promo(promo_update, code):
    bill = promo_update.json()
    assert bill["promo_code"] == code
    assert not bill.get("promo_ineligibility_reason")


@then(parsers.parse("the finalized bill shows promo {code} with ₹{discount} off and ₹{due} due"))
def verify_finalized_discount(checkout, code, discount, due):
    assert checkout.status_code == 200, checkout.text
    bill = checkout.json()
    assert (bill["promo_code"], bill["discount"], bill["amount_due"]) == (json.loads(code), discount, due)


@then("the bill is settled without a payment record")
def verify_bill_settled_without_payment(checkout, order, saved_database):
    assert checkout.json().get("settled") is True, checkout.text
    payments = saved_database.execute("SELECT COUNT(*) FROM order_payments WHERE order_id = ?", (order["id"],))
    assert payments.fetchone() == (0,)


@then(parsers.parse("the promo request is rejected with status {status:d}"))
def verify_promo_rejected(promo_update, status):
    assert promo_update.status_code == status, promo_update.text


@then(parsers.parse("the promo rejection gives the minimum bill of ₹{minimum}"))
def verify_promo_minimum_rejection(promo_update, minimum):
    assert f"₹{minimum}" in promo_update.json()["detail"]


@when("captains submit this payment", target_fixture="payment")
def submit_payment(client, order, docstring):
    return client.post(f"/orders/{order['id']}/payment", json=json.loads(docstring))


@when("captains record a split payment of ₹50.00 cash and ₹149.00 UPI", target_fixture="payment")
def record_split_payment(client, order):
    return client.post(f"/orders/{order['id']}/payments", json={"payments": [
        {"method": "cash", "amount": "50.00"}, {"method": "upi", "amount": "149.00"},
    ]})


@then("the bill is settled with both split payment amounts")
def verify_split_payment(client, order, payment):
    assert payment.status_code == 200, payment.text
    billing = client.get(f"/orders/{order['id']}/billing").json()
    assert billing["settled"] is True
    assert sorted(billing["payments"], key=lambda part: part["method"]) == [
        {"method": "cash", "amount": "50.00"}, {"method": "upi", "amount": "149.00"},
    ]


@when(parsers.parse('captains record a "{method}" payment of ₹{amount}'), target_fixture="payment")
def record_payment(client, order, method, amount):
    return client.post(f"/orders/{order['id']}/payment", json={"method": method, "amount": amount})


@then(parsers.parse('the payment response records "{method}" for ₹{amount}'))
def verify_payment(payment, order, method, amount):
    assert payment.status_code == 200, payment.text
    assert payment.json() == {"order_id": order["id"], "method": method, "amount": amount}


@then("retrying the payment returns the same record without saving a duplicate")
def verify_payment_retry(client, order, payment, saved_database):
    record = payment.json()
    retry = record_payment(client, order, record["method"], record["amount"])
    assert retry.status_code == 200, retry.text
    assert retry.json() == record
    rows = saved_database.execute("SELECT COUNT(*) FROM order_payments WHERE order_id = ?", (order["id"],))
    assert rows.fetchone() == (1,)


@then(parsers.parse("the payment request is rejected with status {status:d}"))
def verify_payment_rejected(payment, status):
    assert payment.status_code == status, payment.text


@pytest.mark.takeaway_checkout
@pytest.mark.parametrize(
    ("submitted", "normalized"),
    [("199", "199.00"), ("0199.0", "199.00"), ("0.05", "0.05"), ("000.0", "0.00")],
)
def test_checkout_normalizes_equivalent_amounts(submitted, normalized):
    assert OrderCheckoutInput(order_total=submitted).order_total == normalized


@pytest.mark.takeaway_checkout
def test_order_status_rejects_values_outside_the_current_lifecycle(client, tmp_path):
    menu_id = create_menu(client, "Lunch")
    restaurant_id = assign_lunch_at_location(client, "Central", menu_id)
    sandwich = create_sandwich(client, menu_id, "99.50", "175.00")
    order = place_half_sandwich_order(client, restaurant_id, sandwich, "Anjali Rao")

    with closing(connect(tmp_path / "restaurants.sqlite3")) as connection, connection:
        with pytest.raises(IntegrityError, match="CHECK constraint failed"):
            connection.execute("UPDATE orders SET status = ? WHERE id = ?", ("unknown_status", order["id"]))
