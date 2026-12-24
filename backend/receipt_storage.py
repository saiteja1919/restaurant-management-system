"""Authenticated receipt assets; delivery links are generated only after app authorization."""
import os
import re
import time
import uuid

import cloudinary
import cloudinary.uploader
import cloudinary.utils
from fastapi import HTTPException

import images  # Load the backend .env using the existing configuration convention.


def configure() -> None:
    values = [os.getenv(name, "").strip() for name in (
        "CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")]
    if not all(values):
        raise HTTPException(409, "Configure Cloudinary before uploading receipt photos.")
    cloudinary.config(cloud_name=values[0], api_key=values[1], api_secret=values[2], secure=True)


def upload(photo: str) -> dict:
    configure()
    try:
        asset = cloudinary.uploader.upload(
            photo, public_id=f"expense-receipts/{uuid.uuid4().hex}",
            resource_type="image", type="authenticated", overwrite=False,
            allowed_formats=["jpg", "jpeg"], timeout=30,
        )
        # Upload responses may contain a permanent delivery signature. Store an
        # unsigned reference; viewing always uses a separately generated expiry.
        if "secure_url" in asset:
            asset["secure_url"] = re.sub(r"/s--[^/]+--/", "/", asset["secure_url"])
        return asset
    except Exception:
        raise HTTPException(502, "Receipt upload failed. Your existing receipt is unchanged; please retry.") from None


def viewing_url(public_id: str, image_format: str) -> str:
    configure()
    return cloudinary.utils.private_download_url(
        public_id, image_format, resource_type="image", type="authenticated",
        expires_at=int(time.time()) + 300, attachment=False,
    )


def destroy(public_id: str) -> bool:
    configure()
    result = cloudinary.uploader.destroy(
        public_id, resource_type="image", type="authenticated", invalidate=True, timeout=5,
    )
    return result.get("result") in ("ok", "not found")
