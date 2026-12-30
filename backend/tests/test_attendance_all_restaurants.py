from io import BytesIO

import pytest
from pypdf import PdfReader
from pytest_bdd import given, scenarios, then, when

from conftest import PASSWORD
from test_attendance_api import attendance_setup, attendance_time_zone
from test_attendance_reports import add_visit


scenarios("attendance_all_restaurants.feature")


@pytest.fixture
def combined_setup(client, attendance_setup):
    first, second, captain, clock = attendance_setup
    members = []
    for branch, name, minutes in [(first, "Sita", 600), (second, "Ravi", 660)]:
        response = client.post("/attendance/roster", json={"restaurant_id": branch, "name": name, "normal_work_minutes": minutes})
        assert response.status_code == 201, response.text
        members.append(response.json())
    clock(23, 59, day=23)
    for branch, member, end in [(first, members[0], "19:30"), (second, members[1], "20:30")]:
        add_visit(client, {"branch": branch, "member": member}, "2026-12-22", "08:00", end)
    return {"first": first, "second": second, "members": members, "captain": captain, "clock": clock}


@given("attendance is recorded at two restaurants", target_fixture="combined")
def two_restaurants(combined_setup):
    return combined_setup


@when("the admin reads the all-restaurants month report", target_fixture="result")
def read_admin_report(client):
    response = client.get("/attendance/report", params={"period": "month", "day": "2026-12-23"})
    assert response.status_code == 200, response.text
    return response.json()


@then("the report contains both restaurants and the combined worked time and OT")
def verify_combined_report(result, combined):
    assert result["restaurant_id"] is None
    assert {branch["id"] for branch in result["restaurants"]} == {combined["first"], combined["second"]}
    assert {entry["member"]["name"] for entry in result["entries"]} == {"Sita", "Ravi"}
    assert result["totals"] == {"days_worked": 2, "worked_seconds": 86400, "overtime_seconds": 10800, "incomplete_days": 0}


@when("the captain reads all-restaurants attendance and reports", target_fixture="captain_results")
def read_captain(combined):
    captain = combined["captain"]
    daily = captain.get("/attendance", params={"day": "2026-12-22"})
    report = captain.get("/attendance/report", params={"period": "month", "day": "2026-12-23"})
    assert daily.status_code == report.status_code == 200
    return daily.json(), report.json()


@then("only allocated restaurant staff and their work are returned")
def verify_captain_scope(captain_results, combined):
    daily, report = captain_results
    for response in (daily, report):
        assert response["restaurant_id"] is None
        assert [branch["id"] for branch in response["restaurants"]] == [combined["first"]]
        assert [entry["member"]["name"] for entry in response["entries"]] == ["Sita"]
    assert report["totals"]["worked_seconds"] == 41400
    assert len(daily["entries"][0]["punches"]) == 2


@when("the admin downloads the all-restaurants PDF", target_fixture="pdf_response")
def download_combined_pdf(client):
    return client.get("/attendance/report.pdf", params={"period": "month", "day": "2026-12-23"})


@then("the PDF contains both branch labels and the combined attendance totals")
def verify_combined_pdf(pdf_response):
    assert pdf_response.status_code == 200, pdf_response.text
    assert pdf_response.headers["content-type"] == "application/pdf"
    assert "all-restaurants-month-2026-12-01-to-2026-12-31-all-staff.pdf" in pdf_response.headers["content-disposition"]
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf_response.content)).pages)
    for expected in ("All restaurants", "Riverside | Central", "Hilltop | Central", "Sita", "Ravi", "24h 0m", "3h 0m"):
        assert expected in text


def test_selected_person_is_scoped_to_allowed_restaurants(client, combined_setup):
    setup = combined_setup
    other_id = setup["members"][1]["id"]
    params = {"day": "2026-12-22", "member_id": other_id}
    response = client.get("/attendance/report", params=params)
    assert response.status_code == 200, response.text
    report = response.json()
    assert [entry["member"]["id"] for entry in report["entries"]] == [other_id]
    assert report["totals"]["worked_seconds"] == 45000
    for path in ("/attendance/report", "/attendance/report.pdf"):
        assert setup["captain"].get(path, params=params).status_code == 404
    scoped_pdf = setup["captain"].get("/attendance/report.pdf", params={"day": "2026-12-22"})
    assert scoped_pdf.status_code == 200
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(scoped_pdf.content)).pages)
    assert "Riverside" in text and "Sita" in text
    assert "Hilltop" not in text and "Ravi" not in text


