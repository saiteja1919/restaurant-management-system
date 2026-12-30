import pytest
from io import BytesIO
from pypdf import PdfReader
from pytest_bdd import given, parsers, scenarios, then, when

from database import Base, create_database_engine
from attendance import migrate_attendance_work_hours
from test_attendance_api import attendance_setup, attendance_time_zone


scenarios("attendance_reports.feature")


@when(parsers.parse('I download the "{period}" PDF report for "{day}"'), target_fixture="pdf_response")
def download_pdf(client, subject, period, day):
    return client.get(f"/restaurants/{subject['branch']}/attendance/report.pdf", params={"period": period, "day": day})


@then("a PDF attachment includes the member, worked hours, and overtime")
def verify_pdf_export(pdf_response):
    assert pdf_response.status_code == 200, pdf_response.text
    assert pdf_response.headers["content-type"] == "application/pdf"
    assert pdf_response.headers["content-disposition"].startswith('attachment; filename="attendance-')
    assert pdf_response.headers["cache-control"] == "no-store"
    assert pdf_response.content.startswith(b"%PDF-")
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf_response.content)).pages)
    for expected in ("Attendance report", "Riverside", "Asia/Kolkata", "Sita", "11h 30m", "1h 30m", "Daily breakdown", "Assigned", "2026-12-22"):
        assert expected in text


def make_subject(client, attendance_setup, normal=600):
    branch, other, captain, clock = attendance_setup
    response = client.post("/attendance/roster", json={
        "restaurant_id": branch, "name": "Sita", "normal_work_minutes": normal,
    })
    assert response.status_code == 201, response.text
    clock(23, 59, day=23)
    return {"branch": branch, "other": other, "captain": captain, "clock": clock, "member": response.json()}


def punches_path(subject):
    return f"/restaurants/{subject['branch']}/attendance/{subject['member']['id']}/punches"


def add_visit(client, subject, day, start, end=None):
    saved = []
    for kind, at in [("check_in", start)] + ([("check_out", end)] if end else []):
        response = client.post(punches_path(subject), json={"day": day, "kind": kind, "local_time": at})
        assert response.status_code == 201, response.text
        saved.append(response.json())
    return saved


def report(client, subject, **params):
    response = client.get(f"/restaurants/{subject['branch']}/attendance/report", params=params)
    assert response.status_code == 200, response.text
    return response.json()


@given(parsers.parse("a roster member assigned {normal:d} normal minutes"), target_fixture="subject")
def roster_with_hours(client, attendance_setup, normal):
    return make_subject(client, attendance_setup, normal)


@given(parsers.parse('the member completed work from "{start}" to "{end}" on "{day}"'))
def completed_visit(client, subject, day, start, end):
    add_visit(client, subject, day, start, end)


@when(parsers.parse('I request the {period} report for "{day}"'), target_fixture="result")
def request_report(client, subject, period, day):
    return report(client, subject, period=period, day=day)


@then(parsers.parse("the report shows {days:d} worked day, {worked:d} worked seconds, and {ot:d} overtime seconds"))
def verify_totals(result, days, worked, ot):
    assert result["totals"] == {
        "days_worked": days, "worked_seconds": worked, "overtime_seconds": ot, "incomplete_days": 0,
    }
    entry = result["entries"][0]
    assert (entry["days_worked"], entry["worked_seconds"], entry["overtime_seconds"]) == (days, worked, ot)


@when(parsers.parse('normal work is scheduled as {minutes:d} minutes from "{effective}"'))
def schedule_change(client, subject, minutes, effective):
    response = client.patch(f"/attendance/roster/{subject['member']['id']}", json={
        "normal_work_minutes": minutes, "effective_from": effective,
    })
    assert response.status_code == 200, response.text


@then(parsers.parse("the daily assignment is {minutes:d} minutes"))
def verify_assignment(result, minutes):
    assert result["entries"][0]["days"][0]["normal_work_minutes"] == minutes


