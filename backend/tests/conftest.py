from contextlib import closing
from sqlite3 import connect

import pytest
from fastapi.testclient import TestClient

from main import app
from users import Role, UserInput

PASSWORD = "correct-horse"


@pytest.fixture(autouse=True)
def isolate_database_environment(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)


@pytest.fixture
def anonymous(tmp_path, monkeypatch):
    """The running API without a token."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with TestClient(app) as test_client:
        test_client.app_state["user_repository"].create_user(
            UserInput(name="Asha", username="asha", password=PASSWORD, role=Role.ADMIN)
        )
        yield test_client


@pytest.fixture
def sign_in(anonymous):
    """Return a client that sends the given user's token with every request."""

    def _sign_in(username, password=PASSWORD):
        response = anonymous.post("/auth/login", json={"username": username, "password": password})
        assert response.status_code == 200, response.text
        signed_in = TestClient(app)
        signed_in.app_state.update(anonymous.app_state)
        signed_in.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        return signed_in

    return _sign_in


@pytest.fixture
def client(sign_in):
    """Signed in as an admin."""
    return sign_in("asha")


@pytest.fixture
def saved_database(tmp_path):
    uri = (tmp_path / "restaurants.sqlite3").as_uri() + "?mode=ro"
    with closing(connect(uri, uri=True)) as connection:
        yield connection