def test_changed_captain_allocations_apply_to_combined_views_immediately(client, combined_setup):
    setup = combined_setup
    captain = setup["captain"]
    captain_id = captain.get("/auth/me").json()["id"]
    path = f"/users/{captain_id}"
    assert client.patch(path, json={"restaurant_ids": [setup["first"], setup["second"]]}).status_code == 200
    assert len(captain.get("/attendance").json()["entries"]) == 2
    assert len(captain.get("/attendance/report").json()["entries"]) == 2
    assert client.patch(path, json={"restaurant_ids": [setup["second"]]}).status_code == 200
    assert [entry["member"]["name"] for entry in captain.get("/attendance").json()["entries"]] == ["Ravi"]
    assert [entry["member"]["name"] for entry in captain.get("/attendance/report").json()["entries"]] == ["Ravi"]


def test_unallocated_captain_gets_empty_combined_views(client, combined_setup, sign_in, anonymous):
    response = client.post("/users", json={"name": "Unallocated", "username": "unallocated", "password": PASSWORD, "role": "captain"})
    assert response.status_code == 201, response.text
    captain = sign_in("unallocated")
    for path in ("/attendance", "/attendance/report"):
        assert anonymous.get(path).status_code == 401
        response = captain.get(path)
        assert response.status_code == 200, response.text
        assert response.json()["restaurants"] == response.json()["entries"] == []
    pdf = captain.get("/attendance/report.pdf")
    assert pdf.status_code == 200
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    assert "All restaurants" in text and "No staff" in text
    assert "Sita" not in text and "Ravi" not in text
    assert anonymous.get("/attendance/report.pdf").status_code == 401


def test_archived_branches_remain_readable_but_cannot_record_new_punches(client, combined_setup):
    setup = combined_setup
    assert client.delete(f"/restaurants/{setup['second']}").status_code == 204
    daily = client.get("/attendance", params={"day": "2026-12-22"}).json()
    entries = {entry["member"]["restaurant_id"]: entry for entry in daily["entries"]}
    assert entries[setup["first"]]["can_record"] is True
    assert entries[setup["second"]]["can_record"] is False
    assert len(entries[setup["second"]]["punches"]) == 2
    assert len(client.get("/attendance/report").json()["entries"]) == 2
    response = client.post(f"/restaurants/{setup['second']}/attendance/{setup['members'][1]['id']}/punches", json={"day": "2026-12-23", "kind": "check_in"})
    assert response.status_code == 404


@pytest.mark.parametrize("period", ["day", "week", "month"])
def test_combined_period_totals_equal_sum_of_each_branch(client, combined_setup, period):
    setup = combined_setup
    params = {"period": period, "day": "2026-12-22"}
    report = client.get("/attendance/report", params=params).json()
    branches = [client.get(f"/restaurants/{branch}/attendance/report", params=params).json() for branch in (setup["first"], setup["second"])]
    for field in ("days_worked", "worked_seconds", "overtime_seconds", "incomplete_days"):
        assert report["totals"][field] == sum(branch["totals"][field] for branch in branches)


def test_duplicate_staff_names_are_distinguished_by_roster_and_branch(client, combined_setup):
    setup = combined_setup
    assert client.patch(f"/attendance/roster/{setup['members'][1]['id']}", json={"name": "Sita"}).status_code == 200
    report = client.get("/attendance/report", params={"day": "2026-12-22"}).json()
    assert [entry["member"]["name"] for entry in report["entries"]] == ["Sita", "Sita"]
    assert len({entry["member"]["id"] for entry in report["entries"]}) == 2
    assert len({entry["member"]["restaurant_id"] for entry in report["entries"]}) == 2
    assert report["totals"]["days_worked"] == 2


@pytest.mark.parametrize("path", ["/attendance", "/attendance/report", "/attendance/report.pdf"])
def test_combined_endpoints_validate_dates(client, combined_setup, path):
    assert client.get(path, params={"day": "2026-02-30"}).status_code == 422


def test_large_combined_pdf_starts_its_summary_on_the_first_page(client, combined_setup):
    setup = combined_setup
    for index in range(16):
        response = client.post("/attendance/roster", json={
            "restaurant_id": setup["first"] if index % 2 == 0 else setup["second"],
            "name": f"Additional staff {index:02}",
        })
        assert response.status_code == 201
    response = client.get("/attendance/report.pdf", params={"period": "month", "day": "2026-12-23"})
    assert response.status_code == 200, response.text
    reader = PdfReader(BytesIO(response.content))
    first = reader.pages[0].extract_text()
    assert "All restaurants" in first
    assert "Staff summary" in first
    assert "Additional staff" in first
    complete = "\n".join(page.extract_text() for page in reader.pages)
    assert "Additional staff 15" in complete
    assert "Filtered total" in complete
