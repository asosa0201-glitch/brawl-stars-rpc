"""The version number, the patch notes, and getting newer versions from GitHub."""
import hashlib
import os
import re
import tempfile
from pathlib import Path

import requests

VERSION = "1.1"
REPO = "asosa0201-glitch/brawl-stars-rpc"

# Newest first. Add a new entry here for every release.
NOTES = [
    ("1.1", ["New: show your in-game profile picture on Discord instead of the brawler",
             "New: that switch has a 15 second cooldown, so nothing breaks",
             "New: update button, to get new versions from inside the app",
             "New: patch notes, and the version number on every screen",
             "Smoother button hover and cogwheel animations",
             "Fixed: Trunk's animation now plays",
             "Fixed: Gus's balloon is no longer cut off"]),
    ("1.0", ["First release"]),
]


def number(tag):
    """'v1.10' -> (1, 10), so that 1.10 counts as newer than 1.9."""
    return tuple(int(n) for n in re.findall(r"\d+", tag))


def check():
    """Details of a newer release, or None if this one is the latest."""
    r = requests.get(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=15,
                     headers={"User-Agent": "bs-presence"})
    r.raise_for_status()
    release = r.json()
    if number(release["tag_name"]) <= number(VERSION):
        return None
    for asset in release.get("assets", []):
        url, digest = asset.get("browser_download_url", ""), asset.get("digest") or ""
        if (url.startswith(f"https://github.com/{REPO}/releases/download/")
                and url.lower().endswith(".bat") and digest.startswith("sha256:")):
            lines = [re.sub(r"^[\s#>*-]+|[*`]", "", line).strip()
                     for line in (release.get("body") or "").splitlines()]
            return {"version": release["tag_name"].lstrip("vV"), "url": url,
                    "sha256": digest[7:], "notes": [line for line in lines if line]}
    return None


def download(info):
    """Fetch the new setup file and make sure it arrived exactly as published."""
    r = requests.get(info["url"], timeout=120, headers={"User-Agent": "bs-presence"})
    r.raise_for_status()
    if hashlib.sha256(r.content).hexdigest() != info["sha256"]:
        raise ValueError("The download did not match the release")
    path = Path(tempfile.mkdtemp()) / "Brawl Stars RPC Update.bat"
    path.write_bytes(r.content)
    return path


def run(path):
    os.startfile(path)  # Windows only, like the app itself
