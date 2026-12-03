import pytest
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("menu_assignment.feature")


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
