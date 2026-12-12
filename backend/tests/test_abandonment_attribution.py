from datetime import UTC, datetime

from test_checkout_attribution import open_order, restaurant_menu


def test_abandonment_records_user_and_time_and_preserves_them_on_retry(client, restaurant_menu, saved_database):
    order = open_order(client, restaurant_menu)
    started = datetime.now(UTC)
    response = client.post(f"/orders/{order['id']}/abandon", json={"reason": "Customer left"})
    assert response.status_code == 204
    row = saved_database.execute(
        "SELECT abandoned_by_user_id, abandoned_at FROM orders WHERE id = ?", (order["id"],)
    ).fetchone()
    assert row[0] == client.get("/auth/me").json()["id"]
    assert started <= datetime.fromisoformat(row[1]).replace(tzinfo=UTC) <= datetime.now(UTC)
    billing = client.get(f"/orders/{order['id']}/billing").json()
    assert billing["abandoned_by"] == "Asha"
    assert datetime.fromisoformat(billing["abandoned_at"]) == datetime.fromisoformat(row[1]).replace(tzinfo=UTC)
    assert client.post(f"/orders/{order['id']}/abandon", json={"reason": "Changed"}).status_code == 409
    assert saved_database.execute(
        "SELECT abandoned_by_user_id, abandoned_at, abandonment_reason FROM orders WHERE id = ?", (order["id"],)
    ).fetchone() == (*row, "Customer left")
