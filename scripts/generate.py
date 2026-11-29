#!/usr/bin/env python3
"""Generate KLFC inputs, keyboard diagrams and Markdown from one set of profiles."""

import argparse
import copy
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEAD_LABELS = {
    "grave": "◌̀", "tilde": "◌̃", "doubleacute": "◌̋", "currency": "¤",
    "caron": "◌̌", "circumflex": "◌̂", "cedilla": "◌̧", "ogonek": "◌̨",
    "breve": "◌̆", "overring": "◌̊", "macron": "◌̄", "acute": "◌́",
    "diaeresis": "◌̈", "underdot": "◌̣", "overdot": "◌̇", "solidus": "◌̷",
}
DEAD_SHAPES = {
    "grave": '<path d="M8 3 15 8"/>',
    "tilde": '<path d="M5 7C8 0 15 11 19 4"/>',
    "doubleacute": '<path d="M5 8 10 2M12 8 17 2"/>',
    "currency": '<circle cx="12" cy="18" r="5"/>'
                '<path d="M8 14 5 11M16 14 19 11M8 22 5 25M16 22 19 25"/>',
    "caron": '<path d="M6 2 12 8 18 2"/>',
    "circumflex": '<path d="M6 8 12 2 18 8"/>',
    "cedilla": '<path d="M13 25 10 28C17 27 17 33 11 32"/>',
    "ogonek": '<path d="M16 24C8 31 12 35 18 31"/>',
    "breve": '<path d="M6 3Q12 11 18 3"/>',
    "overring": '<circle cx="12" cy="4" r="3"/>',
    "macron": '<path d="M6 5H18"/>',
    "acute": '<path d="M9 8 16 2"/>',
    "diaeresis": '<circle cx="8" cy="4" r="1" fill="#fbbf24"/>'
                 '<circle cx="16" cy="4" r="1" fill="#fbbf24"/>',
    "underdot": '<circle cx="12" cy="30" r="1" fill="#fbbf24"/>',
    "overdot": '<circle cx="12" cy="4" r="1" fill="#fbbf24"/>',
    "solidus": '<path d="M5 28 19 9"/>',
}
ROWS = [
    [("~", 1), *[(p, 1) for p in "1234567890-+"], ("Backspace", 2)],
    [("Tab", 1.5), *[(p, 1) for p in "QWERTYUIOP[]"], ("\\", 1.5)],
    [("Caps", 1.75), *[(p, 1) for p in "ASDFGHJKL;'"], ("Enter", 2.25)],
    [("Shift", 2.25), *[(p, 1) for p in "ZXCVBNM,./"], ("Shift", 2.75)],
    [("Ctrl", 1.25), ("Win", 1.25), ("Alt", 1.25), ("Space", 6.25),
     ("AltGr", 1.25), ("Win", 1.25), ("Menu", 1.25), ("Ctrl", 1.25)],
]
BEGIN = "<!-- BEGIN GENERATED PROFILES -->"
END = "<!-- END GENERATED PROFILES -->"
SPACE_LABELS = {
    "\u00a0": ("NBSP", "No-break space", "U+00A0"),
    "\u202f": ("NNBSP", "Narrow no-break space", "U+202F"),
    "\u200b": ("ZWSP", "Zero-width space", "U+200B"),
}


def load_sources():
    base = json.loads((ROOT / "us-refor.json").read_text(encoding="utf-8"))
    config = json.loads((ROOT / "profiles.json").read_text(encoding="utf-8"))
    return base, config


def make_layout(base, config, profile):
    layout = copy.deepcopy(base)
    layout.update(
        name=profile["name"],
        fullName=f'US-Reformed Regional ({profile["locale"]})',
        localeId=profile["localeId"],
        company="US-Reformed-Regional contributors",
        description=profile["label"],
    )
    layout["singletonKeys"] = [["Alt_R", "AltGr"]]
    overrides = config["families"][profile["family"]] | profile["overrides"]
    keys = {key["pos"]: key for key in layout["keys"]}
    for pos, pair in overrides.items():
        if pos not in keys or len(pair) != 2 or any(len(c) != 1 for c in pair):
            raise ValueError(f'{profile["locale"]}: invalid AltGr pair at {pos}')
        keys[pos]["letters"] = keys[pos]["letters"][:2] + pair
    return layout


def uppercase(char):
    return "ẞ" if char == "ß" else char.upper()


