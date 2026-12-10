import json

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("menu_assignment.feature", "menu_items.feature")


@pytest.fixture
def restaurant_ids():
    return {}


@pytest.fixture
def menu_ids():
    return {}


@given(parsers.parse('the "{name}" restaurant exists'))
def register_restaurant(client, restaurant_ids, name):
    response = client.post(
        "/restaurants", json={"name": name, "location": name, "table_count": 12}
    )
    assert response.status_code == 201
    restaurant_ids[name] = response.json()["id"]


@given(parsers.parse('the "{name}" menu exists'))
def register_menu(client, menu_ids, name):
    response = client.post("/menus", json={"name": name})
    assert response.status_code == 201
    menu_ids[name] = response.json()["id"]


@when(
    parsers.parse('I create the "{name}" menu for the "{brand}" brand'),
    target_fixture="creation",
)
def create_branded_menu(client, name, brand):
    details = {"name": name, "brand": brand}
    return client.post("/menus", json=details), details


@then("the API returns the created menu")
def verify_created_menu(creation):
    response, details = creation
    assert response.status_code == 201
    menu = response.json()
    assert isinstance(menu["id"], int)
    assert menu == {"id": menu["id"], **details}


@then(parsers.parse('the saved menu is named "{name}" for the "{brand}" brand'))
def verify_saved_menu_details(creation, saved_database, name, brand):
    response, _ = creation
    assert response.status_code == 201
    (saved_name, saved_brand) = saved_database.execute(
        "SELECT name, brand FROM menus WHERE id = ?", (response.json()["id"],)
    ).fetchone()
    assert (saved_name, saved_brand) == (name, brand)


def post_assignment(client, restaurant_id, menu_id):
    return client.post(f"/restaurants/{restaurant_id}/menus/{menu_id}")


@given(parsers.parse('the "{menu}" menu is assigned to "{restaurant}"'))
def existing_menu_assignment(client, menu_ids, restaurant_ids, menu, restaurant):
    response = post_assignment(client, restaurant_ids[restaurant], menu_ids[menu])
    assert response.status_code == 204


@given("Central has an unpaid checked-out bill for a Lunch item")
def unpaid_menu_bill(client, menu_ids, restaurant_ids):
    create_checked_out_menu_order(client, menu_ids, restaurant_ids)


@given("Central has a paid checked-out bill for a Lunch item")
def paid_menu_bill(client, menu_ids, restaurant_ids):
    order_id = create_checked_out_menu_order(client, menu_ids, restaurant_ids)
    payment = client.post(
        f"/orders/{order_id}/payment", json={"method": "cash", "amount": "25.00"}
    )
    assert payment.status_code == 200


def create_checked_out_menu_order(client, menu_ids, restaurant_ids):
    item = client.post(
        f"/menus/{menu_ids['Lunch']}/items",
        json={"name": "Soup", "category": "Starters", "prices": {"standard": "25.00"}},
    )
    assert item.status_code == 201
    order = client.post(
        f"/restaurants/{restaurant_ids['Central']}/orders",
        json={
            "items": [{"menu_item_id": item.json()["id"], "portion": "standard", "quantity": 1}],
            "customer_name": "Anjali Rao",
        },
    )
    assert order.status_code == 201
    order_id = order.json()["id"]
    bill = client.post(f"/orders/{order_id}/checkout", json={"order_total": "25.00"})
    assert bill.status_code == 200
    return order_id


@when(
    parsers.parse('I unassign the "{menu}" menu from "{restaurant}"'),
    target_fixture="menu_unassignment",
)
def unassign_menu(client, menu_ids, restaurant_ids, menu, restaurant):
    return client.delete(
        f"/restaurants/{restaurant_ids[restaurant]}/menus/{menu_ids[menu]}"
    )


@then("the menu unassignment is rejected because a bill is pending")
def reject_unassignment_with_pending_bill(menu_unassignment):
    assert menu_unassignment.status_code == 409


@when(parsers.parse('I assign the "{menu}" menu to "{restaurant}"'))
def assign_menu(client, menu_ids, restaurant_ids, menu, restaurant):
    response = post_assignment(client, restaurant_ids[restaurant], menu_ids[menu])
    assert response.status_code == 204


def get_assigned_menus(client, restaurant_id):
    response = client.get(f"/restaurants/{restaurant_id}/menus")
    assert response.status_code == 200
    return response.json()


@then(parsers.parse('"{restaurant}" has the menus "{names}"'))
def verify_assigned_menus(client, restaurant_ids, menu_ids, restaurant, names):
    menus = get_assigned_menus(client, restaurant_ids[restaurant])
    expected = [(menu_ids[name], name) for name in names.split(", ")]
    actual = [(menu["id"], menu["name"]) for menu in menus]
    assert sorted(actual) == sorted(expected)


@then(parsers.parse('"{restaurant}" has no assigned menus'))
def verify_no_assigned_menus(client, restaurant_ids, restaurant):
    assert get_assigned_menus(client, restaurant_ids[restaurant]) == []


@when(
    parsers.parse('I try to assign the "{menu}" menu to "{restaurant}"'),
    target_fixture="missing_resource",
)
def assign_with_unknown_resource(client, menu_ids, restaurant_ids, menu, restaurant):
    return post_assignment(client, restaurant_ids.get(restaurant, 0), menu_ids.get(menu, 0))


