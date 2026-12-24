from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from sqlite3 import IntegrityError, connect
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenario, then, when

from conftest import PASSWORD
from main import app
from test_takeaway_order_api import create_menu, create_sandwich, order_line


@scenario("expense_reports.feature", "Submit a restaurant expense for review")
def test_submit_for_review():
    pass


@scenario("expense_reports.feature", "An admin approves a report and records its reimbursement")
def test_reimbursement_workflow():
    pass


@scenario("expense_reports.feature", "Show inflow, expense outflow, and net in Accounting")
def test_accounting_totals():
    pass


@scenario("expense_reports.feature", "Paginate visible expense reports newest first")
def test_expense_pagination():
    pass


@scenario("expense_reports.feature", "An admin rejects an expense in review")
def test_reject_expense():
    pass


@scenario("expense_reports.feature", "A captain reads the rejection reason and corrects the same expense")
def test_rejection_reason_and_description():
    pass


@pytest.fixture
def restaurants(client):
    locations = {}
    for name in ("Riverside", "Hilltop"):
        response = client.post("/restaurants", json={"name": name, "location": name, "table_count": 0})
        assert response.status_code == 201, response.text
        locations[name] = response.json()["id"]
    return locations


@pytest.fixture
def staff(client, sign_in, restaurants):
    def add_staff(username, role):
        response = client.post("/users", json={
            "name": username.title(),
            "username": username,
            "password": PASSWORD,
            "role": role,
            "restaurant_ids": [restaurants["Riverside"]] if role == "captain" else [],
        })
        assert response.status_code == 201, response.text
        return sign_in(username)

    return add_staff


def submit(actor, restaurant, amount="450.00", label="Cleaning supplies", method="card"):
    response = actor.post("/expense-reports", json={"incurred_by": "Ravi", "restaurant_id": restaurant, "label": label, "amount": amount, "spend_method": method})
    assert response.status_code == 201, response.text
    return response.json()


def change_status(actor, report, status, expected=200):
    response = actor.patch(f"/expense-reports/{report['id']}/status", json={"status": status})
    assert response.status_code == expected, response.text
    return response.json()


def report_details(actor, report):
    response = actor.get(f"/expense-reports/{report['id']}")
    assert response.status_code == 200, response.text
    return response.json()


def get_expense_page(actor, **filters):
    response = actor.get("/expense-reports", params=filters)
    assert response.status_code == 200, response.text
    return response.json()


def summary(actor, **params):
    response = actor.get("/accounting/summary", params=params)
    assert response.status_code == 200, response.text
    return response.json()


@given(parsers.parse('a signed-in {role} can log expenses for "Riverside"'), target_fixture="submitter")
def signed_in_submitter(client, staff, role):
    return client if role == "admin" else staff("ravi", role)


@when('they submit a "Cleaning supplies" expense of 450.00 for "Riverside"', target_fixture="report")
def submit_report(submitter, restaurants):
    return submit(submitter, restaurants["Riverside"])


@then('the report records "Riverside", "Cleaning supplies", and 450.00')
def saved_report_values(submitter, report, restaurants):
    saved = report_details(submitter, report)
    assert saved["restaurant_id"] == restaurants["Riverside"]
    assert saved["label"] == "Cleaning supplies"
    assert saved["amount"] == "450.00"


@then("the report identifies the signed-in user as the submitter")
def recorded_submitter(report, submitter):
    user = submitter.get("/auth/me").json()
    assert report["submitted_by_user_id"] == user["id"]
    assert report["submitted_by"] == user["name"]


@then("the report status is In review")
def report_in_review(report):
    assert report["status"] == "in_review"


@given(parsers.parse("{submitter} submitted an expense of 450.00 that is In review"), target_fixture="submission")
@given(parsers.parse("{submitter} submitted a Card expense of 450.00 that is In review"), target_fixture="submission")
def in_review_report(staff, restaurants, submitter):
    actor = staff("ravi", submitter.split()[-1])
    return actor, submit(actor, restaurants["Riverside"])


