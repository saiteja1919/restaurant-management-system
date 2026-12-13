import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from conftest import PASSWORD

scenarios("restaurant_menu_items.feature")


@pytest.fixture
def ids():
    """IDs of restaurants, menus and items by name."""
    return {}


@pytest.fixture
def state():
    return {}


def _item_url(ids, restaurant, item):
    return f"/restaurants/{ids[restaurant]}/menu-items/{ids[item]}"


def _listed(client, ids, restaurant, query=""):
    response = client.get(f"/restaurants/{ids[restaurant]}/menu-items{query}")
    assert response.status_code == 200, response.text
    return response.json()


def _served(client, ids, restaurant, item, query=""):
    (found,) = [entry for entry in _listed(client, ids, restaurant, query) if entry["id"] == ids[item]]
    return found


def _change(client, ids, restaurant, item, name, category, prices):
    return client.put(_item_url(ids, restaurant, item), json={"name": name, "category": category, "prices": prices})


def _mark(client, ids, restaurant, item, status):
    return client.put(_item_url(ids, restaurant, item) + "/status", json={"status": status})


def _order(client, ids, restaurant, item, portion):
    return client.post(
        f"/restaurants/{ids[restaurant]}/orders",
        json={"items": [{"menu_item_id": ids[item], "portion": portion, "quantity": 1}]},
    )


def _create_menu_with_item(client, ids, menu, item, prices):
    response = client.post("/menus", json={"name": menu})
    assert response.status_code == 201
    ids[menu] = response.json()["id"]
    response = client.post(f"/menus/{ids[menu]}/items", json={"name": item, "category": "Drinks", "prices": prices})
    assert response.status_code == 201
    ids[item] = response.json()["id"]


@given(parsers.parse('the "{first}" and "{second}" restaurants both serve the "{menu}" menu'))
def restaurants_share_menu(client, ids, first, second, menu):
    response = client.post("/menus", json={"name": menu})
    assert response.status_code == 201
    ids[menu] = response.json()["id"]
    for name in (first, second):
        response = client.post("/restaurants", json={"name": name, "location": name, "table_count": 4})
        assert response.status_code == 201
        ids[name] = response.json()["id"]
        assert client.post(f"/restaurants/{ids[name]}/menus/{ids[menu]}").status_code == 204


@given(parsers.parse('the "{menu}" menu has "{item}" in "{category}" at "{half}" for Half and "{full}" for Full'))
def menu_has_item(client, ids, menu, item, category, half, full):
    response = client.post(
        f"/menus/{ids[menu]}/items", json={"name": item, "category": category, "prices": {"Half": half, "Full": full}}
    )
    assert response.status_code == 201
    ids[item] = response.json()["id"]


@given(parsers.parse('"{restaurant}" also serves the "{menu}" menu with "{item}" at "{price}"'))
def restaurant_serves_second_menu(client, ids, restaurant, menu, item, price):
    _create_menu_with_item(client, ids, menu, item, {"standard": price})
    assert client.post(f"/restaurants/{ids[restaurant]}/menus/{ids[menu]}").status_code == 204


@given(parsers.parse('the "{menu}" menu with "{item}" at "{price}" is not served at "{restaurant}"'))
def menu_not_served(client, ids, menu, item, price, restaurant):
    _create_menu_with_item(client, ids, menu, item, {"standard": price})


@given(parsers.parse('"{item}" at "{restaurant}" costs "{price}" for Half'))
def restaurant_price(client, ids, item, restaurant, price):
    assert _change(client, ids, restaurant, item, item, "Starters", {"Half": price}).status_code == 200


@given(parsers.parse('"{item}" at "{restaurant}" is named "{name}"'))
def restaurant_name(client, ids, item, restaurant, name):
    assert _change(client, ids, restaurant, item, name, "Starters", {}).status_code == 200


@given(parsers.parse('"{item}" is "{status}" at "{restaurant}"'))
def item_status(client, ids, item, status, restaurant):
    assert _mark(client, ids, restaurant, item, status).status_code == 200


