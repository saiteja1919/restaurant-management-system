import json

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("menu_assignment.feature", "menu_items.feature")


def test_admin_can_rename_and_delete_a_shared_menu_without_losing_order_items(client):
    menu = client.post("/menus", json={"name": "Lunch", "brand": "Riverside"}).json()
    menu_id = menu["id"]
    locations = [
        client.post("/restaurants", json={"name": name, "location": name, "table_count": 0}).json()["id"]
        for name in ("Central", "Market")
    ]
    for restaurant_id in locations:
        assert post_assignment(client, restaurant_id, menu_id).status_code == 204
    item = client.post(f"/menus/{menu_id}/items", json={"name": "Soup", "category": "Lunch", "prices": {"Bowl": "50.00"}}).json()
    item_id = item["id"]
    order = client.post(f"/restaurants/{locations[0]}/orders", json={"items": [{"menu_item_id": item_id, "portion": "Bowl", "quantity": 1}]}).json()

    assert client.patch(f"/menus/{menu_id}", json={"name": "  "}).status_code == 422
    renamed = {**menu, "name": "Daily specials"}
    assert client.patch(f"/menus/{menu_id}", json={"name": "  Daily specials  "}).json() == renamed
    assert client.delete(f"/menus/{menu_id}").status_code == 409
    for restaurant_id in locations:
        assert get_assigned_menus(client, restaurant_id) == [renamed]

    order_id = order["id"]
    assert client.post(f"/orders/{order_id}/abandon", json={"reason": "Customer left"}).status_code == 204
    assert client.delete(f"/menus/{menu_id}").status_code == 204
    assert client.get("/menus").json() == []
    assert client.get(f"/menus/{menu_id}").status_code == 404
    assert client.patch(f"/menu-items/{item_id}", json={"is_discontinued": False}).status_code == 404
    for restaurant_id in locations:
        assert get_assigned_menus(client, restaurant_id) == []
    assert client.get(f"/orders/{order_id}").json()["items"][0]["menu_item_id"] == item_id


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


@when(
    parsers.parse('I unassign the "{menu}" menu from "{restaurant}"'),
    target_fixture="menu_unassignment",
)
def unassign_menu(client, menu_ids, restaurant_ids, menu, restaurant):
    return client.delete(
        f"/restaurants/{restaurant_ids[restaurant]}/menus/{menu_ids[menu]}"
    )


@then("the menu unassignment succeeds")
def verify_unassignment_succeeds(menu_unassignment):
    assert menu_unassignment.status_code == 204, menu_unassignment.text


@then("the menu unassignment is rejected because an order is active")
def verify_active_order_blocks_unassignment(menu_unassignment):
    assert menu_unassignment.status_code == 409, menu_unassignment.text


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
    assert item == {"id": item["id"], "menu_id": menu_id, "is_discontinued": False, "in_default": True, **details}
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


@when(parsers.parse('the item is on a {state} {order_type} order at "{restaurant}"'), target_fixture="item_order")
def place_order_for_menu_item(client, item, restaurant_ids, state, order_type, restaurant):
    location = f"/restaurants/{restaurant_ids[restaurant]}"
    if order_type == "dine-in":
        location += "/tables/1"
    response = client.post(
        f"{location}/orders",
        json={"items": [{"menu_item_id": item["id"], "portion": "Half", "quantity": 1}]},
    )
    assert response.status_code == 201, response.text
    order_id = response.json()["id"]
    order_url = f"/orders/{order_id}"
    if state == "abandoned":
        response = client.post(f"{order_url}/abandon", json={"reason": "Customer left"})
        assert response.status_code == 204, response.text
    elif state == "removed-line":
        (line,) = client.get(order_url).json()["items"]
        response = client.post(f"{order_url}/items/{line['id']}/remove")
        assert response.status_code == 204, response.text
    elif state in {"unpaid", "paid", "zero-balance"}:
        checkout = {"order_total": "99.50"}
        if state == "zero-balance":
            promo = client.post("/promo-codes", json={"code": "FREE", "discount": "99.50"})
            assert promo.status_code == 201, promo.text
            response = client.put(f"{order_url}/promo-code", json={"code": "FREE"})
            assert response.status_code == 200, response.text
            checkout["amount_due"] = "0.00"
        response = client.post(f"{order_url}/checkout", json=checkout)
        assert response.status_code == 200, response.text
        if state == "paid":
            response = client.post(f"{order_url}/payment", json={"method": "cash", "amount": "99.50"})
            assert response.status_code == 200, response.text
    return order_id


