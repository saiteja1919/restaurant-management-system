from datetime import UTC, datetime

import pytest

import attendance
from conftest import PASSWORD


@pytest.fixture
def attendance_setup(client, sign_in, monkeypatch):
    def set_time(hour, minute=0, day=23):
        # Hours in the restaurant's local time for the test fixtures.
        local = datetime(2026, 12, day, hour, minute, tzinfo=attendance.ZoneInfo("Asia/Kolkata"))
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
    assert member == {"id": member["id"], "restaurant_id": riverside, "name": "Sita", "started_on": "2026-12-22", "ended_on": None}
    member_path = f"{path}/{member['id']}"
    assert captain.patch(member_path, json={"deactivate": True}).status_code == 403
    assert client.patch(member_path, json={"restaurant_id": 2}).status_code == 422
    set_time(15, day=22)
    amended = client.patch(member_path, json={"name": "Sita Rao", "deactivate": True}).json()
    assert amended == {**member, "name": "Sita Rao", "ended_on": "2026-12-22"}
    set_time(8)
    assert client.patch(member_path, json={"deactivate": True}).json() == amended
    assert client.get(path).json() == [amended]
