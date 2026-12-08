import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from pytest_bdd import given, parsers, scenarios, step, then, when

from conftest import PASSWORD

scenarios("billing.feature")


class Service:
    """State shared by the steps of one scenario."""

    def __init__(self, admin):
        self.admin = admin
        self.items = {}
        self.captain = None
        self.response = None
        self.bill = None

    def keep(self, response):
        self.response = response
        if response.status_code == 200:
            self.bill = response.json()


def add_menu_item(admin, menu_id, name, prices):
    item = {"name": name, "category": "Food", "prices": prices}
    return admin.post(f"/menus/{menu_id}/items", json=item).json()["id"]


@pytest.fixture
def service(client):
    return Service(client)


@given(parsers.parse('a restaurant with 4 tables serving "{a}" at {a_prices} and "{b}" at {b_prices}'))
def open_restaurant(service, a, a_prices, b, b_prices):
    admin = service.admin
    details = {"name": "Riverside", "location": "Central", "table_count": 4}
    assert admin.post("/restaurants", json=details).json()["id"] == 1
    served, other = (admin.post("/menus", json={"name": n}).json()["id"] for n in ("Served", "Other"))
    assert admin.post(f"/restaurants/1/menus/{served}").status_code == 204
    service.items[a] = add_menu_item(admin, served, a, json.loads(a_prices))
    service.items[b] = add_menu_item(admin, served, b, json.loads(b_prices))
    service.items["Secret"] = add_menu_item(admin, other, "Secret", {"standard": "1.00"})


@given(parsers.parse('the captain "{username}" works there'))
def add_captain(service, sign_in, username):
    user = {"name": "Ravi", "username": username, "password": PASSWORD, "role": "captain"}
    assert service.admin.post("/users", json={**user, "restaurant_ids": [1]}).status_code == 201
    service.captain = sign_in(username)


@step(parsers.parse('"ravi" orders {quantity:d} "{item}" "{portion}" for table {table:d}'))
def order(service, quantity, item, portion, table):
    entry = {"menu_item_id": service.items[item], "portion": portion, "quantity": quantity}
    service.keep(service.captain.post(f"/restaurants/1/tables/{table}/items", json={"items": [entry]}))


@when(parsers.parse('the admin changes the price of "{item}" to {prices}'))
def change_price(service, item, prices):
    changes = {"prices": json.loads(prices)}
    assert service.admin.patch(f"/menu-items/{service.items[item]}", json=changes).status_code == 200


@when(parsers.parse('"ravi" lowers the first item to {quantity:d} because "{reason}"'))
def lower_quantity(service, quantity, reason):
    path = f"/bills/{service.bill['id']}/items/{service.bill['items'][0]['id']}"
    service.keep(service.captain.patch(path, json={"quantity": quantity, "reason": reason}))


@step(parsers.parse('"ravi" collects "{amount}" by {method:w} from "{name}" on "{phone}"'))
def collect(service, amount, method, name, phone):
    payment = {
        "method": method,
        "expected_total": amount,
        "customer": {"name": name, "phone": phone},
    }
    service.keep(service.captain.post(f"/bills/{service.bill['id']}/payment", json=payment))


@then(parsers.parse('the bill has {a:d} "{a_name}" and {b:d} "{b_name}" and totals "{total}"'))
def verify_bill(service, a, a_name, b, b_name, total):
    assert [(i["name"], i["quantity"]) for i in service.bill["items"]] == [(a_name, a), (b_name, b)]
    assert service.bill["total"] == total


@then(parsers.parse('the bill lines are {lines} and total "{total}"'))
def verify_lines(service, lines, total):
    assert [[i["unit_price"], i["quantity"]] for i in service.bill["items"]] == json.loads(lines)
    assert service.bill["total"] == total


@then(parsers.parse("the occupied tables are {tables}"))
def verify_tables(service, tables):
    bills = service.captain.get("/restaurants/1/bills").json()
    assert [bill["table_number"] for bill in bills] == json.loads(tables)


@then(parsers.parse("the request fails with status {status:d}"))
def verify_failure(service, status):
    assert service.response.status_code == status, service.response.text


@then(parsers.parse("the history is {history}"))
def verify_history(saved_database, history):
    rows = saved_database.execute(
        "SELECT old_quantity, new_quantity, reason FROM bill_changes ORDER BY id"
    )
    assert [list(row) for row in rows] == json.loads(history)