@given(parsers.parse('a captain works at "{restaurant}"'), target_fixture="captain")
def captain_at(client, sign_in, ids, restaurant):
    response = client.post(
        "/users",
        json={
            "name": "Ravi", "username": "ravi", "password": PASSWORD, "role": "captain",
            "restaurant_ids": [ids[restaurant]],
        },
    )
    assert response.status_code == 201, response.text
    return sign_in("ravi")


@given(parsers.parse('a takeaway order for one "{item}" {portion} is placed at "{restaurant}"'))
@when(parsers.parse('a takeaway order for one "{item}" {portion} is placed at "{restaurant}"'))
def place_takeaway(client, ids, state, item, portion, restaurant):
    response = _order(client, ids, restaurant, item, portion)
    assert response.status_code == 201, response.text
    state["order"] = response.json()


@when(parsers.parse('I list the items served at "{restaurant}"'), target_fixture="served")
def list_served(client, ids, restaurant):
    return _listed(client, ids, restaurant)


@when(parsers.parse('I change "{item}" at "{restaurant}" to "{name}" in "{category}" at "{price}" for {portion}'))
def change_item(client, ids, state, item, restaurant, name, category, price, portion):
    state["response"] = _change(client, ids, restaurant, item, name, category, {portion: price})


@when(parsers.parse('I mark "{item}" "{status}" at "{restaurant}"'))
def mark_item(client, ids, state, item, status, restaurant):
    state["response"] = _mark(client, ids, restaurant, item, status)


@when(parsers.parse('I mark "{item}" "{status}" at the restaurants "{restaurants}"'))
def mark_at_restaurants(client, ids, state, item, status, restaurants):
    state["response"] = client.put(
        f"/menu-items/{ids[item]}/restaurants/status",
        json={"restaurant_ids": [ids[r] for r in restaurants.split(", ")], "status": status},
    )
    assert state["response"].status_code == 200, state["response"].text


@when(parsers.parse('the menu renames "{item}" to "{name}"'))
def rename_globally(client, ids, item, name):
    assert client.patch(f"/menu-items/{ids[item]}", json={"name": name}).status_code == 200


@when(parsers.parse('the menu changes the "{item}" portions to only Full at "{price}"'))
def change_portions(client, ids, item, price):
    response = client.patch(f"/menu-items/{ids[item]}", json={"prices": {"Full": price}})
    assert response.status_code == 200, response.text


@when(parsers.parse('the menu changes the "{item}" Half price to "{price}"'))
def change_half_price(client, ids, item, price):
    response = client.patch(f"/menu-items/{ids[item]}", json={"prices": {"Half": price, "Full": "180.00"}})
    assert response.status_code == 200, response.text


@when(parsers.parse('the "{menu}" menu is unassigned from "{restaurant}" and assigned again'))
def reassign(client, ids, menu, restaurant):
    url = f"/restaurants/{ids[restaurant]}/menus/{ids[menu]}"
    assert client.delete(url).status_code == 204
    assert client.post(url).status_code == 204


@then(parsers.parse('I see "{first}" from "{first_menu}" and "{second}" from "{second_menu}"'))
def see_menu_names(served, first, first_menu, second, second_menu):
    assert [(item["name"], item["menu_name"]) for item in served] == [(first, first_menu), (second, second_menu)]


@then("every item is available")
def all_available(served):
    assert {item["status"] for item in served} == {"available"}


@then(parsers.parse('"{restaurant}" sells "{name}" in "{category}" at "{half}" for Half and "{full}" for Full'))
def sells(client, ids, restaurant, name, category, half, full):
    (found,) = [entry for entry in _listed(client, ids, restaurant) if entry["name"] == name]
    assert (found["category"], found["prices"]) == (category, {"Half": half, "Full": full})


@then(parsers.parse('at "{restaurant}" the changed fields are "{fields}" and the menu values are kept'))
def changed_fields(client, ids, restaurant, fields):
    (found,) = _listed(client, ids, restaurant)
    assert found["customized"] == fields.split(", ")
    assert found["price_overrides"] == {"Half": "130.00"}
    assert found["menu_values"] == {
        "name": "Tikka", "category": "Starters", "description": None, "image_url": None,
        "prices": {"Half": "100.00", "Full": "180.00"},
    }


