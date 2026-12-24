import base64

import pytest


@pytest.fixture(autouse=True)
def receipt_cloud(monkeypatch):
    import uuid
    import receipt_storage
    assets = {}
    def upload(photo):
        public_id = "expense-receipts/" + uuid.uuid4().hex
        assets[public_id] = photo
        return {"asset_id": uuid.uuid4().hex, "public_id": public_id,
                "secure_url": f"https://res.cloudinary.com/test/image/authenticated/{public_id}.jpg",
                "format": "jpg", "bytes": 100}
    monkeypatch.setattr(receipt_storage, "upload", upload)
    monkeypatch.setattr(receipt_storage, "viewing_url", lambda public_id, fmt: f"https://api.cloudinary.com/test/download/{public_id}?expires_at=300")
    monkeypatch.setattr(receipt_storage, "destroy", lambda public_id: bool(assets.pop(public_id, None)) or True)
    return assets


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
    return {"spend_method": "card", "incurred_by": "Ravi", "restaurant_id": location, "label": "Milk", "amount": "50.00"}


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


def test_receipt_is_private_preserved_on_resubmit_and_manually_removed(client, location_and_staff):
    location, employee, other = location_and_staff
    photo = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0test\xff\xd9").decode()
    response = employee.post("/expense-reports", json={**payload(location), "receipt_photo": photo})
    assert response.status_code == 201, response.text
    report = response.json()
    assert report["has_receipt"] is True
    assert "receipt_photo" not in report
    path = f"/expense-reports/{report['id']}/receipt"
    assert other.get(path).status_code == 404
    assert other.delete(path).status_code == 404
    assert employee.get(path).json()["url"].startswith("https://api.cloudinary.com/")
    assert employee.get(path).json()["expires_in"] == 300
    assert client.get(path).headers["cache-control"] == "no-store"
    client.patch(f"/expense-reports/{report['id']}/status", json={"status": "rejected"})
    assert employee.put(f"/expense-reports/{report['id']}", json=payload(location)).json()["has_receipt"]
    assert employee.delete(path).status_code == 204
    assert employee.get(path).status_code == 404
    saved = employee.get(f"/expense-reports/{report['id']}").json()
    assert saved["amount"] == "50.00"
    assert saved["has_receipt"] is False


@pytest.mark.parametrize("photo", ["data:image/svg+xml;base64,PHN2Zz4=", "data:image/jpeg;base64,%%%%", "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff" + b"x" * 250000 + b"\xff\xd9").decode()])
def test_invalid_and_oversized_receipts_are_rejected(client, location_and_staff, photo):
    location, employee, _ = location_and_staff
    assert employee.post("/expense-reports", json={**payload(location), "receipt_photo": photo}).status_code == 422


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


@pytest.mark.parametrize('name', [None, '', '   '])
def test_person_name_is_required(client, location_and_staff, name):
    location, employee, _ = location_and_staff
    data = payload(location)
    if name is None:
        data.pop('incurred_by')
    else:
        data['incurred_by'] = name
    response = employee.post('/expense-reports', json=data)
    assert response.status_code == 422
    assert employee.get('/expense-reports').json()['reports'] == []


def test_review_edits_preserve_submitter_and_record_changed_values(client, location_and_staff):
    location, employee, other = location_and_staff
    original = employee.post('/expense-reports', json=payload(location)).json()
    path = f"/expense-reports/{original['id']}"
    response = client.put(path, json={**payload(location), 'amount': '60.00', 'incurred_by': 'Sita'})
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated['status'] == 'in_review'
    assert updated['submitted_by_user_id'] == original['submitted_by_user_id']
    assert updated['submitted_at'] == original['submitted_at']
    assert updated['incurred_by'] == 'Sita'
    edit, = updated['history']
    assert edit['actor_user_id'] != original['submitted_by_user_id']
    assert edit['actor_name']
    assert edit['edited_at']
    assert edit['changes']['amount'] == ['50.00', '60.00']
    assert edit['changes']['incurred_by'] == ['Ravi', 'Sita']
    assert other.get(path).status_code == 404
    second = employee.put(path, json={**payload(location), 'amount': '55.00'}).json()
    assert len(second['history']) == 2
    assert second['history'][0] == edit
    assert second['history'][1]['actor_user_id'] == original['submitted_by_user_id']