@then(parsers.parse('the bill is paid by {method:w} with customer "{name}" on "{phone}"'))
def verify_payment(service, method, name, phone):
    assert service.bill["status"] == "paid"
    payment = service.bill["payment"]
    assert (payment["method"], payment["received_by"]) == (method, "Ravi")
    assert (payment["customer"]["name"], payment["customer"]["phone"]) == (name, phone)


@then(parsers.parse('the accounting total is "{total}"'))
def verify_accounting(service, total):
    assert service.admin.get("/accounting").json()["total"] == total


@then("no customer is saved")
def verify_no_customer(saved_database):
    assert saved_database.execute("SELECT count(*) FROM customers").fetchone() == (0,)


@then(parsers.parse("the saved customers are {customers}"))
def verify_customers(saved_database, customers):
    rows = saved_database.execute("SELECT name, phone FROM customers")
    assert [list(row) for row in rows] == json.loads(customers)


@pytest.fixture
def two_teas(service, sign_in):
    """Table 1 has an open bill for 2 teas, 81.00."""
    open_restaurant(service, "Tea", '{"standard":"40.50"}', "Tikka", '{"Half":"180.00"}')
    add_captain(service, sign_in, "ravi")
    order(service, 2, "Tea", "standard", 1)
    return service


def test_accounting_filters_and_totals(two_teas):
    service = two_teas
    collect(service, "81.00", "cash", "Meera", "9876543210")
    order(service, 1, "Tea", "standard", 2)
    collect(service, "40.50", "upi", "Kiran", "9876543211")

    page = service.admin.get("/accounting", params={"limit": 1}).json()
    assert [e["customer"]["name"] for e in page["entries"]] == ["Kiran"]
    assert (page["count"], page["cash_total"], page["upi_total"], page["total"]) == (
        2, "81.00", "40.50", "121.50",
    )
    for params, count in [
        ({"method": "cash"}, 1),
        ({"restaurant_id": 2}, 0),
        ({"received_from": "2000-01-01T00:00:00+05:30"}, 2),
        ({"received_before": "2000-01-01T00:00:00+05:30"}, 0),
    ]:
        assert service.admin.get("/accounting", params=params).json()["count"] == count


def test_a_captain_cannot_touch_a_bill_at_another_restaurant(two_teas, sign_in):
    user = {"name": "Dev", "username": "dev", "password": PASSWORD, "role": "captain"}
    assert two_teas.admin.post("/users", json=user).status_code == 201
    outsider, bill = sign_in("dev"), two_teas.bill
    payment = {"method": "cash", "expected_total": "81.00", "customer": {"name": "M", "phone": "9876543210"}}
    change = {"quantity": 0, "reason": "x"}
    path = f"/bills/{bill['id']}"
    assert outsider.get(path).status_code == 404
    assert outsider.patch(f"{path}/items/{bill['items'][0]['id']}", json=change).status_code == 404
    assert outsider.post(f"{path}/payment", json=payment).status_code == 404
    assert two_teas.admin.get(path).json() == bill


def test_tables_with_an_open_bill_cannot_be_removed(two_teas):
    details = {"name": "Riverside", "location": "North", "table_count": 0}
    assert two_teas.admin.put("/restaurants/1", json=details).status_code == 409
    updated = two_teas.admin.put("/restaurants/1", json={**details, "table_count": 1})
    assert updated.json() == {"id": 1, **details, "table_count": 1}
    assert two_teas.admin.put("/restaurants/9", json=details).status_code == 404


def test_simultaneous_orders_and_payments_stay_consistent(two_teas):
    service = two_teas
    tea = {"items": [{"menu_item_id": service.items["Tea"], "portion": "standard", "quantity": 1}]}
    with ThreadPoolExecutor(8) as pool:
        orders = list(
            pool.map(lambda _: service.captain.post("/restaurants/1/tables/1/items", json=tea), range(8))
        )
    assert {r.status_code for r in orders} == {200}
    bill = service.captain.get(f"/bills/{service.bill['id']}").json()
    assert (len(bill["items"]), bill["items"][0]["quantity"]) == (1, 10)

    payment = {
        "method": "cash",
        "expected_total": bill["total"],
        "customer": {"name": "Meera", "phone": "9876543210"},
    }
    with ThreadPoolExecutor(8) as pool:
        payments = list(
            pool.map(lambda _: service.captain.post(f"/bills/{bill['id']}/payment", json=payment), range(8))
        )
    assert sorted(r.status_code for r in payments) == [200] + [409] * 7
    assert service.admin.get("/accounting").json()["total"] == bill["total"]
