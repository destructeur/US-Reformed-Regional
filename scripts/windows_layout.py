"""Generate native Windows keyboard tables from the KLFC KLC export."""

import re
from pathlib import Path

WCH_NONE = 0xF000
WCH_DEAD = 0xF001
VK = {
    "OEM_1": 0xBA, "OEM_PLUS": 0xBB, "OEM_COMMA": 0xBC, "OEM_MINUS": 0xBD,
    "OEM_PERIOD": 0xBE, "OEM_2": 0xBF, "OEM_3": 0xC0, "OEM_4": 0xDB,
    "OEM_5": 0xDC, "OEM_6": 0xDD, "OEM_7": 0xDE, "SPACE": 0x20,
}
SYSTEM_SCANS = {
    0x01: 0x1B, 0x0E: 0x08, 0x0F: 0x09, 0x1C: 0x0D, 0x1D: 0xA2,
    0x2A: 0xA0, 0x36: 0xA1, 0x37: 0x6A, 0x38: 0xA4, 0x3A: 0x14,
    0x45: 0x390, 0x46: 0x291, 0x47: 0xC24, 0x48: 0xC26, 0x49: 0xC21,
    0x4A: 0x6D, 0x4B: 0xC25, 0x4C: 0xC0C, 0x4D: 0xC27, 0x4E: 0x6B,
    0x4F: 0xC23, 0x50: 0xC28, 0x51: 0xC22, 0x52: 0xC2D, 0x53: 0xC2E,
    0x54: 0x2C, 0x56: 0xE2, 0x57: 0x7A, 0x58: 0x7B, 0x59: 0x0C,
    0x63: 0x2F, **{scan: 0x7C + scan - 0x64 for scan in range(0x64, 0x6F)},
    0x76: 0x87,
    **{scan: 0x70 + scan - 0x3B for scan in range(0x3B, 0x45)},
}
SPECIAL_KEYS = {
    0x03: (3, 3, 3, WCH_NONE), 0x08: (8, 8, 0x7F, WCH_NONE),
    0x09: (9, 9, WCH_NONE, WCH_NONE),
    0x0D: (13, 13, 10, WCH_NONE), 0x1B: (27, 27, 27, WCH_NONE),
    0xE2: (0x5C, 0x7C, 0x1C, WCH_NONE),
    0x6A: (42, 42, WCH_NONE, WCH_NONE), 0x6B: (43, 43, WCH_NONE, WCH_NONE),
    0x6D: (45, 45, WCH_NONE, WCH_NONE), 0x6E: (46, 46, WCH_NONE, WCH_NONE),
    0x6F: (47, 47, WCH_NONE, WCH_NONE),
    **{0x60 + n: (ord(str(n)),) * 2 + (WCH_NONE,) * 2 for n in range(10)},
}


def parse_klc(text):
    rows = []
    section = text.split("LAYOUT\n", 1)[1].split("\nDEADKEY", 1)[0]
    for line in section.splitlines():
        fields = line.split("//", 1)[0].split()
        if not fields:
            continue
        if len(fields) != 7:
            raise ValueError(f"Unexpected KLC row: {line}")
        scan, virtual, caps, *layers = fields
        virtual = VK[virtual] if virtual in VK else ord(virtual)
        rows.append((int(scan, 16), virtual, int(caps), layers))
    dead = {}
    dead_names = {}
    for match in re.finditer(r"^DEADKEY ([0-9a-fA-F]+)\s*// ([^\n]+)\n(.*?)(?=^DEADKEY |^KEYNAME|^ENDKBD|\Z)",
                             text, re.MULTILINE | re.DOTALL):
        code = int(match[1], 16)
        label = match[2].strip()
        transitions = []
        for line in match[3].splitlines():
            fields = line.split("//", 1)[0].split()
            if fields:
                if len(fields) != 2 or not all(re.fullmatch(r"[0-9a-fA-F]{4}", f) for f in fields):
                    raise ValueError(f"Unsupported dead-key transition: {line}")
                transitions.append(tuple(int(f, 16) for f in fields))
        if code in dead:
            raise ValueError(f"Duplicate dead key: {code:04x}")
        dead[code] = transitions
        dead_names[code] = label
    if len(rows) != 48 or len(dead) != 16:
        raise ValueError("Unexpected KLC key or dead-key count")
    return rows, dead, dead_names


def character(token):
    is_dead = token.endswith("@")
    value = token.removesuffix("@")
    if value == "-1":
        return WCH_NONE, None
    char = int(value, 16) if len(value) == 4 else ord(value)
    if char >= WCH_NONE:
        raise ValueError(f"Unsupported KLC character: {token}")
    return (WCH_DEAD, char) if is_dead else (char, None)


def render_tables(text):
    rows, dead, dead_names = parse_klc(text)
    scans = dict(SYSTEM_SCANS)
    table = []
    for scan, vk, caps, layers in rows:
        if scan in scans:
            raise ValueError(f"Duplicate scan code: {scan:x}")
        scans[scan] = vk
        pairs = [character(layer) for layer in layers]
        ctrl = vk - 0x40 if 0x41 <= vk <= 0x5A else {
            0xDB: 0x1B, 0xDC: 0x1C, 0xDD: 0x1D, 0x20: 0x20,
        }.get(vk, WCH_NONE)
        ctrl_shift = {0x32: 0, 0x36: 0x1E, 0xBD: 0x1F}.get(vk, WCH_NONE)
        chars = [pairs[0][0], pairs[1][0], ctrl, ctrl_shift, pairs[2][0], pairs[3][0]]
        accents = [pairs[0][1], pairs[1][1], None, None, pairs[2][1], pairs[3][1]]
        table.append((vk, caps, chars))
        if any(accent is not None for accent in accents):
            if any(accent is not None and accent not in dead for accent in accents):
                raise ValueError("Missing dead-key transition table")
            table.append((0xFF, 0, [a if a is not None else WCH_NONE for a in accents]))
    for vk, chars in SPECIAL_KEYS.items():
        table.append((vk, 0, [*chars, WCH_NONE, WCH_NONE]))
    table.append((0, 0, [0] * 6))
    scan_values = ", ".join(f"0x{scans.get(i, 0xFF):x}" for i in range(0x7f))
    lines = [f"static USHORT scan_codes[] = {{{scan_values}}};", "static KeyChars key_chars[] = {"]
    for vk, caps, chars in table:
        lines.append(f"  {{0x{vk:x}, {caps}, {{{', '.join(f'0x{x:04x}' for x in chars)}}}}},")
    lines += ["};", "static DeadKey dead_keys[] = {"]
    for accent, transitions in dead.items():
        for base, result in transitions:
            lines.append(f"  {{0x{accent:04x}{base:04x}, 0x{result:04x}, 0}},")
    lines += ["  {0, 0, 0},", "};", "static DeadKeyName dead_names[] = {"]
    for accent, label in dead_names.items():
        safe = label.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'  PTR(L"\\x{accent:04x}" L"{safe}"),')
    lines += ["  PTR(NULL),", "};", ""]
    return "\n".join(lines)


def write_tables(klc: Path, destination: Path):
    destination.write_text(render_tables(klc.read_text(encoding="utf-8")), encoding="utf-8")