def test_receipt_replacement_and_removal_are_audited(client, location_and_staff):
    location, employee, _ = location_and_staff
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0test\xff\xd9').decode()
    original = employee.post('/expense-reports', json={**payload(location), 'receipt_photo': photo}).json()
    path = f"/expense-reports/{original['id']}"
    edited = client.put(path, json={**payload(location), 'receipt_photo': photo}).json()
    first, = edited['history']
    assert first['receipt_action'] == 'replaced'
    assert first['actor_user_id'] != original['submitted_by_user_id']
    assert client.delete(path + '/receipt').status_code == 204
    final = employee.get(path).json()
    assert final['has_receipt'] is False
    assert [event['receipt_action'] for event in final['history']] == ['replaced', 'removed']
    assert final['history'][0] == first
    assert final['history'][1]['actor_user_id'] == first['actor_user_id']
    assert final['submitted_at'] == original['submitted_at']
    assert final['amount'] == original['amount']


def test_cloud_receipt_stores_references_without_bytes(client, location_and_staff, receipt_cloud):
    from sqlalchemy.orm import Session
    from expenses import _ExpenseReceiptRow
    location, employee, other = location_and_staff
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    report = employee.post('/expense-reports', json={**payload(location), 'receipt_photo': photo}).json()
    repository = client.app_state['expense_repository']
    with Session(repository._engine) as session:
        row = session.get(_ExpenseReceiptRow, report['id'])
        assert row.image is None
        assert row.public_id in receipt_cloud
        assert row.asset_id and row.secure_url.startswith('https://')
    assert other.get(f"/expense-reports/{report['id']}/receipt").status_code == 404


def test_cloud_upload_failure_keeps_original_receipt_but_saves_values(client, location_and_staff, receipt_cloud, monkeypatch):
    from fastapi import HTTPException
    import receipt_storage
    location, employee, _ = location_and_staff
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    report = employee.post('/expense-reports', json={**payload(location), 'receipt_photo': photo}).json()
    path = f"/expense-reports/{report['id']}"
    old_url = employee.get(path + '/receipt').json()['url']
    def fail(photo):
        raise HTTPException(502, 'Receipt upload failed')
    monkeypatch.setattr(receipt_storage, 'upload', fail)
    response = employee.put(path, json={**payload(location), 'amount': '70.00', 'receipt_photo': photo})
    assert response.status_code == 200, response.text
    assert response.json()['receipt_error'] == 'Receipt upload failed'
    assert employee.get(path).json()['amount'] == '70.00'
    edit, = response.json()['history']
    assert edit['changes']['amount'] == ['50.00', '70.00']
    assert edit['receipt_action'] is None
    assert employee.get(path + '/receipt').json()['url'] == old_url
    assert len(receipt_cloud) == 1


@pytest.mark.parametrize("failure_status", [409, 502])
def test_initial_upload_failure_saves_expense_with_receipt_error(client, location_and_staff, monkeypatch, failure_status):
    from fastapi import HTTPException
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from expenses import _ExpenseReceiptRow, _ReceiptDeletionRow
    import receipt_storage

    location, employee, _ = location_and_staff
    uploads = []

    def fail(photo):
        uploads.append(photo)
        raise HTTPException(failure_status, 'Receipt upload failed')

    monkeypatch.setattr(receipt_storage, 'upload', fail)
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    response = employee.post('/expense-reports', json={**payload(location), 'receipt_photo': photo})
    assert response.status_code == 201, response.text
    report = response.json()
    assert report['receipt_error'] == 'Receipt upload failed'
    assert report['has_receipt'] is False
    assert report['status'] == 'in_review'
    saved, = employee.get('/expense-reports').json()['reports']
    assert saved['id'] == report['id']
    assert saved['receipt_error'] is None
    assert saved['amount'] == '50.00'
    with Session(client.app_state['expense_repository']._engine) as session:
        assert session.scalars(select(_ExpenseReceiptRow)).all() == []
        assert session.scalars(select(_ReceiptDeletionRow)).all() == []

    response = employee.post('/expense-reports', json=payload(location))
    assert response.status_code == 201, response.text
    assert response.json()['status'] == 'in_review'
    assert response.json()['has_receipt'] is False
    assert uploads == [photo]


