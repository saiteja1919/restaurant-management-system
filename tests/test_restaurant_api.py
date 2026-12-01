import json

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from main import app


scenarios("restaurant_setup.feature")

RESTAURANT_DETAILS = {"name": "Riverside", "location": "Central", "table_count": 12}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as test_client:
        yield test_client


def submit_registration(client, details):
    return client.post("/restaurants", json=details), details


@when(
    parsers.parse("I register a restaurant with {table_count:d} tables"),
    target_fixture="registration",
)
def register_restaurant(client, table_count):
    return submit_registration(client, {**RESTAURANT_DETAILS, "table_count": table_count})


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