@when("I request the menus of an unknown restaurant", target_fixture="missing_resource")
def list_for_unknown_restaurant(client):
    return client.get("/restaurants/0/menus")


@then(parsers.parse('the API reports "{message}"'))
def verify_missing_resource(missing_resource, message):
    assert missing_resource.status_code == 404
    assert missing_resource.json()["detail"] == message


@when(parsers.parse('I add a portion-priced item to "{menu}"'), target_fixture="item")
def add_portion_priced_item(client, menu_ids, menu):
    menu_id = menu_ids[menu]
    details = {
        "name": "Paneer sandwich",
        "category": "Sandwiches",
        "image_url": "https://example.com/sandwich.jpg",
        "description": "Grilled sandwich",
        "prices": {"Half": "99.50", "Full": "175.00"},
    }
    response = client.post(f"/menus/{menu_id}/items", json=details)
    assert response.status_code == 201
    item = response.json()
    assert isinstance(item["id"], int)
    assert item == {"id": item["id"], "menu_id": menu_id, **details}
    return item


def get_menu_items(client, menu_id):
    response = client.get(f"/menus/{menu_id}")
    assert response.status_code == 200
    return response.json()["items"]


@then(parsers.parse('"{menu}" contains the original item'))
def verify_item(client, menu_ids, menu, item):
    menu_id = menu_ids[menu]
    assert get_menu_items(client, menu_id) == [{**item, "menu_id": menu_id}]


@then("the portion prices are stored in paise")
def verify_saved_prices(saved_database, item):
    (prices,) = saved_database.execute(
        "SELECT prices FROM menu_items WHERE id = ?", (item["id"],)
    ).fetchone()
    assert json.loads(prices) == {"Half": 9950, "Full": 17500}


@when(
    "I rename the item, update its portion prices, and clear its description",
    target_fixture="updated_item",
)
def edit_item(client, item):
    changes = {
        "name": "Grilled paneer sandwich",
        "description": None,
        "prices": {"": "0.00", "Full": "199.25", "Large": "250.00"},
    }
    response = client.patch(f"/menu-items/{item['id']}", json=changes)
    assert response.status_code == 200
    assert response.json() == {
        **item,
        **changes,
        "prices": {"standard": "0.00", "Full": "199.25", "Large": "250.00"},
    }
    return response.json()


@then(parsers.parse('"{menu}" contains the updated item'))
def verify_updated_item(client, menu_ids, menu, updated_item):
    assert get_menu_items(client, menu_ids[menu]) == [updated_item]


@when("I unassign the item")
def unassign_item(client, item):
    response = client.patch(f"/menu-items/{item['id']}", json={"menu_id": None})
    assert response.status_code == 200
    assert response.json() == {**item, "menu_id": None}


@then("the item is saved without a menu assignment")
def verify_unassigned_item(saved_database, item):
    (menu_id,) = saved_database.execute(
        "SELECT menu_id FROM menu_items WHERE id = ?", (item["id"],)
    ).fetchone()
    assert menu_id is None


@when(parsers.parse('I assign the item to "{menu}"'))
def reassign_item(client, menu_ids, menu, item):
    menu_id = menu_ids[menu]
    response = client.patch(f"/menu-items/{item['id']}", json={"menu_id": menu_id})
    assert response.status_code == 200
    assert response.json() == {**item, "menu_id": menu_id}


@then(parsers.parse('"{menu}" has no items'))
def verify_empty_menu(client, menu_ids, menu):
    assert get_menu_items(client, menu_ids[menu]) == []


@when(
    parsers.parse('I submit an item to "{menu}" with prices {prices}'),
    target_fixture="portion_price_submission",
)
def submit_item_with_prices(client, menu_ids, menu, prices):
    # Send raw JSON so repeated keys reach the API.
    return client.post(
        f"/menus/{menu_ids[menu]}/items",
        content=(
            '{"name": "Paneer sandwich", "category": "Sandwiches", '
            f'"prices": {prices}}}'
        ),
        headers={"Content-Type": "application/json"},
    )


@when(
    parsers.parse("I submit an edit with prices {prices}"),
    target_fixture="portion_price_submission",
)
def submit_item_edit_with_prices(client, item, prices):
    return client.patch(
        f"/menu-items/{item['id']}",
        content=f'{{"prices":{prices}}}',
        headers={"Content-Type": "application/json"},
    )


@then(parsers.parse('"{menu}" contains an item with prices {prices}'))
def verify_submitted_prices(client, menu_ids, menu, portion_price_submission, prices):
    assert portion_price_submission.status_code == 201
    (item,) = get_menu_items(client, menu_ids[menu])
    assert item["prices"] == json.loads(prices)


@then("the API rejects the portion prices")
def verify_invalid_prices(portion_price_submission):
    assert portion_price_submission.status_code == 422


@when("I try to assign the item to an unknown menu", target_fixture="missing_resource")
def reassign_to_unknown_menu(client, item):
    return client.patch(f"/menu-items/{item['id']}", json={"menu_id": 0})