def validate(base, profiles, layouts):
    locales, names = set(), set()
    base_keys = {key["pos"]: key["letters"] for key in base["keys"]}
    for profile, layout in zip(profiles, layouts, strict=True):
        locale, name = profile["locale"], profile["name"]
        if not re.fullmatch(r"[a-z]{2}-(?:[A-Z]{2}|[0-9]{3})", locale):
            raise ValueError(f"Invalid locale code: {locale}")
        if locale in locales or name in names:
            raise ValueError(f"Duplicate locale or layout name: {locale}")
        if not re.fullmatch(r"[a-z][a-z0-9]{0,7}", name):
            raise ValueError(f"Invalid Windows layout name: {name}")
        if not re.fullmatch(r"[0-9a-f]{8}", profile["localeId"]):
            raise ValueError(f"Invalid Windows LCID: {locale}")
        locales.add(locale)
        names.add(name)
        keys = {key["pos"]: key["letters"] for key in layout["keys"]}
        if len(keys) != len(layout["keys"]) or keys.keys() != base_keys.keys():
            raise ValueError(f"{locale}: printable positions changed")
        for pos, letters in keys.items():
            if letters[:2] != base_keys[pos][:2]:
                raise ValueError(f"{locale}: US base changed at {pos}")
            for layer, letter in enumerate(base_keys[pos]):
                if letter.startswith("cdk:") and letters[layer] != letter:
                    raise ValueError(f"{locale}: dead key changed at {pos}")
        if layout["customDeadKeys"] != base["customDeadKeys"]:
            raise ValueError(f"{locale}: dead-key compositions changed")
        direct_positions = {}
        for pos, letters in keys.items():
            for letter in letters[2:]:
                if letter.startswith("cdk:"):
                    continue
                if letter in direct_positions:
                    raise ValueError(
                        f"{locale}: duplicate direct character {letter!r} at "
                        f"{direct_positions[letter]} and {pos}"
                    )
                direct_positions[letter] = pos
        direct = set(direct_positions)
        required = set(profile["required"])
        required |= {uppercase(c) for c in required}
        if missing := required - direct:
            raise ValueError(f"{locale}: missing direct characters: {sorted(missing)}")


def display(letter):
    if letter.startswith("cdk:"):
        return DEAD_LABELS[letter[4:]]
    return {" ": "Space", "\u00a0": "NBSP", "\u202f": "NNBSP",
            "\u200b": "ZWSP"}.get(letter, letter)


def text(x, y, value, size=18, color="#e2e8f0", anchor="start"):
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{color}" '
        f'text-anchor="{anchor}">{html.escape(value)}</text>'
    )


def space_label(x, baseline, letter):
    label, name, code = SPACE_LABELS[letter]
    width = 44 if label == "NNBSP" else 38
    description = f"{name} ({code})"
    return (
        f'<g role="img" aria-label="{description}"><title>{description}</title>'
        f'<rect x="{x - width:g}" y="{baseline - 13:g}" width="{width}" '
        'height="17" rx="4" fill="#164e63"/>'
        f'{text(x - width / 2, baseline, label, 11, "#e0f2fe", "middle")}</g>'
    )


def dead_symbol(x, baseline, name):
    label = html.escape(f"Dead key: {name} ({DEAD_LABELS[name]})", quote=True)
    circle = (
        '<circle cx="12" cy="19" r="6" stroke-dasharray="0.5 3.2"/>'
        if name != "currency" else ""
    )
    return (
        f'<g transform="translate({x - 24:g} {baseline - 26:g})" '
        f'data-dead-key="{name}" role="img" aria-label="{label}" '
        'fill="none" stroke="#fbbf24" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">'
        f"<title>{label}</title>{circle}{DEAD_SHAPES[name]}</g>"
    )


def render_svg(profile, layout):
    locale = profile["locale"]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1384" height="672" '
        'viewBox="0 0 1384 672" role="img" aria-labelledby="title description">',
        f'<title id="title">{html.escape(profile["label"])} — {locale}</title>',
        '<desc id="description">US QWERTY. Base at bottom left, Shift at top left, '
        'AltGr at bottom right, Shift+AltGr at top right. Orange symbols are '
        'dead keys. Dotted circles are placeholders, not output.</desc>',
        '<rect width="1384" height="672" rx="18" fill="#0f172a"/>',
        '<g font-family="FreeSans, DejaVu Sans, sans-serif">',
        text(32, 40, "US-Reformed Regional", 26, "#f8fafc"),
        text(32, 76, f'{locale}  |  {profile["label"]}', 23, "#38bdf8"),
        text(1352, 73, "Shift / Base: left     Shift+AltGr / AltGr: right",
             16, "#cbd5e1", "end"),
    ]
    keys = {key["pos"]: key["letters"] for key in layout["keys"]}
    for row_index, row in enumerate(ROWS):
        x, y = 32.0, 100 + row_index * 88
        for pos, units in row:
            width = units * 88 - 5
            is_key = pos in keys
            fill = "#1e293b" if is_key else "#172033"
            svg.append(
                f'<rect x="{x:g}" y="{y}" width="{width:g}" height="80" '
                f'rx="7" fill="{fill}" stroke="#475569"/>'
            )
            if is_key:
                for layer, letter in enumerate(keys[pos]):
                    right, top = layer >= 2, layer % 2 == 1
                    tx = x + width - 10 if right else x + 10
                    ty = y + 27 if top else y + 65
                    color = "#38bdf8" if right else "#cbd5e1"
                    if letter.startswith("cdk:"):
                        svg.append(dead_symbol(tx, ty, letter[4:]))
                        continue
                    if letter in SPACE_LABELS:
                        svg.append(space_label(tx, ty, letter))
                        continue
                    size = 17 if pos == "Space" else 21
                    svg.append(text(tx, ty, display(letter), size, color,
                                    "end" if right else "start"))
            else:
                svg.append(text(x + width / 2, y + 46, pos, 15, "#94a3b8", "middle"))
            x += units * 88
    svg.extend([
        text(32, 572, "Blue: AltGr   |   Orange: dead key, then a letter   |   Dotted circle: accent placeholder",
             17, "#38bdf8"),
        text(32, 606, "Direct characters: " + " ".join(profile["required"]), 20),
        text(32, 643, "NBSP = no-break space (U+00A0)  ·  NNBSP = narrow no-break space (U+202F)  ·  "
             "ZWSP = zero-width space (U+200B)", 15, "#94a3b8"),
        "</g></svg>\n",
    ])
    return "\n".join(svg)