@pytest.mark.parametrize('status', ['in_review', 'rejected', 'approved', 'reimbursed'])
def test_receipt_can_be_attached_later_without_changing_expense_status(client, location_and_staff, receipt_cloud, status):
    location, employee, other = location_and_staff
    report = employee.post('/expense-reports', json=payload(location)).json()
    path = f"/expense-reports/{report['id']}"
    if status == 'reimbursed':
        assert client.patch(path + '/status', json={'status': 'approved'}).status_code == 200
    if status != 'in_review':
        assert client.patch(path + '/status', json={'status': status}).status_code == 200
    before = employee.get(path).json()
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    assert other.put(path + '/receipt', json={'receipt_photo': photo}).status_code == 404
    assert not receipt_cloud
    response = employee.put(path + '/receipt', json={'receipt_photo': photo})
    assert response.status_code == 200, response.text
    attached = response.json()
    assert attached['has_receipt'] is True
    assert attached['receipt_error'] is None
    assert attached['history'][-1]['receipt_action'] == 'added'
    for field in ('id', 'status', 'amount', 'spend_method', 'submitted_by_user_id', 'submitted_at', 'approved_at', 'reimbursed_at', 'rejected_at'):
        assert attached[field] == before[field]
    assert client.put(path + '/receipt', json={'receipt_photo': photo}).status_code == 200
    final = employee.get(path).json()
    assert [edit['receipt_action'] for edit in final['history']] == ['added', 'replaced']
    assert len(employee.get('/expense-reports').json()['reports']) == 1
    assert len(receipt_cloud) == 1


def test_receipt_only_retry_failure_preserves_report_and_can_succeed_later(client, location_and_staff, monkeypatch):
    from fastapi import HTTPException
    import receipt_storage
    location, employee, _ = location_and_staff
    report = employee.post('/expense-reports', json=payload(location)).json()
    path = f"/expense-reports/{report['id']}"
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    upload = receipt_storage.upload

    def fail(photo):
        raise HTTPException(502, 'Receipt upload failed')

    monkeypatch.setattr(receipt_storage, 'upload', fail)
    assert employee.put(path + '/receipt', json={'receipt_photo': photo}).status_code == 502
    assert employee.get(path).json() == report
    monkeypatch.setattr(receipt_storage, 'upload', upload)
    assert employee.put(path + '/receipt', json={'receipt_photo': photo}).json()['has_receipt'] is True
    assert len(employee.get('/expense-reports').json()['reports']) == 1


@pytest.mark.parametrize('photo', [None, '', 'data:image/jpeg;base64,%%%%'])
def test_receipt_only_upload_requires_valid_photo(client, location_and_staff, photo):
    location, employee, _ = location_and_staff
    report = employee.post('/expense-reports', json=payload(location)).json()
    assert employee.put(f"/expense-reports/{report['id']}/receipt", json={'receipt_photo': photo}).status_code == 422


def test_cloud_deletion_failure_is_durable_and_retryable(client, location_and_staff, receipt_cloud, monkeypatch):
    from sqlalchemy import select
    from sqlalchemy.orm import Session
    from expenses import _ReceiptDeletionRow
    import receipt_storage
    location, employee, _ = location_and_staff
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    report = employee.post('/expense-reports', json={**payload(location), 'receipt_photo': photo}).json()
    public_id, = receipt_cloud
    monkeypatch.setattr(receipt_storage, 'destroy', lambda public_id: False)
    assert employee.delete(f"/expense-reports/{report['id']}/receipt").status_code == 204
    repository = client.app_state['expense_repository']
    with Session(repository._engine) as session:
        assert session.get(_ReceiptDeletionRow, public_id) is not None
    monkeypatch.setattr(receipt_storage, 'destroy', lambda public_id: True)
    assert repository.retry_receipt_deletions() == 1
    with Session(repository._engine) as session:
        assert session.get(_ReceiptDeletionRow, public_id) is None


