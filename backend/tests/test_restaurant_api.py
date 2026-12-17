import json

from pytest_bdd import given, parsers, scenarios, then, when

from conftest import PASSWORD

scenarios("restaurant_setup.feature")

RESTAURANT_DETAILS = {"name": "Riverside", "location": "Central", "table_count": 12}


def test_delete_restaurant_keeps_settled_orders_and_blocks_new_ones(client, sign_in):
    restaurant = client.post("/restaurants", json=RESTAURANT_DETAILS).json()
    restaurant_id = restaurant["id"]
    location_url = f"/restaurants/{restaurant_id}"
    staff = client.post("/users", json={
        "name": "Ravi", "username": "ravi", "password": PASSWORD, "role": "captain", "restaurant_ids": [restaurant_id],
    }).json()
    captain = sign_in("ravi")
    menu_id = client.post("/menus", json={"name": "Lunch"}).json()["id"]
    assert client.post(f"{location_url}/menus/{menu_id}").status_code == 204
    item = client.post(f"/menus/{menu_id}/items", json={"name": "Soup", "category": "Lunch", "prices": {"Bowl": "50.00"}}).json()
    assert client.patch(f"{location_url}/tables/2", json={"name": "Window"}).status_code == 204
    order_payload = {"items": [{"menu_item_id": item["id"], "portion": "Bowl", "quantity": 1}]}
    order = captain.post(f"{location_url}/tables/2/orders", json=order_payload).json()
    order_url = f"/orders/{order['id']}"

    assert captain.delete(location_url).status_code == 403
    assert client.delete(location_url).status_code == 409
    assert captain.post(f"{order_url}/checkout", json={"order_total": "50.00"}).status_code == 200
    assert client.delete(location_url).status_code == 409
    assert captain.post(f"{order_url}/payment", json={"method": "cash", "amount": "50.00"}).status_code == 200
    assert client.delete(location_url).status_code == 204
    assert client.delete(location_url).status_code == 204

    assert client.get("/restaurants").json() == []
    assert captain.get("/restaurants?include_archived=true").json() == [restaurant]
    assert client.get(location_url).status_code == 404
    assert client.get(f"{location_url}/menu-items").status_code == 404
    assert client.get(f"{location_url}/tables").status_code == 404
    assert captain.get(f"{location_url}/tables?include_archived=true").json()["names"] == {"2": "Window"}
    assert captain.get(f"{location_url}/orders").json()["orders"][0]["id"] == order["id"]
    assert captain.get(f"{order_url}/billing").json()["settled"] is True
    assert captain.post(f"{location_url}/orders", json=order_payload).status_code == 404
    assert client.post(f"{location_url}/menus/{menu_id}").status_code == 404
    assert client.patch(f"/users/{staff['id']}", json={"name": "Ravi Kumar", "restaurant_ids": [restaurant_id]}).status_code == 200
    assert client.get(f"/menus/{menu_id}").status_code == 200


def submit_registration(client, details):
    return client.post("/restaurants", json=details), details


@when(
    parsers.parse("I register a restaurant with {table_count:d} tables"),
    target_fixture="registration",
)
def register_restaurant(client, table_count):
    return submit_registration(client, {**RESTAURANT_DETAILS, "table_count": table_count})


@when(
    parsers.parse('I register a restaurant named "{name}" in "{location}"'),
    target_fixture="registration",
)
def register_restaurant_with_name_and_location(client, name, location):
    return submit_registration(
        client, {**RESTAURANT_DETAILS, "name": name, "location": location}
    )


@when(
    parsers.parse("I register a restaurant without a {field:w}"),
    target_fixture="registration",
)
def register_restaurant_without_field(client, field):
    details = RESTAURANT_DETAILS.copy()
    del details[field]
    return submit_registration(client, details)


@when(
    parsers.parse("I register a restaurant with {value} as its {field:w}"),
    target_fixture="registration",
)
def register_restaurant_with_field_value(client, field, value):
    return submit_registration(client, {**RESTAURANT_DETAILS, field: json.loads(value)})