def md_cell(letter):
    if not letter:
        return "—"
    if letter.startswith("cdk:"):
        return f'{display(letter)} (dead: {letter[4:]})'
    if letter in (" ", "\u00a0", "\u202f", "\u200b"):
        return {" ": "Space", "\u00a0": "NBSP (U+00A0)",
                "\u202f": "NNBSP (U+202F)", "\u200b": "ZWSP (U+200B)"}[letter]
    return html.escape(letter).replace("|", "&#124;")


def render_markdown(profile, layout):
    locale = profile["locale"]
    lines = [
        "<!-- Generated by scripts/generate.py; edit profiles.json instead. -->",
        f'# {profile["label"]} — {locale}', "",
        f'Locale Code: `{locale}`', "",
        f'![Keyboard layout {locale}](../../images/{locale}.svg)', "",
        profile["rationale"], "",
        "## Key mappings", "",
        "| US position | Base | Shift | AltGr | Shift+AltGr |",
        "|---|---|---|---|---|",
    ]
    for key in layout["keys"]:
        layers = (key["letters"] + [""] * 4)[:4]
        lines.append("| " + " | ".join(
            [md_cell(key["pos"])] + [md_cell(letter) for letter in layers]
        ) + " |")
    lines += [
        "", "See the [usage guide](../../README.md#usage) for dead-key composition",
        "and [installation](../../README.md#installation) for platform instructions.", "",
    ]
    return "\n".join(lines)


def artifacts(base, config):
    profiles = config["profiles"]
    layouts = [make_layout(base, config, profile) for profile in profiles]
    validate(base, profiles, layouts)
    outputs = {}
    table = [
        BEGIN, "",
        "| Locale Code | Variant | Mapping and diagram |",
        "|---|---|---|",
    ]
    for profile, layout in zip(profiles, layouts, strict=True):
        locale = profile["locale"]
        outputs[f"build/sources/{locale}.json"] = json.dumps(
            layout, ensure_ascii=False, indent=2
        ) + "\n"
        outputs[f"images/{locale}.svg"] = render_svg(profile, layout)
        outputs[f"docs/layouts/{locale}.md"] = render_markdown(profile, layout)
        table.append(
            f'| `{locale}` | {profile["label"]} | '
            f'[Details](docs/layouts/{locale}.md) · [Diagram](images/{locale}.svg) |'
        )
    table += ["", END]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if readme.count(BEGIN) != 1 or readme.count(END) != 1:
        raise ValueError("README must contain exactly one generated profile block")
    before, rest = readme.split(BEGIN)
    _, after = rest.split(END)
    outputs["README.md"] = before + "\n".join(table) + after
    return outputs


def generate(check=False, png=False):
    base, config = load_sources()
    outputs = artifacts(base, config)
    owned = [
        *ROOT.glob("images/*.svg"),
        *ROOT.glob("docs/layouts/*.md"),
    ]
    stale = [str(path.relative_to(ROOT)) for path in owned
             if str(path.relative_to(ROOT)) not in outputs]
    if stale:
        raise ValueError(f"Remove obsolete generated files: {', '.join(stale)}")
    changed = []
    for filename, content in outputs.items():
        path = ROOT / filename
        if check and filename.startswith("build/"):
            continue
        if not path.exists() or path.read_bytes() != content.encode("utf-8"):
            changed.append(filename)
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content.encode("utf-8"))
    if check and changed:
        raise ValueError("Generated files are stale; run scripts/generate.py:\n"
                         + "\n".join(changed))
    if png:
        import cairosvg
        directory = ROOT / "build/previews"
        directory.mkdir(parents=True, exist_ok=True)
        for profile in config["profiles"]:
            locale = profile["locale"]
            cairosvg.svg2png(
                bytestring=outputs[f"images/{locale}.svg"].encode("utf-8"),
                write_to=str(directory / f"{locale}.png"),
            )
    return outputs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Reject generated-file drift")
    parser.add_argument("--png", action="store_true", help="Also render build/previews PNGs")
    args = parser.parse_args()
    generate(check=args.check, png=args.png)
