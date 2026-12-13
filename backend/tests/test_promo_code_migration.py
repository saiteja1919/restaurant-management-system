from fastapi.testclient import TestClient

from database import create_database_engine
from main import app


def test_existing_flat_promo_survives_repeated_startup_migration(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = create_database_engine("sqlite:///restaurants.sqlite3")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE promo_codes (code VARCHAR PRIMARY KEY, discount_paise BIGINT NOT NULL)")
            connection.exec_driver_sql("INSERT INTO promo_codes VALUES ('SAVE50', 5000)")

        for _ in range(2):
            with TestClient(app), engine.connect() as connection:
                assert connection.exec_driver_sql(
                    "SELECT code, discount_paise, percentage, minimum_bill_paise, restaurant_id, description FROM promo_codes"
                ).all() == [("SAVE50", 5000, None, 0, None, None)]
    finally:
        engine.dispose()
