from pytest_bdd import given, parsers, scenarios, then, when


scenarios("takeaway_orders.feature")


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


def assign_lunch_at_location(client, location, menu_id):
    restaurant = client.post(
        "/restaurants", json={"name": "Paneer House", "location": location, "table_count": 0}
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


@when(
    parsers.parse('staff place a takeaway order at Central for two Half paneer sandwiches for customer "{name}"'),
    target_fixture="order",
)
def place_takeaway_order(client, restaurant_menu, sandwich, name):
    return place_half_sandwich_order(client, restaurant_menu[0], sandwich, name)


@when(
    parsers.parse('staff place a takeaway order for "{name}" with customer {detail} "{value}"'),
    target_fixture="order",
)
def place_with_contact_detail(client, restaurant_menu, sandwich, name, detail, value):
    return place_half_sandwich_order(
        client, restaurant_menu[0], sandwich, name, **{f"customer_{detail}": value}
    )


@when(
    parsers.parse('staff place the first takeaway order at Riverside for customer "{name}"'),
    target_fixture="riverside_order",
)
def place_riverside_order(client, riverside_id, sandwich, name):
    return place_half_sandwich_order(client, riverside_id, sandwich, name)


@when(
    parsers.parse('staff place another takeaway order at Central for customer "{name}"'),
    target_fixture="second_central_order",
)
def place_another_central_order(client, restaurant_menu, sandwich, name):
    return place_half_sandwich_order(client, restaurant_menu[0], sandwich, name)


@then("the first order at each location has pickup number 1 and a distinct order ID")
def verify_separate_pickup_sequences(order, riverside_order):
    assert order["pickup_number"] == riverside_order["pickup_number"] == 1
    assert order["id"] != riverside_order["id"]


@then("the second Central order has a higher pickup number than the first")
def verify_higher_pickup_number(order, second_central_order):
    assert second_central_order["pickup_number"] > order["pickup_number"]


def lookup_pickup(client, restaurant_id, pickup_number):
    return client.get(f"/restaurants/{restaurant_id}/orders/{pickup_number}")


@then("viewing pickup number 1 at each location shows that location's order")
def verify_pickup_lookup_per_location(client, restaurant_menu, riverside_id, order, riverside_order):
    central = lookup_pickup(client, restaurant_menu[0], 1)
    riverside = lookup_pickup(client, riverside_id, 1)
    assert central.status_code == 200, central.text
    assert riverside.status_code == 200, riverside.text
    assert central.json()["id"] == order["id"]
    assert riverside.json()["id"] == riverside_order["id"]


@then("the second Central pickup number cannot be found at Riverside")
def verify_unknown_pickup_at_location(client, riverside_id, second_central_order):
    response = lookup_pickup(client, riverside_id, second_central_order["pickup_number"])
    assert response.status_code == 404, response.text


def get_order(client, order_id):
    response = client.get(f"/orders/{order_id}")
    assert response.status_code == 200, response.text
    return response.json()


@when("staff view the saved order at Central by its pickup number", target_fixture="viewed_order")
def view_order(client, restaurant_menu, order):
    response = lookup_pickup(client, restaurant_menu[0], order["pickup_number"])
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


@then(
    parsers.parse('the saved order has name "{name}" and customer {detail} "{value}" with the other contact detail empty')
)
def verify_contact_detail(client, order, name, detail, value):
    expected = {"name": name, "phone": None, "email": None}
    expected[detail] = value
    assert customer_details(get_order(client, order["id"])) == expected


@when(
    parsers.parse("staff try to place a takeaway order at Central with {invalid_input}"),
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
    elif invalid_input == "no customer name":
        del payload["customer_name"]
    elif invalid_input == "a customer name containing only spaces":
        payload["customer_name"] = "   "
    else:
        raise AssertionError(f"Unknown test case: {invalid_input}")
    return place_order(client, restaurant_menu[0], payload)


@then("the order request is rejected as invalid")
def verify_rejected_order(rejected_order):
    assert rejected_order.status_code == 422, rejected_order.text


@when("staff add one Full paneer sandwich without a comment")
def add_line(client, order, sandwich):
    response = client.post(f"/orders/{order['id']}/items", json=order_line(sandwich["id"], "Full", 1))
    assert response.status_code == 201, response.text


@when("staff remove the Half paneer sandwich line without a comment")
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
    parsers.parse("staff try to change the Lunch price of a Half paneer sandwich to ₹{price} through {method}"),
    target_fixture="price_update",
)
def attempt_price_update(client, sandwich, price, method):
    return update_half_price(client, sandwich, price, method)


@then("the menu price update is rejected because the portion is in use")
def verify_price_conflict(price_update):
    assert price_update.status_code == 409, price_update.text


@when(parsers.parse("staff change the Lunch price of a Half paneer sandwich to ₹{price}"))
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


@when("staff mark that order as abandoned")
def abandon_order(client, order):
    response = client.post(f"/orders/{order['id']}/abandon")
    assert response.status_code == 204, response.text


@then("the saved order is abandoned and keeps its original pickup number")
def verify_abandoned_order(client, order):
    saved = get_order(client, order["id"])
    assert saved["status"] == "abandoned"
    assert saved["pickup_number"] == order["pickup_number"]
