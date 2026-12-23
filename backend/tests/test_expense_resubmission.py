
import pytest


@pytest.fixture
def location_and_staff(client, sign_in):
    location = client.post("/restaurants", json={"name": "Shop", "location": "Centre", "table_count": 0}).json()["id"]
    actors = []
    for username in ("employee", "otheremployee"):
        response = client.post("/users", json={"name": username, "username": username, "password": "correct-horse", "role": "captain", "restaurant_ids": [location]})
        assert response.status_code == 201
        actors.append(sign_in(username))
    return location, *actors


def payload(location):
    return {"restaurant_id": location, "label": "Milk", "amount": "50.00"}


def test_rejected_expense_is_corrected_in_place_and_reviewed_again(client, location_and_staff):
    location, employee, _ = location_and_staff
    original = employee.post("/expense-reports", json=payload(location)).json()
    assert client.patch(f"/expense-reports/{original['id']}/status", json={"status": "rejected", "rejection_reason": "Correct amount"}).status_code == 200
    updated = employee.put(f"/expense-reports/{original['id']}", json={**payload(location), "amount": "45"})
    assert updated.status_code == 200, updated.text
    report = updated.json()
    assert report["id"] == original["id"]
    assert report["status"] == "in_review"
    assert report["amount"] == "45.00"
    assert report["rejected_at"] is None
    assert len(employee.get("/expense-reports").json()["reports"]) == 1
    assert client.patch(f"/expense-reports/{report['id']}/status", json={"status": "approved"}).status_code == 200
    assert employee.put(f"/expense-reports/{report['id']}", json=payload(location)).status_code == 409


def test_captain_cannot_edit_another_submitters_rejected_expense(client, location_and_staff):
    location, employee, other = location_and_staff
    report = employee.post("/expense-reports", json=payload(location)).json()
    assert employee.put(f"/expense-reports/{report['id']}", json=payload(location)).status_code == 200
    client.patch(f"/expense-reports/{report['id']}/status", json={"status": "rejected"})
    assert other.put(f"/expense-reports/{report['id']}", json=payload(location)).status_code == 404
    assert client.put(f"/expense-reports/{report['id']}", json=payload(location)).status_code == 200


from pytest_bdd import given, when, then, scenario


@scenario("expense_reports.feature", "An admin corrects another account's rejected expense")
def test_admin_corrects_rejected_expense():
    pass


@given("a captain has a rejected expense available for admin correction", target_fixture="admin_correction")
def rejected_for_admin(client, location_and_staff):
    location, employee, _ = location_and_staff
    report = employee.post("/expense-reports", json=payload(location)).json()
    response = client.patch(f"/expense-reports/{report['id']}/status", json={"status": "rejected", "rejection_reason": "Correct amount"})
    assert response.status_code == 200
    return {"location": location, "employee": employee, "original": report}


@when("an admin corrects and resubmits that rejected expense")
def correct_as_admin(client, admin_correction):
    original = admin_correction["original"]
    response = client.put(f"/expense-reports/{original['id']}", json={**payload(admin_correction["location"]), "amount": "40.00"})
    assert response.status_code == 200, response.text
    admin_correction["corrected"] = response.json()


@then("the corrected expense keeps its ID and original submitter")
def same_expense_and_submitter(admin_correction):
    before, after = admin_correction["original"], admin_correction["corrected"]
    assert after["id"] == before["id"]
    assert after["submitted_by_user_id"] == before["submitted_by_user_id"]
    assert after["submitted_by"] == before["submitted_by"]
    assert after["amount"] == "40.00"


@then("the corrected expense returns to review without creating a duplicate")
def corrected_review(admin_correction):
    assert admin_correction["corrected"]["status"] == "in_review"
    assert len(admin_correction["employee"].get("/expense-reports").json()["reports"]) == 1


def test_review_edits_preserve_submitter_and_record_changed_values(client, location_and_staff):
    location, employee, other = location_and_staff
    original = employee.post('/expense-reports', json=payload(location)).json()
    path = f"/expense-reports/{original['id']}"
    response = client.put(path, json={**payload(location), 'amount': '60.00'})
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated['status'] == 'in_review'
    assert updated['submitted_by_user_id'] == original['submitted_by_user_id']
    assert updated['submitted_at'] == original['submitted_at']
    edit, = updated['history']
    assert edit['actor_user_id'] != original['submitted_by_user_id']
    assert edit['actor_name']
    assert edit['edited_at']
    assert edit['changes']['amount'] == ['50.00', '60.00']
    assert other.get(path).status_code == 404
    second = employee.put(path, json={**payload(location), 'amount': '55.00'}).json()
    assert len(second['history']) == 2
    assert second['history'][0] == edit
    assert second['history'][1]['actor_user_id'] == original['submitted_by_user_id']
