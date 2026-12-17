import runpy
from pathlib import Path

from fastapi.testclient import TestClient
from pytest_bdd import given, scenarios, then, when

import create_admin
import main
from conftest import PASSWORD
from users import Role, UserInput

scenarios("deployment.feature")

FRONTEND_ORIGIN = "https://restaurant-test.onrender.com"
ADMIN = {"username": "pilot-admin", "password": PASSWORD}


@given("the API allows the hosted frontend origin", target_fixture="hosted_api")
def hosted_api(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FRONTEND_ORIGIN", FRONTEND_ORIGIN + "/")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = runpy.run_path(main.__file__)["app"]
    with TestClient(app) as client:
        yield client


@when("the frontend checks whether it can send an authenticated request", target_fixture="preflight")
def preflight(hosted_api):
    return hosted_api.options("/auth/me", headers={
        "Origin": FRONTEND_ORIGIN,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    })


@then("the API allows the preflight request before sign-in")
def preflight_allowed(preflight):
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert "authorization" in preflight.headers["access-control-allow-headers"].lower()


@then("the hosted frontend can sign in and read its profile")
def cross_origin_login(hosted_api):
    hosted_api.app_state["user_repository"].create_user(UserInput(name="Pilot Admin", role=Role.ADMIN, **ADMIN))
    origin = {"Origin": FRONTEND_ORIGIN}
    login = hosted_api.post("/auth/login", json=ADMIN, headers=origin)
    assert login.status_code == 200
    assert login.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    token = login.json()["access_token"]
    profile = hosted_api.get("/auth/me", headers={**origin, "Authorization": f"Bearer {token}"})
    assert profile.status_code == 200
    assert profile.json()["username"] == ADMIN["username"]
    assert profile.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert hosted_api.get("/auth/me", headers=origin).status_code == 401


@then("another origin receives no cross-origin access")
def unlisted_origin_denied(hosted_api):
    response = hosted_api.options("/auth/me", headers={
        "Origin": "https://another-site.example",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    })
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@given("an empty database is configured in the environment", target_fixture="configured_database")
def configured_database(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///pilot.sqlite3")
    return tmp_path / "pilot.sqlite3"


@when("I create the first administrator from the command line")
def bootstrap_admin(monkeypatch):
    replies = iter(("Pilot Admin", ADMIN["username"]))
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    monkeypatch.setattr(create_admin, "getpass", lambda _: PASSWORD)
    create_admin.main()


@then("the administrator is saved in the configured database and can sign in")
def configured_database_used(configured_database):
    assert configured_database.is_file()
    with TestClient(main.app) as client:
        assert client.post("/auth/login", json=ADMIN).status_code == 200
    assert not Path("restaurants.sqlite3").exists()
