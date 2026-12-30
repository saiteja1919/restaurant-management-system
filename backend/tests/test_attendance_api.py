from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

import attendance
from conftest import PASSWORD


@pytest.fixture(autouse=True)
def attendance_time_zone(monkeypatch):
    monkeypatch.setenv("ATTENDANCE_TIME_ZONE", "Asia/Kolkata")


@pytest.fixture
def attendance_setup(client, sign_in, monkeypatch):
    def set_time(hour, minute=0, day=23):
        # Hours in the restaurant's local time for the test fixtures.
        local = datetime(2026, 12, day, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata"))
        monkeypatch.setattr(attendance, "utc_now", lambda: local.astimezone(UTC))

    set_time(8, day=22)
    riverside, hilltop = (
        client.post("/restaurants", json={"name": name, "location": "Central", "table_count": 0}).json()["id"]
        for name in ("Riverside", "Hilltop")
    )
    result = client.post("/users", json={
        "name": "Priya", "username": "priya", "password": PASSWORD,
        "role": "captain", "restaurant_ids": [riverside],
    })
    assert result.status_code == 201
    return riverside, hilltop, sign_in("priya"), set_time


def test_admin_roster_preserves_identity_and_captain_cannot_manage_it(client, attendance_setup):
    riverside, _, captain, set_time = attendance_setup
    path = "/attendance/roster"
    employee = {"name": " Sita ", "restaurant_id": riverside}
    assert captain.get(path).status_code == 403
    assert captain.post(path, json=employee).status_code == 403
    assert client.post(path, json={**employee, "name": " "}).status_code == 422
    assert client.post(path, json={**employee, "restaurant_id": 999}).status_code == 404

    response = client.post(path, json=employee)
    assert response.status_code == 201
    member = response.json()
    assert member == {
        "id": member["id"], "restaurant_id": riverside, "name": "Sita", "started_on": "2026-12-22", "ended_on": None,
        "normal_work_minutes": 660, "work_schedules": [{"effective_from": "2026-12-22", "normal_work_minutes": 660}],
        "schedule_change_from": "2026-12-23",
    }
    member_path = f"{path}/{member['id']}"
    assert captain.patch(member_path, json={"deactivate": True}).status_code == 403
    assert client.patch(member_path, json={"restaurant_id": 2}).status_code == 422
    set_time(15, day=22)
    amended = client.patch(member_path, json={"name": "Sita Rao", "deactivate": True}).json()
    assert amended == {**member, "name": "Sita Rao", "ended_on": "2026-12-22"}
    set_time(8)
    amended["schedule_change_from"] = "2026-12-24"
    assert client.patch(member_path, json={"deactivate": True}).json() == amended
    assert client.get(path).json() == [amended]


def add_member(client, restaurant_id, name):
    response = client.post("/attendance/roster", json={"restaurant_id": restaurant_id, "name": name})
    assert response.status_code == 201
    return response.json()["id"]


def test_captain_punches_and_keeps_branch_and_entry_attribution(client, attendance_setup):
    riverside, hilltop, captain, set_time = attendance_setup
    priya = add_member(client, riverside, "Priya")
    sita = add_member(client, riverside, "Sita")
    ravi = add_member(client, hilltop, "Ravi")
    branch = f"/restaurants/{riverside}/attendance"
    punch_path = f"{branch}/{priya}/punches"
    local_day = "2026-12-23"

    set_time(1)  # Still December 22 in UTC.
    daily = captain.get(branch).json()
    assert daily["day"] == daily["today"] == local_day
    assert daily["time_zone"] == "Asia/Kolkata"
    assert captain.get(f"/restaurants/{hilltop}/attendance").status_code == 404
    assert client.get(f"/restaurants/{hilltop}/attendance").status_code == 200
    assert captain.post(f"{branch}/{ravi}/punches", json={"day": local_day, "kind": "check_in"}).status_code == 404
    assert captain.post(f"/restaurants/{hilltop}/attendance/{ravi}/punches", json={"day": local_day, "kind": "check_in"}).status_code == 404

    check_in = captain.post(punch_path, json={"day": local_day, "kind": "check_in"})
    assert check_in.status_code == 201
    assert check_in.json()["attendance_at"] == check_in.json()["entered_at"] == "2026-12-22T19:30:00Z"
    assert check_in.json()["entered_by"] == "Priya"
    assert check_in.json()["missed"] is False
    for hour, kind in ((9, "check_out"), (14, "check_in"), (18, "check_out")):
        set_time(hour)
        assert captain.post(punch_path, json={"day": local_day, "kind": kind}).status_code == 201

    daily = captain.get(branch, params={"day": local_day}).json()
    assert [(entry["member"]["id"], len(entry["punches"])) for entry in daily["entries"]] == [(priya, 4), (sita, 0)]
    assert [punch["kind"] for punch in daily["entries"][0]["punches"]] == ["check_in", "check_out"] * 2


def test_missed_punches_and_admin_corrections_keep_history(client, attendance_setup):
    riverside, _, captain, set_time = attendance_setup
    sita = add_member(client, riverside, "Sita")
    branch = f"/restaurants/{riverside}/attendance"
    punch_path = f"{branch}/{sita}/punches"
    past_day = "2026-12-22"
    set_time(8)
    assert captain.post(punch_path, json={"day": past_day, "kind": "check_in"}).status_code == 409

    for kind, at in (("check_in", "09:00"), ("check_out", "17:00")):
        response = captain.post(punch_path, json={"day": past_day, "kind": kind, "local_time": at})
        assert response.status_code == 201
        assert response.json()["missed"] is True
    checkout = response.json()
    assert checkout["attendance_at"] == "2026-12-22T11:30:00Z"
    assert checkout["entered_at"] == "2026-12-23T02:30:00Z"
    assert checkout["entered_by"] == "Priya"
    checkout_path = f"{punch_path}/{checkout['id']}"

    correction = {"local_time": "17:30", "reason": "Confirmed closing time"}
    assert captain.patch(checkout_path, json=correction).status_code == 403
    assert client.patch(checkout_path, json={**correction, "reason": " "}).status_code == 422
    assert client.patch(checkout_path, json={**correction, "local_time": "08:30"}).status_code == 409
    set_time(9)
    result = client.patch(checkout_path, json=correction)
    assert result.status_code == 200
    corrected = result.json()
    assert corrected["attendance_at"] == "2026-12-22T12:00:00Z"
    assert corrected["entered_at"] == checkout["entered_at"]
    assert corrected["entered_by"] == "Priya"
    assert corrected["corrections"] == [{
        "previous_at": checkout["attendance_at"], "corrected_at": corrected["attendance_at"],
        "changed_at": "2026-12-23T03:30:00Z", "changed_by_id": 1, "changed_by": "Asha", "reason": correction["reason"],
    }]
    assert client.patch(checkout_path, json=correction).json() == corrected

    client.patch(f"/attendance/roster/{sita}", json={"name": "Sita Rao", "deactivate": True})
    past_log = client.get(branch, params={"day": past_day}).json()
    assert past_log["entries"][0]["member"]["name"] == "Sita Rao"
    assert past_log["entries"][0]["punches"][1] == corrected
    set_time(8, day=24)
    assert captain.get(branch).json()["entries"] == []
    assert captain.post(punch_path, json={"day": "2026-12-24", "kind": "check_in"}).status_code == 409


def test_invalid_and_simultaneous_punches_leave_one_open_checkin(client, attendance_setup):
    riverside, _, captain, set_time = attendance_setup
    sita = add_member(client, riverside, "Sita")
    branch = f"/restaurants/{riverside}/attendance"
    punch_path = f"{branch}/{sita}/punches"
    local_day = "2026-12-23"
    set_time(9)
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: captain.post(punch_path, json={"day": local_day, "kind": "check_in"}).status_code, range(2)))
    assert sorted(codes) == [201, 409]

    set_time(10)
    for kind, at in (("check_in", "09:00"), ("check_in", "09:30"), ("check_out", "08:30"), ("check_out", "11:00")):
        assert captain.post(punch_path, json={"day": local_day, "kind": kind, "local_time": at}).status_code == 409
    assert len(captain.get(branch).json()["entries"][0]["punches"]) == 1
