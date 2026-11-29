import copy
import importlib.util
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "generate", Path(__file__).resolve().parents[1] / "scripts/generate.py"
)
generate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(generate)


class RegionalLayoutsTest(unittest.TestCase):
    def setUp(self):
        self.base, self.config = generate.load_sources()
        self.profiles = self.config["profiles"]
        self.layouts = [generate.make_layout(self.base, self.config, profile)
                        for profile in self.profiles]

    def test_exact_us_base_and_system_keys(self):
        expected = dict(zip(
            ["~", *"1234567890-+", *"QWERTYUIOP[]\\",
             *"ASDFGHJKL;'", *"ZXCVBNM,./", "Space"],
            zip("`1234567890-=qwertyuiop[]\\asdfghjkl;'zxcvbnm,./ ",
                '~!@#$%^&*()_+QWERTYUIOP{}|ASDFGHJKL:"ZXCVBNM<>? ',
                strict=True),
            strict=True,
        ))
        for layout in self.layouts:
            with self.subTest(locale=layout["localeId"]):
                self.assertEqual(
                    {key["pos"]: tuple(key["letters"][:2]) for key in layout["keys"]},
                    expected,
                )
                self.assertEqual(layout["singletonKeys"], [["Alt_R", "AltGr"]])

    def test_all_priority_letters_and_capitals_are_direct(self):
        generate.validate(self.base, self.profiles, self.layouts)
        for profile, layout in zip(self.profiles, self.layouts, strict=True):
            with self.subTest(locale=profile["locale"]):
                pairs = [key["letters"][2:] for key in layout["keys"]]
                for char in profile["required"]:
                    if char.isalpha():
                        self.assertIn([char, generate.uppercase(char)], pairs)

    def test_dead_keys_preserve_positions_and_compositions(self):
        expected = [
            (key["pos"], layer, letter)
            for key in self.base["keys"]
            for layer, letter in enumerate(key["letters"])
            if letter.startswith("cdk:")
        ]
        self.assertEqual(len(expected), 16)
        for layout in self.layouts:
            keys = {key["pos"]: key["letters"] for key in layout["keys"]}
            self.assertEqual(layout["customDeadKeys"], self.base["customDeadKeys"])
            for pos, layer, letter in expected:
                self.assertEqual(keys[pos][layer], letter)

    def test_expected_regional_tradeoffs(self):
        by_locale = {
            profile["locale"]: {key["pos"]: key["letters"][2:]
                                for key in layout["keys"]}
            for profile, layout in zip(self.profiles, self.layouts, strict=True)
        }
        for locale, expected in {
            "fr-CA": {"A": ["à", "À"], "O": ["ô", "Ô"], "P": ["œ", "Œ"]},
            "fr-FR": {"O": ["œ", "Œ"], "P": ["ô", "Ô"]},
            "fr-CH": {"F": ["ä", "Ä"], "O": ["ö", "Ö"], "U": ["ü", "Ü"]},
            "de-DE": {"A": ["ä", "Ä"], "S": ["ß", "ẞ"]},
            "pt-PT": {"A": ["á", "Á"], "T": ["ã", "Ã"]},
            "pt-BR": {"A": ["ã", "Ã"], "T": ["á", "Á"], "O": ["õ", "Õ"]},
        }.items():
            for pos, pair in expected.items():
                self.assertEqual(by_locale[locale][pos], pair)
        self.assertEqual(by_locale["fr-FR"], by_locale["fr-BE"])
        self.assertEqual(by_locale["es-ES"], by_locale["es-419"])
        for locale in ("es-ES", "es-419"):
            self.assertEqual(by_locale[locale]["1"][0], "¡")
            self.assertEqual(by_locale[locale]["/"][0], "¿")

    def test_regional_typography_and_reused_keys(self):
        by_locale = {
            profile["locale"]: {key["pos"]: key["letters"][2:]
                                for key in layout["keys"]}
            for profile, layout in zip(self.profiles, self.layouts, strict=True)
        }
        for locale in ("fr-CA", "fr-FR", "fr-BE", "fr-CH"):
            self.assertEqual(by_locale[locale][","], ["\u202f", "…"])
        for locale in ("es-ES", "es-419", "pt-PT", "pt-BR"):
            self.assertEqual(by_locale[locale][","], ["º", "ª"])
        for pos, pair in {"Q": ["„", "‚"], "Y": ["ú", "Ú"],
                          "3": ["³", "§"]}.items():
            self.assertEqual(by_locale["de-DE"][pos], pair)
        self.assertEqual(generate.display("\u202f"), "NNBSP")
        self.assertEqual(generate.md_cell("\u202f"), "NNBSP (U+202F)")

    def test_validator_rejects_base_deadkey_and_priority_regressions(self):
        for kind in ("base", "deadkey", "priority", "duplicate", "same-key"):
            layouts = copy.deepcopy(self.layouts)
            if kind == "base":
                layouts[0]["keys"][0]["letters"][0] = "x"
            elif kind == "deadkey":
                layouts[0]["keys"][0]["letters"][2] = "x"
            elif kind == "priority":
                key = next(key for key in layouts[0]["keys"] if key["pos"] == "A")
                key["letters"][2] = "x"
            elif kind == "duplicate":
                key = next(key for key in layouts[0]["keys"] if key["pos"] == ",")
                key["letters"][2] = "ç"
            else:
                key = next(key for key in layouts[0]["keys"] if key["pos"] == ",")
                key["letters"][3] = key["letters"][2]
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                generate.validate(self.base, self.profiles, layouts)

    def test_images_and_tables_include_every_printable_position(self):
        for profile, layout in zip(self.profiles, self.layouts, strict=True):
            with self.subTest(locale=profile["locale"]):
                svg = ET.fromstring(generate.render_svg(profile, layout))
                self.assertEqual(svg.attrib["viewBox"], "0 0 1384 672")
                texts = [node.text for node in svg.iter("{http://www.w3.org/2000/svg}text")]
                for key in layout["keys"]:
                    for letter in key["letters"]:
                        if not letter.startswith("cdk:"):
                            self.assertIn(generate.display(letter), texts)
                dead_symbols = {
                    node.attrib["data-dead-key"]: node
                    for node in svg.iter("{http://www.w3.org/2000/svg}g")
                    if "data-dead-key" in node.attrib
                }
                self.assertEqual(len(dead_symbols), 16)
                for name, node in dead_symbols.items():
                    self.assertIn(generate.DEAD_LABELS[name], node.attrib["aria-label"])
                    self.assertFalse(list(node.iter("{http://www.w3.org/2000/svg}text")))
                    self.assertTrue(list(node.iter("{http://www.w3.org/2000/svg}path"))
                                    or list(node.iter("{http://www.w3.org/2000/svg}circle")))
                markdown = generate.render_markdown(profile, layout)
                self.assertEqual(
                    len([line for line in markdown.splitlines() if line.startswith("| ")]),
                    len(layout["keys"]) + 1,
                )
                self.assertIn("&#124;", markdown)
                self.assertIn(f'Locale Code: `{profile["locale"]}`', markdown)

    def test_space_labels_fit_keys_and_have_accessible_descriptions(self):
        for profile, layout in zip(self.profiles, self.layouts, strict=True):
            with self.subTest(locale=profile["locale"]):
                svg = ET.fromstring(generate.render_svg(profile, layout))
                labels = [node for node in svg.iter("{http://www.w3.org/2000/svg}g")
                          if node.attrib.get("aria-label", "").endswith(
                              ("U+00A0)", "U+202F)", "U+200B)"))]
                expected = {generate.SPACE_LABELS[letter][2]
                            for key in layout["keys"] for letter in key["letters"]
                            if letter in generate.SPACE_LABELS}
                self.assertEqual(len(labels), len(expected))
                for node in labels:
                    self.assertTrue(any(code in node.attrib["aria-label"]
                                        for code in expected))
                    rect = node.find("{http://www.w3.org/2000/svg}rect")
                    self.assertLessEqual(float(rect.attrib["width"]), 44)
                    self.assertEqual(node.find("{http://www.w3.org/2000/svg}text")
                                     .attrib["font-size"], "11")
                    self.assertEqual(node.find("{http://www.w3.org/2000/svg}title").text,
                                     node.attrib["aria-label"])

    def test_generated_drift_is_detected_and_repaired(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text(
                generate.BEGIN + "\n" + generate.END, encoding="utf-8"
            )
            with patch.object(generate, "ROOT", root), patch.object(
                generate, "load_sources", return_value=(self.base, self.config)
            ):
                generate.generate()
                generate.generate(check=True)
                self.assertTrue((root / "build/sources/fr-CA.json").is_file())
                (root / "build/sources/fr-CA.json").unlink()
                generate.generate(check=True)
                (root / "images/fr-CA.svg").write_text("stale", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "images/fr-CA.svg"):
                    generate.generate(check=True)
                generate.generate()
                generate.generate(check=True)
                (root / "images/obsolete.svg").write_text("<svg/>", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "obsolete"):
                    generate.generate(check=True)


if __name__ == "__main__":
    unittest.main()
