import base64
import json
import re
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from conftest import PASSWORD
from main import app

scenarios("access.feature")

CAPTAIN = {"name": "Ravi", "username": "ravi", "password": PASSWORD, "role": "captain"}


@pytest.fixture
def ids():
    """IDs of restaurants, menus and users by name."""
    return {"asha": 1}


@pytest.fixture
def sessions():
    return {}


@pytest.fixture
def as_user(sign_in, sessions):
    def _as_user(username):
        if username not in sessions:
            sessions[username] = sign_in(username)
        return sessions[username]

    return _as_user


@when(parsers.parse('"{username}" signs in with the right password'), target_fixture="login")
def log_in(anonymous, username):
    return anonymous.post("/auth/login", json={"username": username, "password": PASSWORD})


@when(parsers.parse('"{username}" signs in with the password "{password}"'), target_fixture="login")
def log_in_with(anonymous, username, password):
    return anonymous.post("/auth/login", json={"username": username, "password": password})


@then(parsers.parse('the sign-in returns a token for "{username}"'))
def verify_login(anonymous, login, username):
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = anonymous.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["username"] == username
    assert "password" not in me.text


@then("the sign-in is refused")
def verify_refused_login(login):
    assert login.status_code == 401
    assert login.json()["detail"] == "Wrong username or password"


@when(parsers.parse("I list restaurants with {token}"), target_fixture="listing")
def list_with_token(anonymous, token):
    secret = anonymous.app_state["jwt_secret"]
    claims = {"sub": "1", "ver": 0, "exp": datetime.now(UTC) + timedelta(hours=1)}
    expired = {**claims, "exp": datetime.now(UTC) - timedelta(seconds=1)}
    # The same claims with the right key do work, so the cases below fail for the stated reason.
    valid = jwt.encode(claims, secret, "HS256")
    assert anonymous.get("/restaurants", headers={"Authorization": f"Bearer {valid}"}).status_code == 200
    headers = {
        "no token": {},
        "a malformed token": {"Authorization": "Bearer nonsense"},
        "an expired token": {"Authorization": f"Bearer {jwt.encode(expired, secret, 'HS256')}"},
        "a token signed with another key": {
            "Authorization": f"Bearer {jwt.encode(claims, 'x' * 64, 'HS256')}"
        },
        "an unsigned token": {"Authorization": f"Bearer {jwt.encode(claims, None, 'none')}"},
    }[token]
    return anonymous.get("/restaurants", headers=headers)


@then("the API asks me to sign in")
def verify_unauthorized(listing):
    assert listing.status_code == 401
    assert listing.headers["WWW-Authenticate"] == "Bearer"


@given(parsers.parse('the restaurants "{names}"'))
def add_restaurants(client, ids, names):
    for name in names.split(", "):
        details = {"name": name, "location": "Central", "table_count": 4}
        ids[name] = client.post("/restaurants", json=details).json()["id"]


@given(parsers.parse('the captain "{username}" is allocated "{restaurant}"'))
def add_captain(client, ids, username, restaurant):
    details = {**CAPTAIN, "username": username, "restaurant_ids": [ids[restaurant]]}
    response = client.post("/users", json=details)
    assert response.status_code == 201
    ids[username] = response.json()["id"]


@given(parsers.parse('"{username}" is signed in'))
def already_signed_in(as_user, username):
    as_user(username)


@given(parsers.parse('the menu "{menu}" is served at "{restaurant}"'))
def serve_menu(client, ids, menu, restaurant):
    ids[menu] = client.post("/menus", json={"name": menu}).json()["id"]
    assert client.post(f"/restaurants/{ids[restaurant]}/menus/{ids[menu]}").status_code == 204


@when(parsers.parse('the admin allocates "{restaurant}" to "{username}"'))
def allocate(client, ids, restaurant, username):
    changes = {"restaurant_ids": [ids[restaurant]]}
    assert client.patch(f"/users/{ids[username]}", json=changes).status_code == 200


@when(parsers.parse('the admin replaces "{username}"\'s allocation with "{restaurant}"'))
def replace_allocation(client, ids, restaurant, username):
    changes = {"restaurant_ids": [ids[restaurant]]}
    assert client.patch(f"/users/{ids[username]}", json=changes).status_code == 200


@when(parsers.parse('the admin adds "{restaurant}" to "{username}"\'s allocation'))
def add_allocation(client, ids, restaurant, username):
    current = next(user for user in client.get("/users").json() if user["username"] == username)
    changes = {"restaurant_ids": [*current["restaurant_ids"], ids[restaurant]]}
    assert client.patch(f"/users/{ids[username]}", json=changes).status_code == 200


@when(parsers.parse('the admin changes "{username}" with {changes}'), target_fixture="change")
def change_user(client, ids, username, changes):
    return client.patch(f"/users/{ids[username]}", json=json.loads(changes))


@when(parsers.parse("the admin creates a user with {details}"), target_fixture="change")
def create_invalid_user(client, details):
    return client.post("/users", json={**CAPTAIN, **json.loads(details)})


@then(parsers.parse("the change is refused with status {status:d}"))
def verify_refused_change(client, change, status):
    assert change.status_code == status
    assert [u["username"] for u in client.get("/users").json()] == ["asha"]
    assert client.get("/auth/me").json()["role"] == "admin"


