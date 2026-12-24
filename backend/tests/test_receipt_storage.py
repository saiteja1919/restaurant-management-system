import pytest
from fastapi import HTTPException

import receipt_storage


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "receipt-test")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "1234")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "test-secret")


def test_upload_uses_authenticated_images(monkeypatch):
    captured = {}
    def upload(photo, **options):
        captured.update(options)
        return {"asset_id": "test"}
    monkeypatch.setattr(receipt_storage.cloudinary.uploader, "upload", upload)
    assert receipt_storage.upload("data:image/jpeg;base64,test")["asset_id"] == "test"
    assert captured["type"] == "authenticated"
    assert captured["resource_type"] == "image"
    assert captured["public_id"].startswith("expense-receipts/")
    assert captured["overwrite"] is False


def test_download_url_has_five_minute_expiry_and_authentication(monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    monkeypatch.setattr(receipt_storage.time, "time", lambda: 1000)
    url = receipt_storage.viewing_url("expense-receipts/test", "jpg")
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert query["expires_at"] == ["1300"]
    assert query["type"] == ["authenticated"]
    assert query["signature"]
    assert "test-secret" not in url


def test_deletion_requests_cache_invalidation(monkeypatch):
    captured = {}
    def destroy(public_id, **options):
        captured.update(options)
        return {"result": "ok"}
    monkeypatch.setattr(receipt_storage.cloudinary.uploader, "destroy", destroy)
    assert receipt_storage.destroy("expense-receipts/test")
    assert captured["invalidate"] is True
    assert captured["type"] == "authenticated"


def test_upload_error_does_not_expose_provider_credentials(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("sensitive provider details")
    monkeypatch.setattr(receipt_storage.cloudinary.uploader, "upload", fail)
    with pytest.raises(HTTPException) as error:
        receipt_storage.upload("data:image/jpeg;base64,test")
    assert error.value.status_code == 502
    assert "sensitive" not in error.value.detail