@given("I have registered a restaurant", target_fixture="registered_restaurant")
def registered_restaurant(client):
    response, _ = register_restaurant(client, table_count=12)
    assert response.status_code == 201
    return response.json()


@when("I list restaurants", target_fixture="restaurant_list")
def list_restaurants(client):
    return client.get("/restaurants")


@given(
    parsers.parse(
        'a restaurant exists with name "{name}", location "{location}", and {table_count:d} tables'
    ),
    target_fixture="registered_restaurant",
)
def register_restaurant_with_details(client, name, location, table_count):
    response = client.post(
        "/restaurants", json={"name": name, "location": location, "table_count": table_count}
    )
    assert response.status_code == 201
    return response.json()


@when(
    parsers.parse(
        'the admin updates it to name "{name}", location "{location}", and {table_count:d} tables'
    ),
    target_fixture="restaurant_update",
)
def update_registered_restaurant(client, registered_restaurant, name, location, table_count):
    details = {"name": name, "location": location, "table_count": table_count}
    response = client.put(f"/restaurants/{registered_restaurant['id']}", json=details)
    return response, details, registered_restaurant["id"]


@when(
    parsers.parse('I update restaurant ID {restaurant_id:d} to "{name}" in "{location}" with {table_count:d} tables'),
    target_fixture="restaurant_update",
)
def update_unknown_restaurant(client, restaurant_id, name, location, table_count):
    details = {"name": name, "location": location, "table_count": table_count}
    response = client.put(f"/restaurants/{restaurant_id}", json=details)
    return response, details, restaurant_id


@when(
    parsers.parse("I look up restaurant ID {restaurant_id:d}"),
    target_fixture="unknown_restaurant",
)
def look_up_unknown_restaurant(client, restaurant_id):
    return client.get(f"/restaurants/{restaurant_id}")


@then("I can retrieve the restaurant by ID with the submitted details")
def retrieve_restaurant(client, registration):
    created, details = registration
    assert created.status_code == 201
    restaurant_id = created.json()["id"]

    response = client.get(f"/restaurants/{restaurant_id}")

    assert response.status_code == 200
    assert response.json() == {"id": restaurant_id, **details}


@then(parsers.parse('the saved restaurant is named "{name}" in "{location}"'))
def verify_saved_restaurant_details(registration, saved_database, name, location):
    created, _ = registration
    assert created.status_code == 201
    (saved_name, saved_location) = saved_database.execute(
        "SELECT name, location FROM restaurants WHERE id = ?", (created.json()["id"],)
    ).fetchone()
    assert (saved_name, saved_location) == (name, location)


@then("the registered restaurant appears in the list")
def restaurant_appears_in_list(restaurant_list, registered_restaurant):
    assert restaurant_list.status_code == 200
    assert registered_restaurant in restaurant_list.json()


@then(parsers.parse("the {field} is rejected"))
def reject_restaurant_field(registration, field):
    response, _ = registration
    assert response.status_code == 422
    field_name = field.replace(" ", "_")
    errors = response.json()["detail"]
    assert any(error["loc"] == ["body", field_name] for error in errors)


@then("the API reports that the restaurant was not found")
def report_unknown_restaurant(unknown_restaurant):
    assert unknown_restaurant.status_code == 404
    assert unknown_restaurant.json()["detail"] == "Restaurant not found"


@then("the update response and restaurant lookup contain the new details")
def verify_restaurant_update(client, restaurant_update):
    response, details, restaurant_id = restaurant_update
    assert response.status_code == 200
    assert response.json() == {"id": restaurant_id, **details}
    assert client.get(f"/restaurants/{restaurant_id}").json() == response.json()


@then("the restaurant update is rejected because it was not found")
def report_unknown_restaurant_update(restaurant_update):
    response, _, _ = restaurant_update
    assert response.status_code == 404
    assert response.json()["detail"] == "Restaurant not found"