@then(parsers.parse('"{item}" has no changes at "{restaurant}"'))
def no_changes(client, ids, item, restaurant, saved_database):
    found = _served(client, ids, restaurant, item)
    assert (found["customized"], found["status"]) == ([], "available")
    for table in ("restaurant_menu_items", "restaurant_item_prices"):
        count = saved_database.execute(
            f"SELECT COUNT(*) FROM {table} WHERE restaurant_id = ? AND menu_item_id = ?", (ids[restaurant], ids[item])
        ).fetchone()[0]
        assert count == 0, table


@then(parsers.parse('"{item}" is "{status}" at "{restaurant}"'))
def status_is(client, ids, item, status, restaurant):
    assert _served(client, ids, restaurant, item)["status"] == status


@then(parsers.parse('"{restaurant}" does not list "{item}"'))
def not_listed(client, ids, restaurant, item):
    assert ids[item] not in {entry["id"] for entry in _listed(client, ids, restaurant)}


@then(parsers.parse('with discontinued items "{restaurant}" lists "{item}" as "{status}"'))
def listed_with_discontinued(client, ids, restaurant, item, status):
    assert _served(client, ids, restaurant, item, "?include_discontinued=true")["status"] == status


@then(parsers.parse('the order line costs "{price}"'))
def order_line_costs(state, price):
    (line,) = state["order"]["items"]
    assert line["unit_price"] == price


@then(parsers.parse('a takeaway order for one "{item}" {portion} at "{restaurant}" fails with {code:d} "{message}"'))
def order_fails(client, ids, item, portion, restaurant, code, message):
    response = _order(client, ids, restaurant, item, portion)
    assert (response.status_code, response.json()["detail"]) == (code, message)


@then(parsers.parse('a takeaway order for one "{item}" {portion} at "{restaurant}" is accepted'))
def order_accepted(client, ids, item, portion, restaurant):
    assert _order(client, ids, restaurant, item, portion).status_code == 201


@then(parsers.parse('the request fails with {code:d} "{message}"'))
def request_fails(state, code, message):
    assert state["response"].status_code == code, state["response"].text
    assert state["response"].json()["detail"] == message


@then(parsers.parse('the captain sees "{name}" at "{restaurant}"'))
def captain_sees(captain, ids, name, restaurant):
    assert [entry["name"] for entry in _listed(captain, ids, restaurant)] == [name]


@then(parsers.parse('the captain can mark "{item}" "{first}" and then "{second}" at "{restaurant}"'))
def captain_marks(captain, ids, item, first, second, restaurant):
    for status in (first, second):
        response = _mark(captain, ids, restaurant, item, status)
        assert (response.status_code, response.json()["status"]) == (200, status)


@then(parsers.parse('the captain gets {code:d} marking "{item}" "{status}" at "{restaurant}"'))
def captain_mark_refused(captain, ids, code, item, status, restaurant):
    assert _mark(captain, ids, restaurant, item, status).status_code == code


@then(parsers.parse('the captain gets {code:d} changing "{item}" at "{restaurant}"'))
def captain_change_refused(captain, ids, code, item, restaurant):
    assert _change(captain, ids, restaurant, item, "X", "Y", {}).status_code == code


@then(parsers.parse('the captain does not see "{item}" at "{restaurant}" even when asking for discontinued items'))
def captain_cannot_see_discontinued(captain, ids, item, restaurant):
    assert ids[item] not in {entry["id"] for entry in _listed(captain, ids, restaurant, "?include_discontinued=true")}


def _restaurant(client, ids, name):
    response = client.post("/restaurants", json={"name": name, "location": name, "table_count": 4})
    assert response.status_code == 201
    ids[name] = response.json()["id"]