@when("a different signed-in admin reviews and approves the report from Accounting", target_fixture="approved")
def approve_report(client, submission):
    return change_status(client, submission[1], "approved")


@then("the report is Approved")
def report_approved(approved, client):
    assert report_details(client, approved)["status"] == "approved"


@then("the report records who approved it and when")
def approval_attribution(approved, client):
    assert approved["approved_by_user_id"] == client.get("/auth/me").json()["id"]
    assert approved["approved_by"] == "Asha"
    assert datetime.fromisoformat(approved["approved_at"]).utcoffset() is not None


@when("the admin records that the submitter was reimbursed", target_fixture="reimbursed")
def reimburse_report(client, approved):
    return change_status(client, approved, "reimbursed")


@then("the report is Reimbursed")
def report_reimbursed(reimbursed):
    assert reimbursed["status"] == "reimbursed"


@then("the report records who logged the reimbursement and when")
def reimbursement_attribution(reimbursed, approved, client):
    assert reimbursed["reimbursed_by_user_id"] == client.get("/auth/me").json()["id"]
    assert reimbursed["reimbursed_by"] == "Asha"
    assert datetime.fromisoformat(reimbursed["reimbursed_at"]) >= datetime.fromisoformat(approved["approved_at"])


@then("Accounting records a reimbursement outflow of 450.00 for the restaurant")
def recorded_outflow(client):
    assert summary(client)["outflow"]["expenses"] == "450.00"


@then("the submitter can see the Reimbursed status on their report")
def submitter_sees_reimbursement(submission):
    actor, report = submission
    assert report_details(actor, report)["status"] == "reimbursed"


@when("the admin rejects the expense from Accounting")
def reject_expense(client, submission):
    actor, report = submission
    change_status(actor, report, "rejected", expected=403)
    change_status(client, report, "rejected")


@then("the submitter sees the Rejected status and who rejected it")
def rejection_is_visible(submission):
    actor, report = submission
    rejected = report_details(actor, report)
    assert rejected["status"] == "rejected"
    assert rejected["rejection_reason"] is None
    assert rejected["rejected_by"] == "Asha"
    assert datetime.fromisoformat(rejected["rejected_at"]).utcoffset() is not None
    assert get_expense_page(actor)["reports"] == [rejected]


@then("the rejected expense cannot be approved or reimbursed")
def rejection_is_final(client, submission):
    for status in ("approved", "reimbursed", "rejected"):
        change_status(client, submission[1], status, expected=409)


@then("the rejected expense contributes no outflow")
def rejection_has_no_outflow(client):
    assert summary(client)["outflow"]["expenses"] == "0.00"


@given("a captain submitted an expense with a description", target_fixture="described_expense")
def submit_described_expense(staff, restaurants):
    actor = staff("ravi", "captain")
    response = actor.post("/expense-reports", json={"spend_method": "card", "incurred_by": "Ravi",
        "restaurant_id": restaurants["Riverside"], "label": "Supplies", "amount": "450.00",
        "description": "  Cleaning supplies for the kitchen.  ",
    })
    assert response.status_code == 201, response.text
    return actor, response.json()


@when("the admin rejects the expense and adds a reason")
def reject_with_reason(client, described_expense):
    _, report = described_expense
    path = f"/expense-reports/{report['id']}/status"
    response = client.patch(path, json={"status": "approved", "rejection_reason": "Please include the receipt."})
    assert response.status_code == 422, response.text
    response = client.patch(path, json={"status": "rejected", "rejection_reason": "  Please include the receipt.  "})
    assert response.status_code == 200, response.text


@then("the captain can read the original description and the rejection reason")
def see_expense_notes(described_expense):
    actor, report = described_expense
    (saved,) = get_expense_page(actor)["reports"]
    assert saved["status"] == "rejected"
    assert saved["description"] == "Cleaning supplies for the kitchen."
    assert saved["rejection_reason"] == "Please include the receipt."
    assert report_details(actor, report) == saved


