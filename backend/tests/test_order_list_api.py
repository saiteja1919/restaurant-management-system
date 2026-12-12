from conftest import PASSWORD
from test_takeaway_order_api import assign_lunch_at_location, create_menu, create_sandwich, order_line, register_promo_code


def test_list_orders_filters_and_pages_within_the_captains_location(client, sign_in):
    menu_id = create_menu(client, "Lunch")
    item = create_sandwich(client, menu_id, "99.50", "175.00")
    central = assign_lunch_at_location(client, "Central", menu_id, table_count=1)
    riverside = assign_lunch_at_location(client, "Riverside", menu_id)
    response = client.post(
        "/users",
        json={
            "name": "Ravi",
            "username": "ravi",
            "password": PASSWORD,
            "role": "captain",
            "restaurant_ids": [central],
        },
    )
    assert response.status_code == 201, response.text
    captain = sign_in("ravi")
    central_orders = f"/restaurants/{central}/orders"
    riverside_orders = f"/restaurants/{riverside}/orders"
    payload = {"items": [order_line(item["id"])], "customer_name": "Anjali Rao"}

    dine_in = captain.post(f"/restaurants/{central}/tables/1/orders", json=payload)
    takeaway = captain.post(central_orders, json=payload)
    assert dine_in.status_code == takeaway.status_code == 201
    assert client.post(riverside_orders, json=payload).status_code == 201

    checkout = captain.post(f"/orders/{dine_in.json()['id']}/checkout", json={"order_total": "199.00"})
    assert checkout.status_code == 200, checkout.text
    payment = captain.post(f"/orders/{dine_in.json()['id']}/payment", json={"method": "cash", "amount": "199.00"})
    assert payment.status_code == 200, payment.text

    first = captain.get(central_orders, params={"limit": 1})
    second = captain.get(central_orders, params={"limit": 1, "page": 2})
    assert first.status_code == second.status_code == 200
    assert first.json()["has_more"] is True
    assert second.json()["has_more"] is False
    assert first.json()["orders"][0]["id"] == takeaway.json()["id"]
    assert first.json()["orders"][0]["settled"] is False
    assert second.json()["orders"][0]["id"] == dine_in.json()["id"]
    assert second.json()["orders"][0]["settled"] is True

    for order_type, expected in [("takeaway", takeaway), ("dine_in", dine_in)]:
        filtered = captain.get(central_orders, params={"order_type": order_type})
        assert filtered.status_code == 200, filtered.text
        (order,) = filtered.json()["orders"]
        assert order["id"] == expected.json()["id"]
        assert order["restaurant_id"] == central
        assert order["invoice_number"] == expected.json()["invoice_number"]

    assert captain.get(riverside_orders).status_code == 404
    assert captain.get(central_orders, params={"order_type": "delivery"}).status_code == 422

    abandoned = captain.post(central_orders, json=payload)
    assert abandoned.status_code == 201, abandoned.text
    abandoned_id = abandoned.json()["id"]
    response = captain.post(f"/orders/{abandoned_id}/abandon", json={"reason": "Customer left"})
    assert response.status_code == 204, response.text

    for order_status, order_type, expected in [
        ("abandoned", "takeaway", abandoned),
        ("in_progress", "takeaway", takeaway),
        ("checked_out", "dine_in", dine_in),
    ]:
        response = captain.get(central_orders, params={"order_status": order_status, "order_type": order_type, "limit": 1})
        assert response.status_code == 200, response.text
        (order,) = response.json()["orders"]
        assert order["id"] == expected.json()["id"]
        assert order["status"] == order_status
        assert response.json()["has_more"] is False

    no_match = captain.get(central_orders, params={"order_type": "dine_in", "order_status": "abandoned"})
    assert no_match.json() == {"orders": [], "has_more": False}
    assert captain.get(central_orders, params={"order_status": "unknown"}).status_code == 422

    pending = captain.post(central_orders, json=payload)
    assert pending.status_code == 201, pending.text
    pending_id = pending.json()["id"]
    assert captain.post(f"/orders/{pending_id}/checkout", json={"order_total": "199.00"}).status_code == 200

    register_promo_code(client, "FREE", "199.00")
    zero_balance = captain.post(central_orders, json=payload)
    assert zero_balance.status_code == 201, zero_balance.text
    zero_balance_id = zero_balance.json()["id"]
    assert captain.put(f"/orders/{zero_balance_id}/promo-code", json={"code": "FREE"}).status_code == 200
    assert captain.post(
        f"/orders/{zero_balance_id}/checkout", json={"order_total": "199.00", "amount_due": "0.00"}
    ).status_code == 200

    for order_status, expected_ids in [
        ("settled", [zero_balance_id, dine_in.json()["id"]]),
        ("awaiting_payment", [pending_id]),
        ("checked_out", [zero_balance_id, pending_id, dine_in.json()["id"]]),
    ]:
        response = captain.get(central_orders, params={"order_status": order_status})
        assert response.status_code == 200, response.text
        assert [order["id"] for order in response.json()["orders"]] == expected_ids


def test_combined_order_list_uses_one_page_across_allocated_locations(client, sign_in):
    menu_id = create_menu(client, "Lunch")
    item = create_sandwich(client, menu_id, "99.50", "175.00")
    central = assign_lunch_at_location(client, "Central", menu_id, table_count=1)
    riverside = assign_lunch_at_location(client, "Riverside", menu_id)
    uptown = assign_lunch_at_location(client, "Uptown", menu_id)
    response = client.post(
        "/users",
        json={
            "name": "Ravi",
            "username": "ravi",
            "password": PASSWORD,
            "role": "captain",
            "restaurant_ids": [central, riverside],
        },
    )
    assert response.status_code == 201, response.text
    captain = sign_in("ravi")
    payload = {"items": [order_line(item["id"])]}
    paths = [
        f"/restaurants/{central}/tables/1/orders",
        f"/restaurants/{central}/orders",
        f"/restaurants/{riverside}/orders",
        f"/restaurants/{uptown}/orders",
    ]
    for path in paths:
        created = client.post(path, json=payload)
        assert created.status_code == 201, created.text

    response = captain.get("/orders", params={"limit": 2, "order_type": "takeaway", "order_status": "in_progress"})
    assert response.status_code == 200, response.text
    assert response.json()["has_more"] is False
    assert [(order["restaurant_id"], order["invoice_number"]) for order in response.json()["orders"]] == [
        (riverside, 1),
        (central, 2),
    ]
    page = captain.get("/orders", params={"limit": 2, "page": 2}).json()
    assert [(order["restaurant_id"], order["invoice_number"]) for order in page["orders"]] == [(central, 1)]
    assert page["has_more"] is False
    assert [order["restaurant_id"] for order in client.get("/orders").json()["orders"]] == [uptown, riverside, central, central]