@given(parsers.parse('the "{menu}" menu is also served at "{restaurant}"'))
def also_served(client, ids, menu, restaurant):
    _restaurant(client, ids, restaurant)
    assert client.post(f"/restaurants/{ids[restaurant]}/menus/{ids[menu]}").status_code == 204


@given(parsers.parse('the "{restaurant}" restaurant does not serve "{menu}"'))
def not_serving(client, ids, restaurant, menu):
    _restaurant(client, ids, restaurant)


@when(parsers.parse('I change "{item}" at the restaurants "{restaurants}" to "{name}" at "{price}" for Half'))
def change_at_several(client, ids, state, item, restaurants, name, price):
    state["response"] = client.put(
        f"/menu-items/{ids[item]}/restaurants",
        json={
            "restaurant_ids": [ids[r] for r in restaurants.split(", ")],
            "name": name, "category": "Starters", "prices": {"Half": price},
        },
    )


@when(parsers.parse('I add "{item}" to "{menu}" at every restaurant'))
def add_everywhere(client, ids, state, item, menu):
    state["response"] = client.post(
        f"/menus/{ids[menu]}/items",
        json={"name": item, "category": "Drinks", "prices": {"standard": "60.00"}},
    )
    assert state["response"].status_code == 201, state["response"].text
    ids[item] = state["response"].json()["id"]


@when(parsers.parse('I add "{item}" to "{menu}" only at "{restaurant}"'))
def add_only_at(client, ids, state, item, menu, restaurant):
    state["response"] = client.post(
        f"/menus/{ids[menu]}/items",
        json={"name": item, "category": "Drinks", "prices": {"standard": "60.00"}, "only_at": [ids[restaurant]]},
    )
    if state["response"].status_code == 201:
        ids[item] = state["response"].json()["id"]


@then(parsers.parse('"{restaurant}" lists "{item}"'))
def lists(client, ids, restaurant, item):
    assert ids[item] in {entry["id"] for entry in _listed(client, ids, restaurant)}


@then(parsers.parse('the "{menu}" menu has no "{item}"'))
def menu_lacks(client, ids, menu, item):
    names = [entry["name"] for entry in client.get(f"/menus/{ids[menu]}?include_discontinued=true").json()["items"]]
    assert item not in names


def _import(client, ids, state, row, scope):
    body = {"items": [row]}
    if scope == "the default menu only":
        body |= {"restaurant_ids": [], "update_default": True}
    elif scope == "nowhere":
        body |= {"restaurant_ids": [], "update_default": False}
    elif scope.startswith("the default menu and "):
        body |= {"restaurant_ids": [ids[scope.removeprefix("the default menu and ").strip('"')]], "update_default": True}
    elif scope != "every restaurant":
        body |= {"restaurant_ids": [ids[name] for name in scope.strip('"').split('", "')], "update_default": False}
    state["response"] = client.post(f"/menus/{ids['Lunch']}/items/batch", json=body)
    return state["response"]


@when(parsers.parse('I import "{item}" at "{price}" for {portion} for {scope}'))
def import_price(client, ids, state, item, price, portion, scope):
    prices = {"Half": "100.00", "Full": "180.00"} if portion != "Quarter" else {}
    response = _import(
        client, ids, state,
        {"id": ids[item], "name": item, "category": "Starters", "prices": prices | {portion: price}},
        scope,
    )
    assert response.status_code in (200, 422), response.text


@when(parsers.parse('I import a new "{item}" for {scope}'))
def import_new(client, ids, state, item, scope):
    response = _import(client, ids, state, {"name": item, "category": "Drinks", "prices": {"standard": "60.00"}}, scope)
    assert response.status_code == 200, response.text
    ids[item] = response.json()["items"][0]["id"]


@then(parsers.parse('the menu has "{item}" at "{price}" for Half'))
def menu_price(client, ids, item, price):
    (found,) = [entry for entry in client.get(f"/menus/{ids['Lunch']}").json()["items"] if entry["id"] == ids[item]]
    assert found["prices"]["Half"] == price


