from contextlib import closing
from datetime import UTC, datetime
from sqlite3 import connect

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from conftest import PASSWORD
from test_takeaway_order_api import assign_lunch_at_location, create_menu, create_sandwich, order_line


@scenario("accounting.feature", "Keep a split invoice together on a page of finalized bills")
def test_split_pagination():
    pass


@scenario("accounting.feature", "Filter by UPI and show the full split invoice")
def test_single_method_filter():
    pass


@scenario("accounting.feature", "Filter finalized bills and collection totals by checkout date")
def test_checkout_date_range():
    pass


@scenario("accounting.feature", "Reject a checkout date range that ends before it starts")
def test_invalid_checkout_date_range():
    pass


@scenario("accounting.feature", "A captain corrects a UPI reference on an assigned invoice")
def test_captain_correction():
    pass


@scenario("accounting.feature", "A captain cannot correct a UPI reference outside their locations")
def test_unassigned_captain_correction():
    pass


@scenario("accounting.feature", "An admin reviews a missing UPI reference submitted by a captain")
def test_reference_review():
    pass


@pytest.fixture
def locations(client):
    menu = create_menu(client, "Lunch")
    item = create_sandwich(client, menu, "175.00", "350.00")["id"]
    central = assign_lunch_at_location(client, "Central", menu)
    riverside = assign_lunch_at_location(client, "Riverside", menu)
    return central, riverside, item


def make_captain(client, sign_in, username, restaurant_id):
    response = client.post("/users", json={
        "name": username, "username": username, "password": PASSWORD,
        "role": "captain", "restaurant_ids": [restaurant_id],
    })
    assert response.status_code == 201, response.text
    return sign_in(username), response.json()["id"]


@pytest.fixture
def assigned(client, sign_in, locations):
    return make_captain(client, sign_in, "ravi", locations[0])


def finalize_bill(staff, locations):
    restaurant_id, _, item = locations
    order = staff.post(f"/restaurants/{restaurant_id}/orders", json={"items": [order_line(item)]})
    assert order.status_code == 201, order.text
    path = f"/orders/{order.json()['id']}"
    checkout = staff.post(f"{path}/checkout", json={"order_total": "350.00"})
    assert checkout.status_code == 200, checkout.text
    return path


def record_payment(staff, path, method, reference=None):
    payload = {"method": method, "amount": "350.00"}
    if reference is not None:
        payload["upi_reference"] = reference
    response = staff.post(f"{path}/payment", json=payload)
    assert response.status_code == 200, response.text


@given("a captain records a split bill with 100.00 cash, 150.00 UPI, and 100.00 card", target_fixture="split_path")
def record_split(assigned, locations):
    captain, _ = assigned
    path = finalize_bill(captain, locations)
    response = captain.post(f"{path}/payments", json={"payments": [
        {"method": "cash", "amount": "100.00"},
        {"method": "upi", "amount": "150.00"},
        {"method": "card", "amount": "100.00"},
    ]})
    assert response.status_code == 200, response.text
    return path


@given("the same location has another bill paid entirely in cash")
def record_cash(assigned, locations):
    captain, _ = assigned
    record_payment(captain, finalize_bill(captain, locations), "cash")


@given("Central has an older bill paid entirely in cash", target_fixture="cash_path")
def record_older_cash(assigned, locations):
    captain, _ = assigned
    path = finalize_bill(captain, locations)
    record_payment(captain, path, "cash")
    return path


@when("the admin requests the accounting report with all methods and one invoice per page", target_fixture="report")
def full_report(client):
    return client.get("/accounting", params={"limit": 1})


@when("the admin filters the report by that location and UPI", target_fixture="report")
def filtered_report(client, locations):
    return client.get("/accounting", params={"restaurant_id": locations[0], "method": "upi"})


@then("all three portions of the split bill are on the same page")
def verify_breakdown(report, split_path):
    assert report.status_code == 200, report.text
    entries = report.json()["entries"]
    assert len(entries) == 3
    assert {entry["id"] for entry in entries} == {int(split_path.rsplit("/", 1)[1])}
    assert {entry["method"]: entry["amount"] for entry in entries} == {
        "cash": "100.00", "upi": "150.00", "card": "100.00",
    }


