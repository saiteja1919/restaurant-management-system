from contextlib import closing
from sqlite3 import connect

import pytest
from pytest_bdd import given, scenarios, then, when

from test_accounting_api import make_captain
from test_takeaway_order_api import assign_lunch_at_location, create_menu, create_sandwich, order_line

scenarios("sales_analytics.feature")

DATES = {"start_date": "2026-12-01", "end_date": "2026-12-31"}


@pytest.fixture
def locations(client):
    menu = create_menu(client, "Lunch")
    item = create_sandwich(client, menu, "100.00", "500.00")["id"]
    zero = client.post(f"/menus/{menu}/items", json={
        "name": "Lassi", "category": "Drinks", "prices": {"Glass": "40.00"},
    })
    assert zero.status_code == 201, zero.text
    return {
        "central": assign_lunch_at_location(client, "Central", menu, table_count=3),
        "riverside": assign_lunch_at_location(client, "Riverside", menu, table_count=3),
        "item": item,
    }


def dated_bill(client, locations, *, branch="central", table=None, transfer=None, quantity=1,
               time="2026-12-08 07:30:00", contact=None, removed=False):
    url = f"/restaurants/{locations[branch]}"
    if table:
        url += f"/tables/{table}"
    lines = [order_line(locations["item"], "Full", quantity)]
    if removed:
        lines.append(order_line(locations["item"], "Half", 5))
    response = client.post(f"{url}/orders", json={"items": lines, **(contact or {})})
    assert response.status_code == 201, response.text
    order = response.json()
    order_id = order["id"]
    if transfer:
        assert client.patch(f"/orders/{order_id}/table", json={"table_number": transfer}).status_code == 204
    if removed:
        line_id = order["items"][-1]["id"]
        assert client.post(f"/orders/{order_id}/items/{line_id}/remove", json={"comment": "Mistake"}).status_code == 204
    checkout = client.post(f"/orders/{order_id}/checkout", json={"order_total": f"{quantity * 500}.00"})
    assert checkout.status_code == 200, checkout.text
    with closing(connect("restaurants.sqlite3")) as connection, connection:
        connection.execute("UPDATE orders SET created_at = ? WHERE id = ?", (time or "2026-12-08 07:30:00", order_id))
        connection.execute("UPDATE order_bills SET checked_out_at = ? WHERE order_id = ?", (time, order_id))
    return order_id


def report(client, **params):
    response = client.get("/sales-analytics", params={**DATES, **params})
    assert response.status_code == 200, response.text
    return response.json()


@given("two finalized bills for 1000 and 500 rupees with one split payment")
def split_and_unpaid(client, locations):
    order_id = dated_bill(client, locations, quantity=2)
    response = client.post(f"/orders/{order_id}/payments", json={"payments": [
        {"method": "cash", "amount": "300.00"}, {"method": "upi", "amount": "700.00"},
    ]})
    assert response.status_code == 200, response.text
    dated_bill(client, locations, branch="riverside")


@when("the admin reads the sales report", target_fixture="sales")
def sales_report(client):
    return report(client)


@then("sales are 1500 rupees with 1000 collected and 500 outstanding")
def sales_totals(sales):
    assert (sales["billed"], sales["collected"], sales["outstanding"]) == ("1500.00", "1000.00", "500.00")


@then("two bills average 750 rupees with 300 Cash and 700 UPI collected")
def split_totals(client, sales):
    assert sales["bills"] == 2
    assert sales["average_bill"] == "750.00"
    expected = {"cash": "300.00", "upi": "700.00", "card": "0.00"}
    assert sales["payments"] == expected
    accounting = client.get("/accounting", params={
        "checked_out_from": "2026-11-30T18:30:00Z", "checked_out_before": "2026-12-31T18:30:00Z",
    })
    assert accounting.json()["totals_by_method"] == expected


@given("finalized dine-in bills at two restaurants with a transferred order")
def table_bills(client, locations):
    dated_bill(client, locations, table=1, transfer=2)
    dated_bill(client, locations, branch="riverside", table=2)


@when("the admin filters analytics to the restaurant with the transferred order", target_fixture="sales")
def branch_report(client, locations):
    return report(client, restaurant_id=locations["central"])


@then("only that restaurant contributes and the transferred order counts on its final table")
def final_table(client, locations, sales):
    assert sales["billed"] == "500.00"
    assert sales["tables"] == [{
        "restaurant_id": locations["central"], "restaurant": "Paneer House", "location": "Central", "number": 2, "name": "Table 2", "bills": 1,
    }]
    assert len(report(client)["tables"]) == 2
    assert len(sales["zero_sales_items"]) == 1


@given("a bill checked out shortly after midnight in India")
def midnight_bill(client, locations):
    dated_bill(client, locations, time="2026-12-06 18:35:00")


@when("the admin requests the surrounding three days", target_fixture="sales")
def three_days(client):
    return report(client, start_date="2026-12-06", end_date="2026-12-08")


