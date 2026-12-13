"""Admin-only, fixed-parameter signatures for direct Cloudinary image uploads."""

import hashlib
import os
import time
import uuid
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


class ImageUploadSignature(BaseModel):
    upload_url: str
    api_key: str
    signature: str
    params: dict[str, str]


def image_upload_signature() -> ImageUploadSignature:
    cloud = os.environ.get("CLOUDINARY_CLOUD_NAME", "").strip()
    key = os.environ.get("CLOUDINARY_API_KEY", "").strip()
    secret = os.environ.get("CLOUDINARY_API_SECRET", "").strip()
    if not all((cloud, key, secret)):
        raise HTTPException(409, "Image uploads are not configured. Ask your administrator to configure Cloudinary.")
    params = {
        "timestamp": str(int(time.time())),
        "public_id": f"menu-images/{uuid.uuid4().hex}",
        "overwrite": "false",
        "allowed_formats": "jpg,jpeg,png,webp",
        "transformation": "c_limit,w_1600,h_1600",
    }
    payload = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    signature = hashlib.sha256((payload + secret).encode()).hexdigest()
    return ImageUploadSignature(
        upload_url=f"https://api.cloudinary.com/v1_1/{cloud}/image/upload",
        api_key=key, signature=signature, params=params,
    )