def test_report_sums_completed_visits_and_flags_an_open_checkout(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    add_visit(client, subject, "2026-12-22", "09:00", "12:00")
    add_visit(client, subject, "2026-12-22", "14:00", "18:00")
    add_visit(client, subject, "2026-12-22", "19:00")
    result = report(client, subject, day="2026-12-22")
    assert result["totals"] == {"days_worked": 1, "worked_seconds": 25200, "overtime_seconds": 0, "incomplete_days": 1}
    assert result["entries"][0]["days"][0]["incomplete"] is True


def test_person_filter_includes_zero_attendance_and_days_are_not_unique_across_staff(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    other = client.post("/attendance/roster", json={"restaurant_id": subject["branch"], "name": "Ravi"}).json()
    add_visit(client, subject, "2026-12-23", "09:00", "17:00")
    result = report(client, subject, day="2026-12-23")
    assert len(result["entries"]) == len(result["members"]) == 2
    empty = next(entry for entry in result["entries"] if entry["member"]["id"] == other["id"])
    assert empty["days_worked"] == empty["worked_seconds"] == empty["overtime_seconds"] == 0
    filtered = report(client, subject, day="2026-12-23", member_id=subject["member"]["id"])
    assert len(filtered["entries"]) == 1
    assert len(filtered["members"]) == 2  # The dropdown can switch people without losing options.
    second = {**subject, "member": other}
    add_visit(client, second, "2026-12-23", "09:00", "18:00")
    assert report(client, subject, day="2026-12-23")["totals"]["days_worked"] == 2


def test_weekly_ot_is_daily_and_breaks_do_not_count(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    for day in ("2026-12-22", "2026-12-23"):
        add_visit(client, subject, day, "08:00", "12:00")
        add_visit(client, subject, day, "13:00", "19:45")
    result = report(client, subject, period="week", day="2026-12-23")
    assert (result["date_from"], result["date_to"]) == ("2026-12-21", "2026-12-27")
    assert result["totals"] == {"days_worked": 2, "worked_seconds": 77400, "overtime_seconds": 0, "incomplete_days": 0}


def test_effective_assignments_survive_later_punches_and_corrections(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    schedule_change(client, subject, 660, "2026-12-24")
    subject["clock"](23, 59, day=25)
    old = add_visit(client, subject, "2026-12-22", "08:00", "19:30")
    add_visit(client, subject, "2026-12-24", "08:00", "19:30")
    result = report(client, subject, period="month", day="2026-12-23")
    assert result["totals"]["overtime_seconds"] == 5400
    days = {day["day"]: day for day in result["entries"][0]["days"]}
    assert (days["2026-12-22"]["normal_work_minutes"], days["2026-12-24"]["normal_work_minutes"]) == (600, 660)
    corrected = client.patch(f"{punches_path(subject)}/{old[1]['id']}", json={"local_time": "20:00", "reason": "Confirmed closing"})
    assert corrected.status_code == 200, corrected.text
    earlier = report(client, subject, day="2026-12-22")["entries"][0]["days"][0]
    assert (earlier["normal_work_minutes"], earlier["overtime_seconds"]) == (600, 7200)
    assert client.get("/attendance/roster").json()[0]["normal_work_minutes"] == 660


def test_pending_changes_can_be_corrected_and_names_do_not_change_schedules(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    schedule_change(client, subject, 660, "2026-12-24")
    schedule_change(client, subject, 630, "2026-12-24")
    schedule_change(client, subject, 720, "2026-12-26")
    schedule_change(client, subject, 690, "2026-12-25")
    response = client.patch(f"/attendance/roster/{subject['member']['id']}", json={"name": "Sita Rao"})
    assert response.status_code == 200, response.text
    member = response.json()
    assert [entry["normal_work_minutes"] for entry in member["work_schedules"]] == [600, 630, 690, 720]
    assert member["normal_work_minutes"] == 600
    assert member["name"] == "Sita Rao"


@pytest.mark.parametrize("changes,status", [
    ({"normal_work_minutes": 660}, 422),
    ({"effective_from": "2026-12-24"}, 422),
    ({"normal_work_minutes": 660, "effective_from": "2026-12-22"}, 409),
    ({"normal_work_minutes": 660, "effective_from": "2026-12-23"}, 409),
    ({"normal_work_minutes": 0, "effective_from": "2026-12-24"}, 422),
    ({"normal_work_minutes": 1441, "effective_from": "2026-12-24"}, 422),
    ({"normal_work_minutes": True, "effective_from": "2026-12-24"}, 422),
    ({"normal_work_minutes": 600.5, "effective_from": "2026-12-24"}, 422),
])
def test_invalid_schedule_changes_are_atomic(client, attendance_setup, changes, status):
    subject = make_subject(client, attendance_setup)
    path = f"/attendance/roster/{subject['member']['id']}"
    response = client.patch(path, json={"name": "Should not save", **changes})
    assert response.status_code == status, response.text
    member = client.get("/attendance/roster").json()[0]
    assert member["name"] == "Sita"
    assert member["work_schedules"] == subject["member"]["work_schedules"]


def test_reports_follow_branch_access_and_retain_former_staff(client, attendance_setup, anonymous):
    subject = make_subject(client, attendance_setup)
    captain = subject["captain"]
    branch = f"/restaurants/{subject['branch']}/attendance/report"
    assert anonymous.get(branch).status_code == 401
    assert captain.get(branch).status_code == 200
    assert captain.get(f"/restaurants/{subject['other']}/attendance/report").status_code == 404
    foreign = client.post("/attendance/roster", json={"restaurant_id": subject["other"], "name": "Other"}).json()
    assert captain.get(branch, params={"member_id": foreign["id"]}).status_code == 404
    assert captain.patch(f"/attendance/roster/{subject['member']['id']}", json={"normal_work_minutes": 660, "effective_from": "2026-12-24"}).status_code == 403
    add_visit(captain, subject, "2026-12-23", "09:00", "17:00")
    assert client.patch(f"/attendance/roster/{subject['member']['id']}", json={"deactivate": True}).status_code == 200
    subject["clock"](9, day=24)
    assert report(captain, subject, day="2026-12-23")["totals"]["days_worked"] == 1
    assert report(captain, subject, day="2026-12-24")["entries"] == []
    assert len(report(captain, subject, period="month", day="2026-12-24")["entries"]) == 1
    assert client.patch(f"/attendance/roster/{subject['member']['id']}", json={"normal_work_minutes": 660, "effective_from": "2026-12-25"}).status_code == 409


@pytest.mark.parametrize("params", [
    {"period": "year"}, {"day": "2026-02-30"}, {"member_id": 0}, {"member_id": "abc"},
])
def test_invalid_report_filters(client, attendance_setup, params):
    subject = make_subject(client, attendance_setup)
    assert client.get(f"/restaurants/{subject['branch']}/attendance/report", params=params).status_code == 422


def test_archived_branch_reports_and_closed_assignments_remain_available(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    add_visit(client, subject, "2026-12-22", "08:00", "19:30")
    schedule_change(client, subject, 660, "2026-12-24")
    subject["clock"](23, 59, day=25)
    assert client.delete(f"/restaurants/{subject['branch']}").status_code == 204
    historical = report(subject["captain"], subject, day="2026-12-22")
    assert historical["totals"]["overtime_seconds"] == 5400
    assert historical["entries"][0]["days"][0]["normal_work_minutes"] == 600
    response = client.patch(f"/attendance/roster/{subject['member']['id']}", json={
        "normal_work_minutes": 720, "effective_from": "2026-12-24",
    })
    assert response.status_code == 409
    assert report(client, subject, day="2026-12-24")["entries"][0]["days"][0]["normal_work_minutes"] == 660


@pytest.mark.parametrize("minutes", [0, -10, 1441, 600.5, "600", True, None])
def test_new_member_rejects_invalid_working_minutes(client, attendance_setup, minutes):
    branch, _, _, _ = attendance_setup
    response = client.post("/attendance/roster", json={"restaurant_id": branch, "name": "Invalid", "normal_work_minutes": minutes})
    assert response.status_code == 422, response.text
    assert client.get("/attendance/roster").json() == []


def test_local_default_and_calendar_boundaries(client, attendance_setup):
    subject = make_subject(client, attendance_setup)
    subject["clock"](1, day=23)
    result = report(client, subject)
    assert result["day"] == result["date_from"] == result["date_to"] == "2026-12-23"
    for day, period, first, last in [
        ("2026-12-30", "week", "2026-12-28", "2027-01-03"),
        ("2028-02-15", "month", "2028-02-01", "2028-02-29"),
        ("2027-02-15", "month", "2027-02-01", "2027-02-28"),
    ]:
        result = report(client, subject, day=day, period=period)
        assert (result["date_from"], result["date_to"]) == (first, last)
        assert result["totals"]["worked_seconds"] == 0


def test_hours_migration_is_repeatable_and_preserves_punches(tmp_path):
    engine = create_database_engine(f"sqlite:///{tmp_path / 'legacy-attendance.sqlite3'}")
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE restaurants (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql("CREATE TABLE attendance_roster (id INTEGER PRIMARY KEY, restaurant_id INTEGER NOT NULL REFERENCES restaurants(id), name VARCHAR NOT NULL, started_on DATE NOT NULL, ended_on DATE)")
            connection.exec_driver_sql("CREATE TABLE attendance_punches (id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES attendance_roster(id), attendance_at DATETIME)")
            connection.exec_driver_sql("INSERT INTO restaurants VALUES (1)")
            connection.exec_driver_sql("INSERT INTO attendance_roster VALUES (1, 1, 'Sita', '2026-12-22', NULL)")
            connection.exec_driver_sql("INSERT INTO attendance_punches VALUES (1, 1, '2026-12-22 03:30:00')")
        Base.metadata.create_all(engine)
        migrate_attendance_work_hours(engine)
        migrate_attendance_work_hours(engine)
        with engine.connect() as connection:
            assert connection.exec_driver_sql("SELECT name, normal_work_minutes FROM attendance_roster").one() == ("Sita", 660)
            assert connection.exec_driver_sql("SELECT * FROM attendance_punches").one() == (1, 1, "2026-12-22 03:30:00")
            assert connection.exec_driver_sql("SELECT COUNT(*) FROM attendance_work_schedules").scalar_one() == 0
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").first() is None
    finally:
        engine.dispose()
