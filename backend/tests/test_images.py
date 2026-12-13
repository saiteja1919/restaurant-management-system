import hashlib

from users import Role, UserInput


def test_upload_requires_configuration(client, monkeypatch):
    monkeypatch.delenv("CLOUDINARY_API_SECRET", raising=False)
    assert client.post("/images/upload-signature").status_code == 409


def test_signature_has_fixed_parameters_and_keeps_secret_private(client, monkeypatch):
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "test-cloud")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "test-key")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "private-secret")
    response = client.post("/images/upload-signature")
    assert response.status_code == 200
    body = response.json()
    assert body["upload_url"] == "https://api.cloudinary.com/v1_1/test-cloud/image/upload"
    assert body["params"]["allowed_formats"] == "jpg,jpeg,png,webp"
    assert body["params"]["overwrite"] == "false"
    payload = "&".join(f"{key}={value}" for key, value in sorted(body["params"].items()))
    assert body["signature"] == hashlib.sha256((payload + "private-secret").encode()).hexdigest()
    assert "private-secret" not in response.text
    assert client.post("/images/upload-signature").json()["params"]["public_id"] != body["params"]["public_id"]


def test_captain_cannot_authorize_uploads(client, sign_in):
    client.app_state["user_repository"].create_user(
        UserInput(name="Captain", username="captain", password="correct-horse", role=Role.CAPTAIN)
    )
    assert sign_in("captain").post("/images/upload-signature").status_code == 403


def test_anonymous_cannot_authorize_uploads(anonymous):
    assert anonymous.post("/images/upload-signature").status_code == 401