@then("Accounting has another page for the cash bill")
def verify_next_page(client, report, cash_path):
    assert report.json()["has_more"] is True
    next_page = client.get("/accounting", params={"limit": 1, "page": 2})
    assert next_page.status_code == 200, next_page.text
    data = next_page.json()
    (entry,) = data["entries"]
    assert entry["id"] == int(cash_path.rsplit("/", 1)[1])
    assert data["has_more"] is False
    assert data["total"] == report.json()["total"]


@then(parsers.parse("the collection total is {total} with a payment count of {count:d}"))
def verify_totals(report, total, count):
    assert report.json()["total"] == total
    assert report.json()["payment_count"] == count


@then("the payment method totals are 450.00 cash, 150.00 UPI, and 100.00 card")
def verify_method_totals(report):
    assert report.json()["totals_by_method"] == {"cash": "450.00", "upi": "150.00", "card": "100.00"}


CHECKOUT_DAY = {
    "checked_out_from": "2026-12-17T00:00:00+05:30",
    "checked_out_before": "2026-12-18T00:00:00+05:30",
}


@given("paid and unpaid bills span the boundaries of the same local checkout day", target_fixture="dated_bills")
def record_dated_bills(client, locations, tmp_path):
    bills = [
        ("before", "cash", "2026-12-16 18:29:59.999999"),
        ("first", "cash", "2026-12-16 18:30:00.000000"),
        ("upi", "upi", "2026-12-17 18:29:59.999999"),
        ("unpaid", None, "2026-12-17 06:00:00.000000"),
        ("after", "cash", "2026-12-17 18:30:00.000000"),
        ("unknown", "cash", None),
    ]
    order_ids = {}
    for label, method, checkout_at in bills:
        path = finalize_bill(client, locations)
        if method is not None:
            record_payment(client, path, method)
        order_id = int(path.rsplit("/", 1)[1])
        order_ids[label] = order_id
        with closing(connect(tmp_path / "restaurants.sqlite3")) as db, db:
            db.execute("UPDATE order_bills SET checked_out_at = ? WHERE order_id = ?", (checkout_at, order_id))
    return order_ids


def accounting(client, **params):
    response = client.get("/accounting", params=params)
    assert response.status_code == 200, response.text
    return response.json()


@when("the admin filters Accounting to that day with one invoice per page", target_fixture="date_pages")
def report_for_local_date(client):
    return [accounting(client, page=page, limit=1, **CHECKOUT_DAY) for page in range(1, 4)]


@then("the report shows only the bills checked out that day")
def verify_checkout_dates(date_pages, dated_bills):
    assert [[entry["id"] for entry in page["entries"]] for page in date_pages] == [
        [dated_bills[label]] for label in ("unpaid", "upi", "first")
    ]
    assert [page["has_more"] for page in date_pages] == [True, True, False]


@then("every page shows a collection total of 700.00 from 350.00 cash and 350.00 UPI")
def verify_date_totals(date_pages):
    for page in date_pages:
        assert page["total"] == "700.00"
        assert page["payment_count"] == 2
        assert page["totals_by_method"] == {"cash": "350.00", "upi": "350.00", "card": "0.00"}


@when("the admin also filters by UPI", target_fixture="date_report_upi")
def report_for_local_date_and_upi(client):
    return accounting(client, method="upi", **CHECKOUT_DAY)


@then("the report shows the in-range UPI bill and 350.00 collected")
def verify_date_and_method_totals(date_report_upi, dated_bills):
    assert [entry["id"] for entry in date_report_upi["entries"]] == [dated_bills["upi"]]
    assert date_report_upi["total"] == "350.00"


@when("the admin clears the date filter and selects all methods", target_fixture="report_without_dates")
def report_without_date_filter(client):
    return accounting(client)


@then("the report includes the bill with no recorded checkout time")
def verify_unknown_date_included(report_without_dates, dated_bills):
    assert any(entry["id"] == dated_bills["unknown"] for entry in report_without_dates["entries"])


@when("the admin requests an inverted checkout date range", target_fixture="invalid_date_report")
def inverted_date_range(client):
    return client.get("/accounting", params={
        "checked_out_from": CHECKOUT_DAY["checked_out_before"],
        "checked_out_before": CHECKOUT_DAY["checked_out_from"],
    })


@then("the report rejects the invalid range")
def verify_invalid_date_range(invalid_date_report):
    assert invalid_date_report.status_code == 422, invalid_date_report.text