@then("the captain can correct and resubmit the same expense for review")
def resubmit_corrected_expense(described_expense):
    actor, report = described_expense
    response = actor.put(f"/expense-reports/{report['id']}", json={"spend_method": "card", "incurred_by": "Ravi",
        "restaurant_id": report["restaurant_id"], "label": "Cleaning supplies", "amount": "425.00",
        "description": "Corrected amount for kitchen supplies",
    })
    assert response.status_code == 200, response.text
    corrected = response.json()
    assert corrected["id"] == report["id"]
    assert corrected["status"] == "in_review"
    assert corrected["amount"] == "425.00"
    assert corrected["submitted_by"] == report["submitted_by"]
    assert len(get_expense_page(actor)["reports"]) == 1


def test_existing_expense_reports_gain_rejection_fields_on_startup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with closing(connect(tmp_path / "restaurants.sqlite3")) as db, db:
        db.execute("CREATE TABLE expense_reports (id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
        db.execute("INSERT INTO expense_reports VALUES (1, 'approved')")

    for _ in range(2):
        with TestClient(app), closing(connect(tmp_path / "restaurants.sqlite3")) as db:
            assert db.execute("SELECT status, rejected_by_user_id, rejected_at, description, rejection_reason FROM expense_reports").fetchall() == [
                ("approved", None, None, None, None),
            ]


@pytest.fixture
def checkout_invoice(client):
    def checkout(restaurant, amount):
        menu_id = create_menu(client, f"Lunch {restaurant} {amount}")
        response = client.post(f"/restaurants/{restaurant}/menus/{menu_id}")
        assert response.status_code == 204, response.text
        item = create_sandwich(client, menu_id, amount, amount)
        order = client.post(f"/restaurants/{restaurant}/orders", json={"items": [order_line(item["id"], quantity=1)]})
        assert order.status_code == 201, order.text
        order_id = order.json()["id"]
        response = client.post(f"/orders/{order_id}/checkout", json={"order_total": amount})
        assert response.status_code == 200, response.text
        return order_id

    return checkout


@given('a "Riverside" invoice was paid with 350.00 Cash, 100.00 Card, and 150.00 UPI')
def split_payment(client, restaurants, checkout_invoice):
    order = checkout_invoice(restaurants["Riverside"], "600.00")
    response = client.post(f"/orders/{order}/payments", json={"payments": [
        {"method": "cash", "amount": "350.00"},
        {"method": "card", "amount": "100.00"},
        {"method": "upi", "amount": "150.00"},
    ]})
    assert response.status_code == 200, response.text


@given('a "Hilltop" invoice was paid with 100.00 Cash')
def cash_payment(client, restaurants, checkout_invoice):
    order = checkout_invoice(restaurants["Hilltop"], "100.00")
    response = client.post(f"/orders/{order}/payment", json={"method": "cash", "amount": "100.00"})
    assert response.status_code == 200, response.text


@given('another "Hilltop" invoice is awaiting payment of 200.00')
def unpaid_invoice(restaurants, checkout_invoice):
    checkout_invoice(restaurants["Hilltop"], "200.00")


@given(parsers.parse('"{restaurant}" has a reimbursed expense of {amount}'))
def reimbursed_expense(client, restaurants, restaurant, amount):
    report = submit(client, restaurants[restaurant], amount)
    change_status(client, report, "approved")
    change_status(client, report, "reimbursed")


@when("an admin opens Accounting", target_fixture="cash_flow")
def open_accounting(client):
    return summary(client)


@then("the Inflow block shows")
def accounting_inflow(cash_flow, datatable):
    assert cash_flow["inflow"] == {component.lower(): amount for component, amount in datatable[1:]}


@then("the Outflow block shows")
def accounting_outflow(cash_flow, datatable):
    assert {key.lower(): amount for key, amount in datatable[1:]} == {key: value for key, value in cash_flow["outflow"].items() if key != "expenses"}


@then("one Net block shows 630.00, calculated as total inflow minus total outflow")
def accounting_net(cash_flow):
    assert cash_flow["net"] == "630.00"


@given(
    "a captain submitted 21 expenses at Riverside and other reports exist at both locations",
    target_fixture="pagination_expenses",
)
def expenses_for_multiple_pages(client, staff, restaurants):
    captain = staff("ravi", "captain")
    other_captain = staff("priya", "captain")
    riverside, hilltop = restaurants["Riverside"], restaurants["Hilltop"]
    own = [submit(captain, riverside)["id"] for _ in range(21)]
    other = submit(other_captain, riverside)["id"]
    submit(client, hilltop)
    return captain, own, other


@when("the admin and that captain page through expense reports for Riverside", target_fixture="expense_pages")
def read_expense_pages(client, restaurants, pagination_expenses):
    captain, _, _ = pagination_expenses
    riverside = restaurants["Riverside"]
    return [
        [get_expense_page(actor, restaurant_id=riverside, **params) for params in ({}, {"page": 2}, {"page": 3})]
        for actor in (client, captain)
    ]


@then("each gets 20 reports per page from the reports they can see, newest first")
def verify_expense_pages(expense_pages, pagination_expenses):
    _, own, other = pagination_expenses
    for pages, ids in zip(expense_pages, ([other, *reversed(own)], own[::-1]), strict=True):
        assert [[report["id"] for report in page["reports"]] for page in pages] == [ids[:20], ids[20:], []]
        assert [page["has_more"] for page in pages] == [True, False, False]


@pytest.mark.parametrize(("field", "value"), [
    ("restaurant_id", None), ("label", " "), ("amount", None), ("amount", "coffee"),
    ("amount", "0.00"), ("amount", "-1"), ("amount", "1.001"), ("amount", "9" * 30),
])
def test_expense_validation(client, restaurants, field, value):
    payload = {"spend_method": "card", "incurred_by": "Ravi", "restaurant_id": restaurants["Riverside"], "label": "Cleaning supplies", "amount": "450.00"}
    if value is None:
        payload.pop(field)
    else:
        payload[field] = value
    response = client.post("/expense-reports", json=payload)
    assert response.status_code == 422, response.text
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert get_expense_page(client) == {"reports": [], "has_more": False}


def test_report_visibility_and_permissions(client, restaurants, staff):
    ravi = staff("ravi", "captain")
    priya = staff("priya", "captain")
    riverside, hilltop = restaurants["Riverside"], restaurants["Hilltop"]
    assert ravi.post("/expense-reports", json={"spend_method": "card", "incurred_by": "Ravi",
        "restaurant_id": hilltop, "label": "Taxi", "amount": "25.00",
    }).status_code == 404
    own = submit(ravi, riverside)
    other_captain = submit(priya, riverside)
    admin_report = submit(client, hilltop)
    change_status(ravi, own, "approved", expected=403)
    change_status(client, own, "approved")
    change_status(client, own, "rejected", expected=409)
    change_status(ravi, own, "reimbursed", expected=403)
    change_status(client, admin_report, "approved")
    change_status(client, admin_report, "reimbursed")
    assert report_details(ravi, own)["status"] == "approved"
    assert [report["id"] for report in get_expense_page(ravi)["reports"]] == [own["id"]]
    assert [(report["id"], report["status"]) for report in get_expense_page(client)["reports"]] == [
        (admin_report["id"], "reimbursed"), (other_captain["id"], "in_review"), (own["id"], "approved"),
    ]
    for hidden in (other_captain, admin_report):
        assert ravi.get(f"/expense-reports/{hidden['id']}").status_code == 404
    assert ravi.get("/accounting/summary").status_code == 403


def test_status_filters_expense_reports_before_pagination(client, restaurants):
    riverside = restaurants["Riverside"]
    pending = submit(client, riverside)
    rejected = submit(client, riverside)
    change_status(client, rejected, "rejected")
    approved = submit(client, riverside)
    change_status(client, approved, "approved")
    reimbursed = submit(client, riverside)
    change_status(client, reimbursed, "approved")
    change_status(client, reimbursed, "reimbursed")

    for status, report in (
        ("in_review", pending), ("rejected", rejected), ("approved", approved), ("reimbursed", reimbursed),
    ):
        page = get_expense_page(client, restaurant_id=riverside, status=status, limit=1)
        assert [item["id"] for item in page["reports"]] == [report["id"]]
        assert page["has_more"] is False
    assert summary(client)["outflow"]["expenses"] == "450.00"


def test_amount_and_text_filters_apply_before_pagination(client, restaurants):
    location = restaurants["Riverside"]
    older = submit(client, location, "100.00", "Cleaning supplies")
    response = client.post("/expense-reports", json={"spend_method": "card", "incurred_by": "Ravi",
        "restaurant_id": location, "label": "Equipment", "description": "CLEANING tools", "amount": "150.00",
    })
    assert response.status_code == 201, response.text
    newer = response.json()
    submit(client, location, "200.00", "Cleaning service")
    filters = dict(search="cleaning", amount_from="100", amount_to="150", limit=1)
    filters["submitted_by_user_id"] = older["submitted_by_user_id"]

    for number, report, has_more in ((1, newer, True), (2, older, False)):
        page = get_expense_page(client, page=number, **filters)
        assert [item["id"] for item in page["reports"]] == [report["id"]]
        assert page["has_more"] is has_more
    filters["submitted_by_user_id"] += 1
    assert get_expense_page(client, **filters)["reports"] == []


@pytest.mark.parametrize("filters", [
    {"amount_from": "150", "amount_to": "100"},
    {"amount_to": "92233720368547758.08"},
    {"amount_from": "9" * 100},
])
def test_invalid_amount_range_returns_validation_error(client, filters):
    assert client.get("/expense-reports", params=filters).status_code == 422


def test_reimbursement_counts_once_and_can_make_net_negative(client, restaurants):
    assert summary(client) == {
        "inflow": {"cash": "0.00", "card": "0.00", "upi": "0.00", "total": "0.00"},
        "outflow": {"cash": "0.00", "card": "0.00", "upi": "0.00", "total": "0.00", "expenses": "0.00"},
        "net": "0.00",
        "net_by_method": {"cash": "0.00", "card": "0.00", "upi": "0.00", "total": "0.00"},
    }
    report = submit(client, restaurants["Riverside"], "85.15")
    change_status(client, report, "reimbursed", expected=409)
    assert summary(client)["outflow"]["expenses"] == "0.00"
    change_status(client, report, "approved")
    assert summary(client)["outflow"]["expenses"] == "0.00"

    start = Barrier(2, timeout=10)

    def record_reimbursement():
        start.wait()
        return client.patch(f"/expense-reports/{report['id']}/status", json={"status": "reimbursed"})

    with ThreadPoolExecutor(max_workers=2) as workers:
        requests = [workers.submit(record_reimbursement) for _ in range(2)]
        assert sorted(request.result().status_code for request in requests) == [200, 409]

    totals = summary(client)
    assert totals["inflow"]["total"] == "0.00"
    assert totals["outflow"]["expenses"] == "85.15"
    assert totals["net"] == "-85.15"


def test_location_and_date_filter_expense_reports_and_cash_flow(client, restaurants, checkout_invoice, tmp_path):
    riverside, hilltop = restaurants["Riverside"], restaurants["Hilltop"]
    in_range = "2026-12-16 18:30:00.000000"
    day_end = "2026-12-17 18:30:00.000000"
    earlier = "2026-12-16 18:29:59.999999"
    for location, amount, timestamp in [
        (riverside, "100.00", in_range), (riverside, "110.00", day_end), (hilltop, "120.00", in_range),
    ]:
        order_id = checkout_invoice(location, amount)
        response = client.post(f"/orders/{order_id}/payment", json={"method": "cash", "amount": amount})
        assert response.status_code == 200, response.text
        with closing(connect(tmp_path / "restaurants.sqlite3")) as db, db:
            db.execute("UPDATE order_bills SET checked_out_at = ? WHERE order_id = ?", (timestamp, order_id))

    def expense_at(location, amount, submitted_at, reimbursed_at=None):
        report = submit(client, location, amount)
        if reimbursed_at is not None:
            change_status(client, report, "approved")
            change_status(client, report, "reimbursed")
        with closing(connect(tmp_path / "restaurants.sqlite3")) as db, db:
            db.execute(
                "UPDATE expense_reports SET submitted_at = ?, reimbursed_at = ? WHERE id = ?",
                (submitted_at, reimbursed_at, report["id"]),
            )
        return report["id"]

    reimbursed = expense_at(riverside, "30.00", earlier, in_range)
    pending = expense_at(riverside, "40.00", in_range)
    expense_at(riverside, "50.00", in_range, day_end)
    expense_at(riverside, "60.00", earlier)
    expense_at(hilltop, "70.00", earlier, in_range)

    filters = {
        "restaurant_id": riverside,
        "date_from": "2026-12-17T00:00:00+05:30",
        "date_before": "2026-12-18T00:00:00+05:30",
    }
    first = get_expense_page(client, **filters, limit=1)
    second = get_expense_page(client, **filters, limit=1, page=2)
    assert [report["id"] for report in first["reports"]] == [pending]
    assert [report["id"] for report in second["reports"]] == [reimbursed]
    assert first["has_more"] is True and second["has_more"] is False
    assert summary(client, **filters) == {
        "inflow": {"cash": "100.00", "card": "0.00", "upi": "0.00", "total": "100.00"},
        "outflow": {"cash": "0.00", "card": "30.00", "upi": "0.00", "total": "30.00", "expenses": "30.00"},
        "net": "70.00",
        "net_by_method": {"cash": "100.00", "card": "-30.00", "upi": "0.00", "total": "70.00"},
    }
    method_totals = summary(client, **filters, method="upi")
    assert method_totals["inflow"]["total"] == "0.00"
    assert method_totals["outflow"]["expenses"] == "30.00"
    assert method_totals["net"] == "-30.00"

    inverted = {**filters, "date_from": filters["date_before"]}
    assert client.get("/expense-reports", params=inverted).status_code == 422
    assert client.get("/accounting/summary", params=inverted).status_code == 422


@pytest.mark.parametrize("method", ["cash", "card", "upi"])
def test_spend_method_controls_reimbursement(client, restaurants, method):
    report = submit(client, restaurants["Riverside"], "40.25", method=method)
    assert report["spend_method"] == method
    assert report["status"] == "in_review"
    approved = change_status(client, report, "approved")
    if method == "cash":
        assert approved["status"] == "reimbursed"
        assert approved["approved_at"] == approved["reimbursed_at"]
        assert approved["approved_by_user_id"] == approved["reimbursed_by_user_id"]
        change_status(client, report, "reimbursed", expected=409)
    else:
        assert approved["status"] == "approved"
        assert approved["reimbursed_at"] is None
        assert approved["reimbursed_by_user_id"] is None
        assert summary(client)["outflow"][method] == "0.00"
        change_status(client, report, "reimbursed")
    change_status(client, report, "approved", expected=409)
    saved = report_details(client, report)
    assert saved["approved_at"] == approved["approved_at"]
    assert saved["status"] == "reimbursed"
    totals = summary(client)
    assert totals["outflow"][method] == "40.25"
    assert totals["outflow"]["total"] == "40.25"
    assert totals["net_by_method"][method] == "-40.25"
    assert totals["net_by_method"]["total"] == totals["net"] == "-40.25"


@pytest.mark.parametrize("method", [None, "", "cheque", "Cash", ["cash", "upi"]])
def test_require_spend_method_on_create_and_edit(client, restaurants, method):
    report = submit(client, restaurants["Riverside"], method="upi")
    payload = {"restaurant_id": report["restaurant_id"], "incurred_by": "Ravi", "label": "Supplies", "amount": "25"}
    if method is not None:
        payload["spend_method"] = method
    for response in (client.post("/expense-reports", json=payload),
                     client.put(f"/expense-reports/{report['id']}", json=payload)):
        assert response.status_code == 422, response.text
        assert response.json()["detail"][0]["loc"] == ["body", "spend_method"]
    assert len(get_expense_page(client)["reports"]) == 1
    assert report_details(client, report)["spend_method"] == "upi"


@pytest.mark.parametrize("status", ["in_review", "rejected"])
def test_correct_spend_method_and_audit_before_approval(client, restaurants, status):
    report = submit(client, restaurants["Riverside"], method="card")
    if status == "rejected":
        change_status(client, report, "rejected")
    payload = {"restaurant_id": report["restaurant_id"], "incurred_by": "Ravi", "label": report["label"],
               "amount": report["amount"], "spend_method": "cash"}
    response = client.put(f"/expense-reports/{report['id']}", json=payload)
    assert response.status_code == 200, response.text
    edited = response.json()
    assert edited["status"] == "in_review"
    assert edited["submitted_at"] == report["submitted_at"]
    assert edited["submitted_by_user_id"] == report["submitted_by_user_id"]
    assert edited["history"][-1]["changes"]["spend_method"] == ["card", "cash"]
    assert edited["history"][-1]["actor_user_id"] == client.get("/auth/me").json()["id"]
    approved = change_status(client, report, "approved")
    assert approved["status"] == "reimbursed"
    assert client.put(f"/expense-reports/{report['id']}", json={**payload, "spend_method": "upi"}).status_code == 409


def test_concurrent_cash_approvals_count_once(client, restaurants):
    report = submit(client, restaurants["Riverside"], "15.25", method="cash")
    start = Barrier(2, timeout=10)

    def approve():
        start.wait()
        return client.patch(f"/expense-reports/{report['id']}/status", json={"status": "approved"})

    with ThreadPoolExecutor(max_workers=2) as workers:
        requests = [workers.submit(approve) for _ in range(2)]
        responses = [request.result() for request in requests]
    assert sorted(response.status_code for response in responses) == [200, 409]
    saved = report_details(client, report)
    winner = next(response.json() for response in responses if response.status_code == 200)
    assert saved["reimbursed_at"] == saved["approved_at"] == winner["approved_at"]
    assert summary(client)["outflow"]["cash"] == "15.25"


def test_per_method_summary_and_invoice_filter_scope(client, restaurants, checkout_invoice):
    location = restaurants["Riverside"]
    for method, inflow, outflow in [("cash", "450", "40"), ("card", "100", "20"), ("upi", "150", "10")]:
        order = checkout_invoice(location, inflow)
        assert client.post(f"/orders/{order}/payment", json={"method": method, "amount": inflow}).status_code == 200
        report = submit(client, location, outflow, method=method)
        change_status(client, report, "approved")
        if method != "cash":
            change_status(client, report, "reimbursed")
        submit(client, location, "100", method=method)  # In review contributes nothing.
        rejected = submit(client, location, "100", method=method)
        change_status(client, rejected, "rejected")
        if method != "cash":
            pending = submit(client, location, "100", method=method)
            change_status(client, pending, "approved")
    totals = summary(client)
    assert totals["inflow"] == {"cash": "450.00", "card": "100.00", "upi": "150.00", "total": "700.00"}
    assert totals["outflow"] == {"cash": "40.00", "card": "20.00", "upi": "10.00", "total": "70.00", "expenses": "70.00"}
    assert totals["net_by_method"] == {"cash": "410.00", "card": "80.00", "upi": "140.00", "total": "630.00"}
    filtered = summary(client, method="cash")
    assert filtered["outflow"] == totals["outflow"]
    assert filtered["net_by_method"] == {"cash": "410.00", "card": "-20.00", "upi": "-10.00", "total": "380.00"}


def test_cash_outflow_uses_approval_day_not_submission_day(client, restaurants, tmp_path):
    report = submit(client, restaurants["Riverside"], "5.00", method="cash")
    with closing(connect(tmp_path / "restaurants.sqlite3")) as db, db:
        db.execute("UPDATE expense_reports SET submitted_at = '2020-01-01 00:00:00' WHERE id = ?", (report["id"],))
    approved = change_status(client, report, "approved")
    assert summary(client, date_from=approved["reimbursed_at"])["outflow"]["cash"] == "5.00"
    assert summary(client, date_before=approved["reimbursed_at"])["outflow"]["cash"] == "0.00"


def test_older_approved_cash_can_still_be_manually_reimbursed(client, restaurants, tmp_path):
    report = submit(client, restaurants["Riverside"], "25.00", method="cash")
    admin_id = client.get("/auth/me").json()["id"]
    # Represents an Approved expense retained by the legacy migration.
    with closing(connect(tmp_path / "restaurants.sqlite3")) as db, db:
        db.execute("UPDATE expense_reports SET status='approved', approved_by_user_id=?, approved_at='2020-01-01 00:00:00' WHERE id=?", (admin_id, report["id"]))
    assert summary(client)["outflow"]["cash"] == "0.00"
    reimbursed = change_status(client, report, "reimbursed")
    assert reimbursed["status"] == "reimbursed"
    assert reimbursed["approved_at"].startswith("2020-01-01")
    assert reimbursed["reimbursed_by_user_id"] == admin_id
    assert summary(client)["outflow"]["cash"] == "25.00"


def test_legacy_spend_method_migration_defaults_cash_and_preserves_state(tmp_path, monkeypatch):
    from expenses import migrate_expense_reports
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "restaurants.sqlite3"
    with closing(connect(path)) as db, db:
        db.execute("CREATE TABLE expense_reports (id INTEGER PRIMARY KEY, status TEXT NOT NULL, amount_paise BIGINT, approved_at DATETIME, reimbursed_at DATETIME)")
        db.executemany("INSERT INTO expense_reports VALUES (?, ?, ?, ?, ?)", [
            (1, "approved", 5000, "2020-01-01", None),
            (2, "reimbursed", 7500, "2020-01-01", "2020-01-02"),
            (3, "in_review", 2500, None, None),
        ])
    with TestClient(app) as running:
        with closing(connect(path)) as db:
            assert db.execute("SELECT spend_method FROM expense_reports ORDER BY id").fetchall() == [("cash",)] * 3
            before = db.execute("SELECT id, status, amount_paise, approved_at, reimbursed_at FROM expense_reports ORDER BY id").fetchall()
            assert before == [(1, "approved", 5000, "2020-01-01", None), (2, "reimbursed", 7500, "2020-01-01", "2020-01-02"), (3, "in_review", 2500, None, None)]
        with closing(connect(path)) as db, db:
            db.execute("UPDATE expense_reports SET spend_method='upi' WHERE id=2")
            db.execute("UPDATE expense_reports SET spend_method='card' WHERE id=3")
        repository = running.app_state["expense_repository"]
        for _ in range(2):
            migrate_expense_reports(repository._engine)
        with closing(connect(path)) as db:
            assert db.execute("SELECT spend_method FROM expense_reports ORDER BY id").fetchall() == [("cash",), ("upi",), ("card",)]
            assert db.execute("SELECT id, status, amount_paise, approved_at, reimbursed_at FROM expense_reports ORDER BY id").fetchall() == before
            assert db.execute("SELECT COUNT(*) FROM expense_edits").fetchone() == (0,)
        for value in ("cheque", None):
            with closing(connect(path)) as db, pytest.raises(IntegrityError, match="CHECK constraint failed|NOT NULL constraint failed"):
                db.execute("UPDATE expense_reports SET spend_method=? WHERE id=1", (value,))


def test_fresh_database_enforces_spend_method_constraint(client, tmp_path):
    with closing(connect(tmp_path / "restaurants.sqlite3")) as db:
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name='expense_reports'").fetchone()[0]
        assert "ck_expense_spend_method" in sql
        with pytest.raises(IntegrityError, match="CHECK constraint failed"):
            db.execute("INSERT INTO expense_reports (restaurant_id,label,amount_paise,status,submitted_by_user_id,submitted_at,spend_method) VALUES (1,'test',100,'in_review',1,'2020-01-01','cheque')")
