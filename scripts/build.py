#!/usr/bin/env python3
"""Export and package all locales; never create a tag or a GitHub release."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from generate import ROOT, generate, load_sources
from build_windows import build_windows, identifiers, windows_version

FORMATS = ("xkb", "keylayout", "klc", "ahk", "pkl")
PLATFORMS = {
    "windows": ("installer", "klc", "ahk", "pkl"),
    "macos": ("keylayout",),
    "linux": ("xkb",),
}


def normalise_exports(target, profile):
    mac = target / "keylayout" / f'{profile["name"]}.keylayout'
    content = mac.read_text(encoding="utf-8")
    # KLFC 1.5.7 maps the grave key to the ISO-only virtual keycode 10.
    if 'code="50"' in content or content.count('<key code="10"') != 8:
        raise ValueError("Unexpected KLFC macOS keymaps; review the ANSI correction")
    content = content.replace('<key code="10"', '<key code="50"')
    if content.count('id="-1337"') != 1:
        raise ValueError("Unexpected KLFC macOS keyboard ID")
    content = content.replace('id="-1337"', f'id="-{int(profile["localeId"], 16)}"')
    mac.write_text(content, encoding="utf-8")
    pkl = target / "pkl/layouts" / profile["name"] / "layout.ini"
    content, count = re.subn(
        r"^generated_at = [^\n]*\n", "", pkl.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    if count != 1:
        raise ValueError("Unexpected KLFC PKL generation timestamp")
    pkl.write_text(content, encoding="utf-8")


def make_zip(path, files):
    names = set()
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for source, name in sorted(files, key=lambda item: item[1]):
            if name in names:
                raise ValueError(f"Duplicate archive entry: {name}")
            names.add(name)
            info = zipfile.ZipInfo(name, date_time=(2021, 1, 1, 0, 0, 0))
            executable = source.suffix == ".sh" or os.access(source, os.X_OK)
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, source.read_bytes())


def build(version, compiler):
    if not re.fullmatch(r"(?:preview|v\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?)", version):
        raise ValueError("Version must be preview or a tag such as v0.1.0")
    windows_version(version)
    generate(check=True)
    generate(png=True)
    actual = subprocess.check_output([str(compiler), "--version"], text=True).strip()
    if actual != "1.5.7":
        raise ValueError(f"Expected KLFC 1.5.7, found {actual}")
    _, config = load_sources()
    ids = [identifiers(profile)[0] for profile in config["profiles"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Windows keyboard layout IDs collide")
    output = ROOT / "dist" / version
    if version == "preview":
        for directory in (ROOT / "build/preview", ROOT / "dist/preview"):
            if directory.exists():
                shutil.rmtree(directory)
    output.mkdir(parents=True, exist_ok=False)
    docs = [
        (file, str(file.relative_to(ROOT)))
        for directory in ("docs", "images")
        for file in (ROOT / directory).rglob("*") if file.is_file()
    ]
    docs += [
        (ROOT / "build/previews" / f'{profile["locale"]}.png',
         f'images/{profile["locale"]}.png')
        for profile in config["profiles"]
    ]
    docs += [
        (ROOT / "build/sources" / f'{profile["locale"]}.json',
         f'sources/{profile["locale"]}.json')
        for profile in config["profiles"]
    ]
    docs += [(ROOT / filename, filename)
             for filename in ("README.md", "LICENSE", "profiles.json", "us-refor.json")]
    for profile in config["profiles"]:
        locale = profile["locale"]
        target = ROOT / "build" / version / locale
        if target.exists():
            raise ValueError(f"Build directory already exists: {target}; use a fresh version")
        target.mkdir(parents=True)
        command = [str(compiler), str(ROOT / "build/sources" / f"{locale}.json")]
        for fmt in FORMATS:
            command += [f"--{fmt}", str(target / fmt)]
        # An empty working directory prevents KLFC from reusing legacy installers.
        subprocess.run(command, check=True, cwd=target)
        normalise_exports(target, profile)
        if any(not (target / fmt).is_dir() or not any((target / fmt).rglob("*"))
               for fmt in FORMATS):
            raise ValueError(f"{locale}: an export is missing")
        build_windows(target, profile, version)
        for platform, formats in PLATFORMS.items():
            files = [(file, str(file.relative_to(target)))
                     for fmt in formats for file in (target / fmt).rglob("*")
                     if file.is_file()]
            make_zip(
                output / f"US-Reformed-Regional-{locale}-{platform}-{version}.zip",
                files + docs,
            )
    make_zip(output / f"US-Reformed-Regional-docs-{version}.zip", docs)
    manifest = {
        "version": version,
        "compiler": "klfc 1.5.7",
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "profiles": [
            {"locale": profile["locale"], "name": profile["name"],
             "localeId": profile["localeId"]}
            for profile in config["profiles"]
        ],
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    checksums = [
        f"{hashlib.sha256(file.read_bytes()).hexdigest()}  {file.name}\n"
        for file in sorted(output.iterdir()) if file.is_file()
    ]
    (output / "SHA256SUMS").write_text("".join(checksums), encoding="utf-8")
    print(f"Built {len(config['profiles'])} profiles for {len(PLATFORMS)} platforms in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="preview")
    parser.add_argument("--compiler", type=Path, default=ROOT / ".tools/klfc/klfc")
    args = parser.parse_args()
    build(args.version, args.compiler.resolve())