@then(parsers.parse('"{username}" sees the restaurants "{names}"'))
def verify_visible(as_user, username, names):
    response = as_user(username).get("/restaurants")
    assert [r["name"] for r in response.json()] == names.split(", ")


@then(parsers.parse('"{username}" cannot open "{restaurant}"'))
def verify_hidden_restaurant(as_user, ids, username, restaurant):
    captain, path = as_user(username), f"/restaurants/{ids[restaurant]}"
    for suffix in ("", "/menus"):
        assert captain.get(path + suffix).status_code == 404


@then(parsers.parse('"{username}" can open the menu "{menu}"'))
def verify_open_menu(as_user, ids, username, menu):
    assert as_user(username).get(f"/menus/{ids[menu]}").status_code == 200


@then(parsers.parse('"{username}" cannot open the menu "{menu}"'))
def verify_hidden_menu(as_user, ids, username, menu):
    assert as_user(username).get(f"/menus/{ids[menu]}").status_code == 404


@then(parsers.parse('the token of "{username}" no longer works'))
def verify_revoked(as_user, username):
    assert as_user(username).get("/restaurants").status_code == 401


# What a captain may call. Any route added later must be listed here or be admin-only.
CAPTAIN_ROUTES = {
    ("get", "/auth/me"),
    ("get", "/attendance"),
    ("get", "/attendance/report"),
    ("get", "/attendance/report.pdf"),
    ("get", "/expense-reports"),
    ("post", "/expense-reports"),
    ("get", "/orders"),
    ("get", "/restaurants"),
    ("get", "/restaurants/{restaurant_id}"),
    ("get", "/restaurants/{restaurant_id}/menus"),
    ("get", "/menus/{menu_id}"),
}

CAPTAIN_SCOPED_ROUTES = {
    ("get", "/expense-reports/{report_id}"),
    ("put", "/expense-reports/{report_id}"),
    ("get", "/expense-reports/{report_id}/receipt"),
    ("put", "/expense-reports/{report_id}/receipt"),
    ("delete", "/expense-reports/{report_id}/receipt"),
    ("get", "/restaurants/{restaurant_id}/attendance"),
    ("get", "/restaurants/{restaurant_id}/attendance/report"),
    ("get", "/restaurants/{restaurant_id}/attendance/report.pdf"),
    ("post", "/restaurants/{restaurant_id}/attendance/{member_id}/punches"),
    ("get", "/restaurants/{restaurant_id}/tables"),
    ("post", "/restaurants/{restaurant_id}/orders"),
    ("get", "/restaurants/{restaurant_id}/orders"),
    ("get", "/restaurants/{restaurant_id}/orders/{invoice_number}"),
    ("post", "/restaurants/{restaurant_id}/tables/{table_number}/orders"),
    ("get", "/restaurants/{restaurant_id}/tables/{table_number}/orders/current"),
    ("get", "/restaurants/{restaurant_id}/tables/orders/current"),
    ("get", "/restaurants/{restaurant_id}/menu-items"),
    ("put", "/restaurants/{restaurant_id}/menu-items/{item_id}/status"),
    ("get", "/orders/{order_id}"),
    ("get", "/orders/{order_id}/billing"),
    ("get", "/orders/{order_id}/promo-codes"),
    ("get", "/orders/{order_id}/menu-item-names"),
    ("post", "/orders/{order_id}/items"),
    ("post", "/orders/{order_id}/items/batch"),
    ("post", "/orders/{order_id}/items/{line_id}/remove"),
    ("post", "/orders/{order_id}/abandon"),
    ("patch", "/orders/{order_id}"),
    ("patch", "/orders/{order_id}/table"),
    ("patch", "/orders/{order_id}/items/{line_id}"),
    ("post", "/orders/{order_id}/checkout"),
    ("put", "/orders/{order_id}/promo-code"),
    ("put", "/orders/{order_id}/charges"),
    ("post", "/orders/{order_id}/payment"),
    ("post", "/orders/{order_id}/payments"),
    ("patch", "/orders/{order_id}/payments/upi-reference"),
    ("post", "/orders/{order_id}/payments/upi-reference-requests"),
}


def test_every_route_needs_a_token_and_captains_only_reach_their_own(client, anonymous, sign_in):
    assert client.post("/users", json=CAPTAIN).status_code == 201
    captain = sign_in("ravi")
    routes = {
        (method, path) for path, methods in app.openapi()["paths"].items() for method in methods
    } - {("post", "/auth/login")}
    assert CAPTAIN_ROUTES < routes

    for method, path in routes:
        url = re.sub(r"\{[^}]+\}", "1", path)
        body = {} if method == "get" else {"json": {}}
        if (method, path) == ("put", "/expense-reports/{report_id}"):
            body = {"json": {"restaurant_id": 1, "label": "Supplies", "amount": "25.00", "incurred_by": "Ravi", "spend_method": "cash"}}
        elif (method, path) == ("put", "/expense-reports/{report_id}/receipt"):
            photo = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xfftest\xff\xd9").decode()
            body = {"json": {"receipt_photo": photo}}
        assert anonymous.request(method, url, **body).status_code == 401, (method, path)
        if (method, path) in CAPTAIN_SCOPED_ROUTES:
            assert captain.request(method, url, **body).status_code == 404, (method, path)
        elif (method, path) not in CAPTAIN_ROUTES:
            assert captain.request(method, url, **body).status_code == 403, (method, path)