@when("I try to remove, edit, and batch edit the item", target_fixture="item_changes")
def try_to_change_active_item(client, item):
    url = f"/menu-items/{item['id']}"
    replacement = {key: value for key, value in item.items() if key not in {"menu_id", "is_discontinued", "in_default"}}
    replacement["prices"] = {**item["prices"], "Full": "180.00"}
    return [
        client.patch(url, json={"is_discontinued": True}),
        client.patch(url, json={"name": "Grilled paneer"}),
        client.post(
            f"/menus/{item['menu_id']}/items/batch",
            json={"items": [
                {"name": "Soup", "category": "Starters", "prices": {"standard": "50.00"}},
                replacement,
            ]},
        ),
    ]


@then("the API rejects all changes because the item is on an active order")
def verify_active_order_blocks_changes(item_changes, item):
    for response in item_changes:
        assert response.status_code == 409, response.text
        assert response.json()["detail"] == (
            f"Cannot change “{item['name']}” while it is on an in-progress order or an unpaid bill."
        )


@then("the order still contains its saved item reference")
def verify_saved_order_reference(client, saved_database, item_order, item):
    (menu_item_id, unit_price_paise) = saved_database.execute(
        "SELECT menu_item_id, unit_price_paise FROM order_items WHERE order_id = ?",
        (item_order,),
    ).fetchone()
    assert (menu_item_id, unit_price_paise) == (item["id"], 9950)
    order_url = f"/orders/{item_order}"
    names = client.get(f"{order_url}/menu-item-names")
    assert names.status_code == 200, names.text
    order = client.get(order_url).json()
    expected_names = {str(item["id"]): item["name"]} if order["items"] else {}
    assert names.json() == expected_names


@when("I discontinue the item")
def discontinue_item(client, item):
    response = client.patch(f"/menu-items/{item['id']}", json={"is_discontinued": True})
    assert response.status_code == 200, response.text
    assert response.json() == {**item, "is_discontinued": True}


@then(parsers.parse('"{menu}" lists the original item as discontinued for admins'))
def verify_discontinued_item(client, menu_ids, menu, item):
    response = client.get(f"/menus/{menu_ids[menu]}", params={"include_discontinued": True})
    assert response.status_code == 200, response.text
    assert response.json()["items"] == [{**item, "is_discontinued": True}]


@then(parsers.parse('the discontinued item cannot be ordered at "{restaurant}"'))
def verify_discontinued_item_cannot_be_ordered(client, restaurant_ids, restaurant, item):
    response = client.post(
        f"/restaurants/{restaurant_ids[restaurant]}/orders",
        json={"items": [{"menu_item_id": item["id"], "portion": "Half", "quantity": 1}]},
    )
    assert response.status_code == 422, response.text


@when("I restore the discontinued item")
def restore_item(client, item):
    response = client.patch(f"/menu-items/{item['id']}", json={"is_discontinued": False})
    assert response.status_code == 200, response.text
    assert response.json() == item


@then("I can import the same details as a new item with a different ID")
def import_replacement_as_new_item(client, item):
    details = {key: value for key, value in item.items() if key not in {"id", "menu_id", "is_discontinued", "in_default"}}
    response = client.post(f"/menus/{item['menu_id']}/items/batch", json={"items": [details]})
    assert response.status_code == 200, response.text
    (replacement,) = response.json()["items"]
    assert replacement["id"] != item["id"]
    assert replacement == {**item, "id": replacement["id"]}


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