@when(parsers.parse('the menu renames "{item}" to "{name}" with "{restaurant}" at "{price}" for Half and "{other}" at the menu prices'))
def rename_with_restaurant_prices(client, ids, state, item, name, restaurant, price, other):
    state["response"] = client.patch(
        f"/menu-items/{ids[item]}",
        json={"name": name, "restaurant_prices": {str(ids[restaurant]): {"Half": price}, str(ids[other]): {}}},
    )


@when(parsers.parse('I add "{item}" to "{menu}" at every restaurant with "{restaurant}" at "{price}"'))
def add_with_restaurant_price(client, ids, item, menu, restaurant, price):
    response = client.post(
        f"/menus/{ids[menu]}/items",
        json={
            "name": item, "category": "Drinks", "prices": {"standard": "60.00"},
            "restaurant_prices": {str(ids[restaurant]): {"standard": price}},
        },
    )
    assert response.status_code == 201, response.text
    ids[item] = response.json()["id"]


@then(parsers.parse('"{restaurant}" sells "{item}" at "{price}"'))
def sells_at(client, ids, restaurant, item, price):
    assert _served(client, ids, restaurant, item)["prices"] == {"standard": price}


@when(parsers.parse('I add "{item}" to "{menu}" only at no restaurant'))
def add_to_default_only(client, ids, item, menu):
    response = client.post(
        f"/menus/{ids[menu]}/items",
        json={"name": item, "category": "Drinks", "prices": {"standard": "60.00"}, "only_at": []},
    )
    assert response.status_code == 201, response.text
    ids[item] = response.json()["id"]


@when(parsers.parse('I remove "{item}" from the default menu and the restaurants "{restaurants}"'))
def remove_from_default(client, ids, item, restaurants):
    response = client.put(
        f"/menu-items/{ids[item]}/restaurants/status",
        json={
            "restaurant_ids": [ids[name] for name in restaurants.split(", ") if name],
            "status": "discontinued",
            "in_default": False,
        },
    )
    assert response.status_code == 200, response.text


@given(parsers.parse('"{item}" was removed from the default menu only'))
@when(parsers.parse('I remove "{item}" from the default menu only'))
def removed_from_default(client, ids, item):
    remove_from_default(client, ids, item, "")


@when(parsers.parse('the menu puts "{item}" back on the default menu'))
def back_on_default(client, ids, item):
    response = client.patch(f"/menu-items/{ids[item]}", json={"in_default": True})
    assert response.status_code == 200, response.text


@then(parsers.parse('"{item}" is off the default menu'))
def off_default(client, ids, item):
    (found,) = [entry for entry in client.get(f"/menus/{ids['Lunch']}").json()["items"] if entry["id"] == ids[item]]
    assert found["in_default"] is False


@then(parsers.parse('a restaurant that gets the "{menu}" menu later has "{item}" as "{status}"'))
def later_restaurant(client, ids, menu, item, status):
    response = client.post("/restaurants", json={"name": "Later", "location": "Hill Road", "table_count": 2})
    assert response.status_code == 201, response.text
    ids["Later"] = response.json()["id"]
    assert client.post(f"/restaurants/{ids['Later']}/menus/{ids[menu]}").status_code == 204
    assert _served(client, ids, "Later", item, "?include_discontinued=true")["status"] == status


@then(parsers.parse('"{restaurant}" sells "{item}" with prices "{prices}"'))
def sells_with_prices(client, ids, restaurant, item, prices):
    expected = dict(entry.split(" ") for entry in prices.split(", "))
    assert _served(client, ids, restaurant, item)["prices"] == expected


@given(parsers.parse('"{item}" at "{restaurant}" also comes as Quarter at "{price}"'))
def restaurant_only_portion(client, ids, item, restaurant, price):
    response = _change(client, ids, restaurant, item, item, "Starters", {"Quarter": price})
    assert response.status_code == 200, response.text


@then(parsers.parse('a takeaway order for one "{item}" {portion} at "{restaurant}" is refused'))
def order_refused(client, ids, item, portion, restaurant):
    response = _order(client, ids, restaurant, item, portion)
    assert 400 <= response.status_code < 500, response.text