def test_legacy_receipt_schema_and_photos_migrate_safely(client, location_and_staff, receipt_cloud):
    from sqlalchemy.orm import Session
    from sqlalchemy import inspect
    from expenses import migrate_expense_reports, _ExpenseReceiptRow
    location, employee, _ = location_and_staff
    report = employee.post('/expense-reports', json=payload(location)).json()
    repository = client.app_state['expense_repository']
    with repository._engine.begin() as connection:
        connection.exec_driver_sql('DROP TABLE expense_receipts')
        connection.exec_driver_sql('CREATE TABLE expense_receipts (expense_id INTEGER PRIMARY KEY REFERENCES expense_reports(id), image BLOB NOT NULL, uploaded_at DATETIME NOT NULL)')
        connection.exec_driver_sql('INSERT INTO expense_receipts VALUES (?, ?, ?)', (report['id'], b'\xff\xd8\xfflegacy\xff\xd9', '2026-12-01 00:00:00'))
    migrate_expense_reports(repository._engine)
    migrate_expense_reports(repository._engine)
    assert repository.migrate_receipt_photos() == 1
    assert repository.migrate_receipt_photos() == 0
    with Session(repository._engine) as session:
        row = session.get(_ExpenseReceiptRow, report['id'])
        assert row.image is None and row.public_id in receipt_cloud
        assert row.uploaded_at.day == 1
    assert employee.get(f"/expense-reports/{report['id']}/receipt").json()['url'].startswith('https://')


def test_existing_edit_history_survives_receipt_action_upgrade(client, location_and_staff):
    from database import Base
    from expenses import migrate_expense_reports

    location, employee, _ = location_and_staff
    original = employee.post('/expense-reports', json=payload(location)).json()
    path = f"/expense-reports/{original['id']}"
    edited = employee.put(path, json={**payload(location), 'amount': '60.00'}).json()
    previous_edit, = edited['history']
    repository = client.app_state['expense_repository']

    # Reproduce the schema from before receipt actions were introduced.
    with repository._engine.begin() as connection:
        connection.exec_driver_sql('ALTER TABLE expense_edits DROP COLUMN receipt_action')
    Base.metadata.create_all(repository._engine)
    migrate_expense_reports(repository._engine)
    migrate_expense_reports(repository._engine)

    response = employee.get(path)
    assert response.status_code == 200, response.text
    assert response.json()['history'] == [previous_edit]
    response = employee.get('/expense-reports')
    assert response.status_code == 200, response.text
    assert response.json()['reports'][0]['history'] == [previous_edit]

    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    response = employee.put(path, json={**payload(location), 'amount': '60.00', 'receipt_photo': photo})
    assert response.status_code == 200, response.text
    assert response.json()['history'][0] == previous_edit
    assert response.json()['history'][1]['receipt_action'] == 'added'
    assert employee.delete(path + '/receipt').status_code == 204
    history = employee.get(path).json()['history']
    assert history[0] == previous_edit
    assert [edit['receipt_action'] for edit in history] == [None, 'added', 'removed']


def test_database_failure_queues_new_upload_for_cleanup(client, location_and_staff, receipt_cloud, monkeypatch):
    from sqlalchemy.orm import Session
    from expenses import _ReceiptDeletionRow
    import receipt_storage
    location, employee, _ = location_and_staff
    report = employee.post('/expense-reports', json=payload(location)).json()
    repository = client.app_state['expense_repository']
    photo = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode()
    monkeypatch.setattr(receipt_storage, 'destroy', lambda public_id: False)
    with pytest.raises(RuntimeError):
        with repository._receipt_transaction() as session:
            repository._save_receipt(session, report['id'], photo)
            raise RuntimeError('Simulated transaction failure')
    public_id, = receipt_cloud
    with Session(repository._engine) as session:
        assert session.get(_ReceiptDeletionRow, public_id) is not None
    assert employee.get(f"/expense-reports/{report['id']}").json()['has_receipt'] is False