@then("the bill appears on its Indian checkout date between two zero-sales days")
def buckets(client, sales):
    assert sales["trend"] == [
        {"start": "2026-12-06", "billed": "0.00", "bills": 0},
        {"start": "2026-12-07", "billed": "500.00", "bills": 1},
        {"start": "2026-12-08", "billed": "0.00", "bills": 0},
    ]
    assert sales["hourly_orders"][0] == 1
    assert report(client, start_date="2026-12-06", end_date="2026-12-08", group_by="week")["trend"] == [
        {"start": "2026-11-30", "billed": "0.00", "bills": 0},
        {"start": "2026-12-07", "billed": "500.00", "bills": 1},
    ]
    assert report(client, start_date="2026-11-25", group_by="month")["trend"][-1]["bills"] == 1


@given("repeat phone customers, anonymous customers and removed order items")
def customer_bills(client, locations):
    dated_bill(client, locations, removed=True, contact={"customer_phone": "+91 98765-43210", "customer_name": "Uma"})
    dated_bill(client, locations, branch="riverside", contact={"customer_phone": "9876543210", "customer_name": "Uma"})
    dated_bill(client, locations, contact={"customer_name": "Uma"})
    response = client.post(f"/restaurants/{locations['central']}/orders", json={"items": [order_line(locations["item"])]})
    assert response.status_code == 201


@then("customer visits and spend use the normalized phone and exclude anonymous customers")
def customer_totals(sales):
    assert sales["bills"] == 3
    assert sales["customers"] == {
        "identified_bills": 2, "repeat_customers": 1,
        "customers": [{"name": "Uma", "contact": "•••• 3210", "visits": 2, "billed": "1000.00"}],
    }


@then("item rankings count saved prices once and exclude removed lines")
def item_totals(sales):
    for key in ("top_items", "slow_items"):
        item, = sales[key]
        assert (item["units"], item["sales"]) == (3, "1500.00")
    assert [item["name"] for item in sales["zero_sales_items"]] == ["Lassi"]


@when("analytics is requested by a captain and by an admin for dates without sales", target_fixture="access")
def access_responses(client, locations, sign_in):
    captain, _ = make_captain(client, sign_in, "captain", locations["central"])
    forbidden = captain.get("/sales-analytics", params=DATES)
    empty = report(client, start_date="2026-10-01", end_date="2026-10-01")
    return forbidden, empty


@then("the captain is denied and the admin gets zero totals")
def empty_totals(access):
    forbidden, empty = access
    assert forbidden.status_code == 403
    assert empty["billed"] == empty["average_bill"] == "0.00"
    assert empty["bills"] == 0


@given("a finalized bill without a checkout date")
def legacy_bill(client, locations):
    dated_bill(client, locations, time=None)


@then("the legacy bill is flagged and omitted from sales")
def undated(sales):
    assert sales["undated_bills"] == 1
    assert sales["bills"] == 0


def test_invalid_range_and_unknown_restaurant(client):
    assert client.get("/sales-analytics", params={**DATES, "end_date": "2026-11-30"}).status_code == 422
    assert client.get("/sales-analytics", params={**DATES, "start_date": "2020-01-01"}).status_code == 422
    assert client.get("/sales-analytics", params={**DATES, "restaurant_id": 42}).status_code == 404


def test_billed_amount_includes_charges_and_zero_value_bills(client, locations):
    for code, discount, charges, due in [
        ("HALF", "250.00", {"packaging_charge": "10.00", "delivery_charge": "15.00"}, "275.00"),
        ("FREE", "500.00", {}, "0.00"),
    ]:
        assert client.post("/promo-codes", json={"code": code, "discount": discount}).status_code == 201
        response = client.post(f"/restaurants/{locations['central']}/orders",
                               json={"items": [order_line(locations["item"], "Full", 1)]})
        assert response.status_code == 201
        order_id = response.json()["id"]
        assert client.put(f"/orders/{order_id}/promo-code", json={"code": code}).status_code == 200
        assert client.put(f"/orders/{order_id}/charges", json=charges).status_code == 200
        assert client.post(f"/orders/{order_id}/checkout",
                           json={"order_total": "500.00", "amount_due": due}).status_code == 200
        with closing(connect("restaurants.sqlite3")) as connection, connection:
            connection.execute("UPDATE order_bills SET checked_out_at = '2026-12-08 07:30:00' WHERE order_id = ?", (order_id,))

    sales = report(client)
    assert (sales["billed"], sales["outstanding"], sales["average_bill"], sales["bills"]) == ("275.00", "275.00", "137.50", 2)
    assert sales["top_items"][0]["sales"] == "1000.00"


def test_item_revenue_can_exceed_a_single_bills_integer_limit(client, locations):
    from database import SQLITE_INTEGER_MAX
    from money import format_rupees

    for branch in ("central", "riverside"):
        order_id = dated_bill(client, locations, branch=branch)
        with closing(connect("restaurants.sqlite3")) as connection, connection:
            connection.execute("UPDATE order_items SET unit_price_paise = ? WHERE order_id = ?", (SQLITE_INTEGER_MAX, order_id))
            amount = format_rupees(SQLITE_INTEGER_MAX)
            connection.execute("UPDATE order_bills SET total = ?, amount_due = ? WHERE order_id = ?", (amount, amount, order_id))

    amount = format_rupees(2 * SQLITE_INTEGER_MAX)
    sales = report(client)
    assert sales["billed"] == sales["top_items"][0]["sales"] == amount
