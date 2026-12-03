from contextlib import closing
from sqlite3 import connect

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def saved_database(tmp_path):
    uri = (tmp_path / "restaurants.sqlite3").as_uri() + "?mode=ro"
    with closing(connect(uri, uri=True)) as connection:
        yield connection
