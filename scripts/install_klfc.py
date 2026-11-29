#!/usr/bin/env python3
"""Install the pinned Linux KLFC binary locally, after verifying its checksum."""

import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

VERSION = "1.5.7"
SHA256 = "712851d448beb2301cd60f6c04a557f007eb59731fb481e41f7755b41da4f519"
URL = (
    f"https://github.com/39aldo39/klfc/releases/download/v{VERSION}/"
    f"klfc-linux-amd64-v{VERSION}.zip"
)
ROOT = Path(__file__).resolve().parents[1]


def install():
    request = urllib.request.Request(URL, headers={"User-Agent": "US-Reformed-Regional"})
    with urllib.request.urlopen(request, timeout=120) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != SHA256:
        raise ValueError("KLFC archive checksum mismatch; refusing to execute it")
    destination = ROOT / ".tools/klfc"
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        for filename in ("klfc", "LICENSE.txt"):
            (destination / filename).write_bytes(zipped.read(filename))
    (destination / "klfc").chmod(0o755)
    print(destination / "klfc")


if __name__ == "__main__":
    install()
