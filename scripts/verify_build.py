#!/usr/bin/env python3
"""Verify exported mappings, installer identities and release archive integrity."""

import argparse
import ctypes
import ctypes.util
import hashlib
import json
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
import zipfile

from generate import ROOT, load_sources
from build import PLATFORMS
from build_windows import identifiers
from windows_layout import VK, render_tables

SCANCODES = [0x29, *range(0x02, 0x0e), *range(0x10, 0x1c), 0x2b,
             *range(0x1e, 0x29), *range(0x2c, 0x36), 0x39]
MAC_CODES = [50, 18, 19, 20, 21, 23, 22, 26, 28, 25, 29, 27, 24,
             12, 13, 14, 15, 17, 16, 32, 34, 31, 35, 33, 30, 42,
             0, 1, 2, 3, 5, 4, 38, 40, 37, 41, 39,
             6, 7, 8, 9, 11, 45, 46, 43, 47, 44, 49]
XKB_NAMES = ["TLDE", *[f"AE{i:02}" for i in range(1, 13)],
             *[f"AD{i:02}" for i in range(1, 13)], "BKSL",
             *[f"AC{i:02}" for i in range(1, 12)],
             *[f"AB{i:02}" for i in range(1, 11)], "SPCE"]
DEAD_XKB = {"overring": "abovering", "solidus": "stroke",
            "underdot": "belowdot", "overdot": "abovedot"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_klc(target, profile, layout):
    text = (target / "klc" / f'{profile["name"]}.klc').read_text(encoding="utf-8")
    require(f'LOCALEID\t"{profile["localeId"]}"' in text, "Wrong KLC locale")
    dead_codes = dict(re.findall(r"^DEADKEY (\w+)\s+// (\w+)", text, re.MULTILINE))
    require(len(dead_codes) == 16, "Missing KLC dead-key table")
    rows = {}
    section = text.split("LAYOUT\n", 1)[1].split("\nDEADKEY", 1)[0]
    for row in section.splitlines():
        if row.strip():
            fields = row.split("//", 1)[0].split()
            rows[int(fields[0], 16)] = fields[3:7]
    for scan, key in zip(SCANCODES, layout["keys"], strict=True):
        for layer, letter in enumerate(key["letters"]):
            token = rows[scan][layer]
            if letter.startswith("cdk:"):
                require(token.endswith("@") and dead_codes[token[:-1]] == letter[4:],
                        f'Wrong KLC dead key: {key["pos"]}/{layer}')
            else:
                actual = chr(int(token, 16)) if len(token) == 4 else token
                require(actual == letter, f'Wrong KLC letter: {key["pos"]}/{layer}')
    for name, source, expected in (
        ("acute", "a", "á"), ("grave", "e", "è"), ("circumflex", "a", "â"),
        ("diaeresis", "u", "ü"), ("tilde", "n", "ñ"), ("cedilla", "c", "ç"),
    ):
        code = next(code for code, dead in dead_codes.items() if dead == name)
        table = text.split(f"DEADKEY {code}\t", 1)[1].split("\nDEADKEY", 1)[0]
        require(re.search(rf"^{ord(source):04x}\s+{ord(expected):04x}\s", table,
                          re.MULTILINE), f"Wrong KLC composition: {name}")


def parse_keylayout(text):
    # Apple keylayout files contain control references forbidden by XML 1.0.
    def control_reference(match):
        value = int(match[1][1:], 16) if match[1].startswith("x") else int(match[1])
        return f"CONTROL_{value}" if value < 32 and value not in (9, 10, 13) else match[0]
    return ET.fromstring(re.sub(r"&#(x[0-9a-fA-F]+|[0-9]+);", control_reference, text))


def verify_mac(target, profile, layout):
    text = (target / "keylayout" / f'{profile["name"]}.keylayout').read_text(
        encoding="utf-8"
    )
    keyboard = parse_keylayout(text)
    require(keyboard.attrib["id"] == str(-int(profile["localeId"], 16)),
            "macOS keyboard ID is not locale-specific")
    maps = {int(node.attrib["index"]): {
        int(key.attrib["code"]): key for key in node
    } for node in keyboard.findall("./keyMapSet/keyMap")}
    actions = {node.attrib["id"]: node for node in keyboard.findall("./actions/action")}
    for code, key in zip(MAC_CODES, layout["keys"], strict=True):
        for layer, letter in enumerate(key["letters"]):
            node = maps[layer][code]
            if "action" in node.attrib:
                state = actions[node.attrib["action"]].find("./when[@state='none']")
            else:
                state = node
            actual = state.attrib.get("output")
            if letter.startswith("cdk:"):
                actual = state.attrib.get("next", "").replace("dead:", "cdk:", 1)
            require(actual == letter, f'Wrong macOS letter: {key["pos"]}/{layer}')


def verify_windows(target, profile):
    name = profile["name"]
    klc = (target / "klc" / f"{name}.klc").read_text(encoding="utf-8")
    generated = render_tables(klc)
    key_section = generated.split("static KeyChars key_chars[] = {\n", 1)[1].split("\n};", 1)[0]
    key_rows = re.findall(r"\{0x([0-9a-f]+), (\d+), \{([^}]+)\}\}", key_section)
    original_rows = klc.split("LAYOUT\n", 1)[1].split("\nDEADKEY", 1)[0]
    position = 0
    for line in original_rows.splitlines():
        fields = line.split("//", 1)[0].split()
        if not fields:
            continue
        _, virtual, caps, *layers = fields
        vk = VK[virtual] if virtual in VK else ord(virtual)
        actual_vk, actual_caps, values = key_rows[position]
        chars = [int(value, 16) for value in values.split(", ")]
        require(int(actual_vk, 16) == vk and int(actual_caps) == int(caps),
                "Wrong Windows virtual key or Caps Lock flag")
        accents = []
        for token, column in zip(layers, (0, 1, 4, 5), strict=True):
            dead = token.endswith("@")
            value = token.removesuffix("@")
            expected = (0xF000 if value == "-1" else
                        int(value, 16) if len(value) == 4 else ord(value))
            require(chars[column] == (0xF001 if dead else expected),
                    f"Wrong Windows character: {virtual}/{column}")
            accents.append(expected if dead else 0xF000)
        position += 1
        if any(value != 0xF000 for value in accents):
            accent_vk, _, values = key_rows[position]
            actual = [int(value, 16) for value in values.split(", ")]
            require(int(accent_vk, 16) == 0xFF and
                    [actual[index] for index in (0, 1, 4, 5)] == accents,
                    f"Wrong Windows dead-key accents: {virtual}")
            position += 1
    expected_dead = []
    for match in re.finditer(r"^DEADKEY ([0-9a-fA-F]+)\s*// [^\n]+\n(.*?)(?=^DEADKEY |^KEYNAME|^ENDKBD|\Z)",
                             klc, re.MULTILINE | re.DOTALL):
        accent = int(match[1], 16)
        for line in match[2].splitlines():
            fields = line.split("//", 1)[0].split()
            if fields:
                expected_dead.append(((accent << 16) | int(fields[0], 16), int(fields[1], 16)))
    dead_section = generated.split("static DeadKey dead_keys[] = {\n", 1)[1].split("\n};", 1)[0]
    actual_dead = [(int(pair, 16), int(result, 16)) for pair, result in
                   re.findall(r"\{0x([0-9a-f]+), 0x([0-9a-f]+), 0\}", dead_section)]
    require(actual_dead == expected_dead, "Wrong Windows dead-key composition table")
    msi = target / "installer" / f"{name}.msi"
    setup = target / "installer" / "setup.exe"
    require(setup.read_bytes()[:2] == b"MZ", "Missing Windows launcher")
    summary = subprocess.check_output(["msiinfo", "suminfo", str(msi)], text=True)
    require("Template: x64;1033" in summary, "Wrong Windows installer architecture")

    def rows(table):
        data = subprocess.check_output(["msiinfo", "export", str(msi), table], text=True)
        return [line.split("\t") for line in data.splitlines()[3:]]

    layout_id, klid = identifiers(profile)
    registry = rows("Registry")
    reg_values = {row[3]: row[4] for row in registry}
    require(set(reg_values) == {
        "Layout File", "Layout Id", "Layout Text", "Layout Display Name",
        "Layout Product Code",
    } and reg_values["Layout File"] == f"{name}.dll" and
        reg_values["Layout Id"] == layout_id and
        reg_values["Layout Text"] == f"US-Reformed Regional ({profile['locale']})" and
        reg_values["Layout Display Name"] == f"@%SystemRoot%\\system32\\{name}.dll,-1000" and
        re.fullmatch(r"\{[0-9A-F-]{36}\}", reg_values["Layout Product Code"]),
        "Wrong Windows layout registration")
    require(all(row[1] == "2" and row[2].lower().endswith(
        f"keyboard layouts\\{klid}\\") and row[5] == "Keyboard" for row in registry),
        "Wrong Windows registration location")
    components = {row[0]: row for row in rows("Component")}
    require(components["Keyboard"][2:4] == ["System64Folder", "256"] and
            components["Keyboard32"][2:4] == ["SystemFolder", "0"],
            "Missing native or WOW64 keyboard component")
    files = {row[0]: row for row in rows("File")}
    require(files["KeyboardDll"][1:3] == ["Keyboard", f"{name}.dll"] and
            files["KeyboardDll32"][1:3] == ["Keyboard32", f"{name}.dll"],
            "Missing keyboard DLLs")
    upgrades = {row[6]: row for row in rows("Upgrade")}
    require(upgrades["WIX_UPGRADE_DETECTED"][4] == "513" and
            upgrades["WIX_DOWNGRADE_DETECTED"][4] == "2", "Wrong upgrade rules")
    sequence = {row[0]: int(row[2]) for row in rows("InstallExecuteSequence")}
    require(sequence["FindRelatedProducts"] < sequence["CheckLayout"] <
            sequence["InstallInitialize"] < sequence["RemoveExistingProducts"] <
            sequence["InstallFinalize"], "Unsafe Windows installer action order")


class XkbVerifier:
    def __init__(self):
        library = ctypes.util.find_library("xkbcommon")
        if not library:
            raise RuntimeError("libxkbcommon is required to validate Linux exports")
        self.lib = ctypes.CDLL(library)
        functions = {
            "xkb_context_new": ([ctypes.c_int], ctypes.c_void_p),
            "xkb_context_include_path_append": (
                [ctypes.c_void_p, ctypes.c_char_p], ctypes.c_int),
            "xkb_keymap_new_from_string": (
                [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int],
                ctypes.c_void_p),
            "xkb_keymap_key_by_name": (
                [ctypes.c_void_p, ctypes.c_char_p], ctypes.c_uint32),
            "xkb_keymap_key_get_syms_by_level": (
                [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                 ctypes.POINTER(ctypes.POINTER(ctypes.c_uint32))], ctypes.c_int),
            "xkb_keysym_to_utf32": ([ctypes.c_uint32], ctypes.c_uint32),
            "xkb_keysym_from_name": ([ctypes.c_char_p, ctypes.c_int], ctypes.c_uint32),
            "xkb_keymap_unref": ([ctypes.c_void_p], None),
            "xkb_context_unref": ([ctypes.c_void_p], None),
        }
        for name, (args, result) in functions.items():
            function = getattr(self.lib, name)
            function.argtypes, function.restype = args, result

    def verify(self, target, profile, layout):
        lib = self.lib
        context = lib.xkb_context_new(0)
        require(context, "Cannot create XKB context")
        try:
            require(lib.xkb_context_include_path_append(
                context, str(target / "xkb").encode()
            ), "Cannot add XKB export path")
            name = profile["name"]
            source = (
                'xkb_keymap { xkb_keycodes { include "evdev+aliases(qwerty)" }; '
                f'xkb_types {{ include "complete+{name}" }}; '
                'xkb_compat { include "complete" }; '
                f'xkb_symbols {{ include "pc+{name}+inet(evdev)" }}; }};'
            )
            keymap = lib.xkb_keymap_new_from_string(context, source.encode(), 1, 0)
            require(keymap, f"Cannot compile XKB layout: {name}")
            try:
                for pos, key in zip(XKB_NAMES, layout["keys"], strict=True):
                    code = lib.xkb_keymap_key_by_name(keymap, pos.encode())
                    for layer, letter in enumerate(key["letters"]):
                        syms = ctypes.POINTER(ctypes.c_uint32)()
                        count = lib.xkb_keymap_key_get_syms_by_level(
                            keymap, code, 0, layer, ctypes.byref(syms)
                        )
                        require(count == 1, f"Missing XKB symbol: {pos}/{layer}")
                        if letter.startswith("cdk:"):
                            dead = letter[4:]
                            expected = lib.xkb_keysym_from_name(
                                f"dead_{DEAD_XKB.get(dead, dead)}".encode(), 0
                            )
                            actual = syms[0]
                        else:
                            expected, actual = ord(letter), lib.xkb_keysym_to_utf32(syms[0])
                        require(actual == expected, f"Wrong XKB symbol: {pos}/{layer}")
            finally:
                lib.xkb_keymap_unref(keymap)
        finally:
            lib.xkb_context_unref(context)


def verify(version):
    _, config = load_sources()
    directory = ROOT / "dist" / version
    expected_zips = {
        f'US-Reformed-Regional-{profile["locale"]}-{platform}-{version}.zip'
        for profile in config["profiles"]
        for platform in PLATFORMS
    } | {f"US-Reformed-Regional-docs-{version}.zip"}
    require({path.name for path in directory.glob("*.zip")} == expected_zips,
            "Release must contain one archive per locale and platform and one docs archive")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    require({profile["locale"] for profile in manifest["profiles"]}
            == {profile["locale"] for profile in config["profiles"]}, "Wrong manifest locales")
    require(manifest["version"] == version, "Wrong manifest version")
    checksums = {}
    for line in (directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, filename = line.split("  ", 1)
        require(filename not in checksums, "Duplicate checksum entry")
        checksums[filename] = digest
    require(set(checksums) == expected_zips | {"manifest.json"}, "Incomplete checksums")
    for filename, digest in checksums.items():
        require(hashlib.sha256((directory / filename).read_bytes()).hexdigest() == digest,
                f"Checksum mismatch: {filename}")
    for filename in expected_zips:
        with zipfile.ZipFile(directory / filename) as archive:
            require(archive.testzip() is None, f"Corrupted archive: {filename}")
            require("LICENSE" in archive.namelist(), "Missing license")
    xkb = XkbVerifier()
    for profile in config["profiles"]:
        locale, name = profile["locale"], profile["name"]
        layout = json.loads(
            (ROOT / "build/sources" / f"{locale}.json").read_text(encoding="utf-8")
        )
        target = ROOT / "build" / version / locale
        verify_klc(target, profile, layout)
        verify_windows(target, profile)
        verify_mac(target, profile, layout)
        xkb.verify(target, profile, layout)
        for script in target.rglob("*.sh"):
            text = script.read_text(encoding="utf-8")
            require("us-refor" not in text, f"Legacy name in installer: {script}")
            if re.search(r"^layout=", text, re.MULTILINE):
                require(f'layout="{name}"' in text, f"Wrong installer layout: {script}")
            subprocess.run(["sh", "-n", str(script)], check=True)
        for platform, formats in PLATFORMS.items():
            with zipfile.ZipFile(
                directory / f"US-Reformed-Regional-{locale}-{platform}-{version}.zip"
            ) as archive:
                entries = set(archive.namelist())
                required = {
                    "windows": ("installer/setup.exe", f"installer/{name}.msi",
                                f"klc/{name}.klc", f"pkl/layouts/{name}/layout.ini",
                                f"ahk/{name}.ahk"),
                    "macos": (f"keylayout/{name}.keylayout", "keylayout/install-user.sh"),
                    "linux": (f"xkb/symbols/{name}", "xkb/install-system.sh",
                              "xkb/scripts/install-xcompose.sh"),
                }[platform]
                for entry in (*required, f"sources/{locale}.json",
                              f"docs/layouts/{locale}.md"):
                    require(entry in entries, f"Missing export: {entry}")
                for other in set(PLATFORMS.values()) - {formats}:
                    require(not any(entry.startswith(fmt + "/")
                                    for fmt in other for entry in entries),
                            f"Unrelated platform export in {platform} archive")
                png = archive.read(f"images/{locale}.png")
                require(png[:8] == b"\x89PNG\r\n\x1a\n"
                        and struct.unpack(">II", png[16:24]) == (1384, 672),
                        f"Wrong PNG dimensions: {locale}")
                if platform == "linux":
                    require(archive.getinfo("xkb/install-system.sh").external_attr >> 16 & 0o111,
                            "Installer executable permission lost")
    print(f"Verified {len(config['profiles'])} regional exports and {len(expected_zips)} archives")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="preview")
    args = parser.parse_args()
    verify(args.version)
