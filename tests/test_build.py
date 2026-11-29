import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build import make_zip, normalise_exports


class ExportPackagingTest(unittest.TestCase):
    def test_correct_mac_ansi_key_unique_id_and_remove_pkl_timestamp(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            (target / "keylayout").mkdir()
            (target / "pkl/layouts/urfrca").mkdir(parents=True)
            mac = target / "keylayout/urfrca.keylayout"
            mac.write_text(
                '<keyboard id="-1337">' + '<key code="10" />' * 8 + "</keyboard>",
                encoding="utf-8",
            )
            pkl = target / "pkl/layouts/urfrca/layout.ini"
            pkl.write_text("localeid = 00000c0c\ngenerated_at = today\n", encoding="utf-8")
            normalise_exports(target, {"name": "urfrca", "localeId": "00000c0c"})
            self.assertEqual(mac.read_text().count('code="50"'), 8)
            self.assertIn('id="-3084"', mac.read_text())
            self.assertEqual(pkl.read_text(), "localeid = 00000c0c\n")
            with self.assertRaisesRegex(ValueError, "ANSI correction"):
                normalise_exports(target, {"name": "urfrca", "localeId": "00000c0c"})

    def test_archives_are_deterministic_and_keep_installer_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script, document = root / "install.sh", root / "README.md"
            script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            document.write_text("Documentation", encoding="utf-8")
            files = [(script, "xkb/install.sh"), (document, "README.md")]
            first, second = root / "first.zip", root / "second.zip"
            make_zip(first, files)
            make_zip(second, list(reversed(files)))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertEqual(archive.getinfo("xkb/install.sh").external_attr >> 16,
                                 0o100755)
                self.assertEqual(archive.getinfo("README.md").external_attr >> 16,
                                 0o100644)
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                make_zip(root / "duplicate.zip", files + files)


if __name__ == "__main__":
    unittest.main()
