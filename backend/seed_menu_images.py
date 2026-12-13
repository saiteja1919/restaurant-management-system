"""Populate missing dish photos from Wikimedia Commons into Cloudinary.

Run explicitly with .venv/bin/python seed_menu_images.py. Records attribution
and backs up the database before updates; never overwrites existing photos.
"""
import json
import html
import re
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from images import image_upload_signature

ROOT = Path(__file__).resolve().parent


def fetch_json(url, data=None):
    command = ["curl", "-fsSL", "--max-time", "90", "--retry", "2", url]
    if data is not None:
        command += ["--data-binary", "@-", "-H", "Content-Type: application/x-www-form-urlencoded"]
    result = subprocess.run(command, input=urlencode(data) if data else None,
                            text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"Remote image request failed: {result.stderr.strip()[:160]}")
    return json.loads(result.stdout)


def commons(**params):
    return fetch_json("https://commons.wikimedia.org/w/api.php?" + urlencode({"action": "query", "format": "json", **params}))


def write_credits(sources):
    def plain(value):
        return html.escape(html.unescape(re.sub(r"<[^>]*>", "", value)))
    entries = []
    for source in sources:
        metadata = source["metadata"]
        artist = plain(metadata.get("Artist", {}).get("value", "See source"))
        license_name = plain(metadata.get("LicenseShortName", {}).get("value", "See source"))
        entries.append(f'<li><a href="{html.escape(source["source"], quote=True)}">{html.escape(source["name"])}</a> — {artist}. {license_name}. Resized for display; reference photo.</li>')
    destination = ROOT.parent / "frontend" / "public" / "image-credits.html"
    destination.write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Menu photo credits</title><body><h1>Menu photo credits</h1><p>Reference photos from Wikimedia Commons, not photographs of this restaurant’s dishes. Follow each source link for the original photo and license terms.</p><ul>' + "".join(entries) + '</ul></body></html>')


def main():
    image_upload_signature()  # Validate configuration before any changes.
    connection = sqlite3.connect(ROOT / "restaurants.sqlite3")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = ROOT / f"restaurants.before-images-{stamp}.sqlite3"
    with sqlite3.connect(backup) as copy:
        connection.backup(copy)
    manifest_path = ROOT / "menu-image-sources.json"
    sources = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    aliases = {"Veg Thali": "Vegetarian thali", "Poha": "Poha food", "Upma": "Upma food", "Chicken Biryani": 'intitle:"Traditional chicken biryani"'}
    rows = connection.execute("SELECT id,name FROM menu_items WHERE image_url IS NULL OR image_url = ''").fetchall()
    for item_id, name in rows:
        if name.casefold().startswith("test"):
            print(f"Skipped ambiguous test item: {name}", flush=True)
            continue
        try:
            results = commons(list="search", srnamespace=6, srsearch=aliases.get(name, name), srlimit=5)["query"]["search"]
            selected = None
            for result in results:
                page = next(iter(commons(titles=result["title"], prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=1200)["query"]["pages"].values()))
                info = page.get("imageinfo", [{}])[0]
                metadata = info.get("extmetadata", {})
                license_name = metadata.get("LicenseShortName", {}).get("value", "")
                if license_name and any(tag in license_name.upper() for tag in ("CC BY", "CC0", "PUBLIC DOMAIN")) and urlsplit(info.get("url", "")).path.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                    selected = (result["title"], info, metadata)
                    break
            if not selected:
                print(f"No reusable photo found: {name}", flush=True)
                continue
            title, info, metadata = selected
            signed = image_upload_signature()
            uploaded = fetch_json(signed.upload_url, {
                **signed.params, "api_key": signed.api_key, "signature": signed.signature,
                "file": info.get("thumburl", info["url"]),
            })
            url = uploaded["secure_url"]
            sources.append({"item_id": item_id, "name": name, "title": title,
                            "source": info["descriptionurl"], "image_url": url,
                            "public_id": uploaded["public_id"], "metadata": metadata})
            manifest_path.write_text(json.dumps(sources, indent=2))
            connection.execute("UPDATE menu_items SET image_url=? WHERE id=? AND (image_url IS NULL OR image_url='')", (url, item_id))
            connection.commit()
            print(f"Added image: {name}", flush=True)
        except Exception as error:
            print(f"Could not upload image: {name} ({type(error).__name__})", flush=True)
            if isinstance(error, RuntimeError):
                print(str(error), flush=True)
    connection.close()
    write_credits(sources)


if __name__ == "__main__":
    main()
