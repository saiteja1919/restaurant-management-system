from database import create_database_engine
from orders import migrate_order_invoice_numbers


def test_legacy_orders_keep_their_ids_and_continue_each_location_sequence(tmp_path):
    engine = create_database_engine(f"sqlite:///{tmp_path / 'legacy.sqlite3'}")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE restaurants (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE promo_codes (code VARCHAR PRIMARY KEY)")
            connection.exec_driver_sql(
                """
                CREATE TABLE orders (
                    id INTEGER PRIMARY KEY,
                    restaurant_id INTEGER NOT NULL REFERENCES restaurants(id),
                    type VARCHAR NOT NULL,
                    status VARCHAR NOT NULL,
                    pickup_number BIGINT,
                    table_number BIGINT,
                    customer_name VARCHAR,
                    customer_phone VARCHAR,
                    customer_email VARCHAR,
                    promo_code VARCHAR REFERENCES promo_codes(code),
                    abandonment_reason VARCHAR,
                    created_at DATETIME NOT NULL,
                    UNIQUE (restaurant_id, pickup_number)
                )
                """
            )
            connection.exec_driver_sql(
                "CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id))"
            )
            connection.exec_driver_sql("CREATE TABLE restaurant_pickup_counters (restaurant_id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("INSERT INTO restaurants VALUES (1), (2)")
            connection.exec_driver_sql(
                """
                INSERT INTO orders (id, restaurant_id, type, status, pickup_number, table_number, created_at)
                VALUES (10, 1, 'dine_in', 'in_progress', NULL, 1, '2026-12-11 12:00:00'),
                       (11, 1, 'takeaway', 'checked_out', 1, NULL, '2026-12-11 12:00:00'),
                       (12, 2, 'takeaway', 'in_progress', 1, NULL, '2026-12-11 12:01:00')
                """
            )
            connection.exec_driver_sql("INSERT INTO order_items VALUES (20, 11)")

        migrate_order_invoice_numbers(engine)
        migrate_order_invoice_numbers(engine)

        with engine.connect() as connection:
            assert connection.exec_driver_sql(
                "SELECT id, invoice_number, table_number FROM orders ORDER BY id"
            ).all() == [(10, 1, 1), (11, 2, None), (12, 1, None)]
            assert connection.exec_driver_sql(
                "SELECT restaurant_id, last_invoice_number FROM restaurant_invoice_counters ORDER BY restaurant_id"
            ).all() == [(1, 2), (2, 1)]
            assert connection.exec_driver_sql("SELECT * FROM order_items").all() == [(20, 11)]
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").first() is None
    finally:
        engine.dispose()