@given(parsers.parse('the assigned captain settled an invoice using UPI with reference "{reference}"'), target_fixture="upi_path")
@given("the assigned captain settled an invoice using UPI with no reference", target_fixture="upi_path")
def record_upi(assigned, locations, reference=None):
    captain, _ = assigned
    path = finalize_bill(captain, locations)
    record_payment(captain, path, "upi", reference)
    return path


@when(parsers.parse('the assigned captain changes the reference to "{reference}"'), target_fixture="correction")
def correct_reference(assigned, upi_path, reference):
    return assigned[0].patch(f"{upi_path}/payments/upi-reference", json={"upi_reference": reference})


@when("a captain from a different location tries to change the reference", target_fixture="correction")
def correct_outside_location(client, sign_in, locations, upi_path):
    captain, _ = make_captain(client, sign_in, "meera", locations[1])
    return captain.patch(f"{upi_path}/payments/upi-reference", json={"upi_reference": "UPI-OTHER"})


def billing(client, path):
    response = client.get(f"{path}/billing")
    assert response.status_code == 200, response.text
    return response.json()


@then(parsers.parse('the paid invoice shows reference "{reference}"'))
def verify_correction(client, upi_path, correction, reference):
    assert correction.status_code == 200, correction.text
    bill = billing(client, upi_path)
    assert bill["settled"] is True
    assert bill["payments"] == [{"method": "upi", "amount": "350.00", "upi_reference": reference}]


@then("the edit records the captain and the edit time")
def verify_edit_audit(assigned, upi_path, saved_database):
    (user_id, edited_at) = saved_database.execute(
        "SELECT edited_by_user_id, edited_at FROM order_upi_references WHERE order_id = ?",
        (int(upi_path.rsplit("/", 1)[1]),),
    ).fetchone()
    assert user_id == assigned[1]
    assert datetime.fromisoformat(edited_at).replace(tzinfo=UTC) <= datetime.now(UTC)


@then(parsers.parse('the correction is refused and the invoice keeps reference "{reference}"'))
def verify_refusal(client, upi_path, correction, reference):
    assert correction.status_code == 404, correction.text
    assert billing(client, upi_path)["payments"][0]["upi_reference"] == reference


@when(parsers.parse('the captain submits "{reference}" for review'), target_fixture="submitted")
def submit_missing_reference(assigned, upi_path, reference):
    return assigned[0].post(f"{upi_path}/payments/upi-reference-requests", json={"upi_reference": reference})


@then("the request is pending in Accounting and the saved reference is empty")
def verify_pending(client, upi_path, submitted):
    assert submitted.status_code == 201, submitted.text
    request = submitted.json()
    assert request["status"] == "pending"
    report = client.get("/accounting")
    assert report.status_code == 200, report.text
    (entry,) = report.json()["entries"]
    assert entry["upi_reference_request"]["id"] == request["id"]
    assert entry["upi_reference_request"]["upi_reference"] == "UPI-LATER"
    assert entry["upi_reference"] is None
    assert billing(client, upi_path)["payments"][0].get("upi_reference") is None


def request_path(upi_path, submitted):
    return f"{upi_path}/payments/upi-reference-requests/{submitted.json()['id']}"


@then("the captain cannot decide the request")
def refuse_captain_review(assigned, upi_path, submitted):
    response = assigned[0].patch(request_path(upi_path, submitted), json={"status": "approved"})
    assert response.status_code == 403, response.text


@when(parsers.parse("the admin marks the request {decision}"), target_fixture="review")
def review_request(client, upi_path, submitted, decision):
    return client.patch(request_path(upi_path, submitted), json={"status": decision})


@then(parsers.parse("the review shows {decision} and the saved reference is {reference}"))
def verify_review(client, upi_path, review, decision, reference):
    assert review.status_code == 200, review.text
    assert review.json()["status"] == decision
    bill = billing(client, upi_path)
    assert bill["upi_reference_request"]["status"] == decision
    assert bill["payments"][0].get("upi_reference") == (None if reference == "empty" else reference)


@then("the invoice remains settled for the original amount")
def verify_settlement(client, upi_path):
    bill = billing(client, upi_path)
    assert bill["settled"] is True
    (payment,) = bill["payments"]
    assert (payment["method"], payment["amount"]) == ("upi", "350.00")
