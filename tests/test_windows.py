import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_windows import (build_keyboard, identifiers, installer_data, keyboard_rc_source,
                           name_data_section, windows_version, wix_source)
from generate import load_sources
from windows_layout import WCH_DEAD, WCH_NONE, character, parse_klc, render_tables


class WindowsLayoutTest(unittest.TestCase):
    def klc(self):
        scans = [0x29, *range(0x02, 0x0e), *range(0x10, 0x1c), 0x2b,
                 *range(0x1e, 0x29), *range(0x2c, 0x36), 0x39]
        rows = [f"{scan:02x} A 1 a A 00e0 00c0" for scan in scans]
        rows[0] = "29 OEM_3 0 ` 007e 00b4@ 0301"
        dead = [f"DEADKEY {code:04x}\t// accent\n0061 00e1\n0020 {code:04x}\n"
                for code in range(0x00b4, 0x00c4)]
        return "LAYOUT\n" + "\n".join(rows) + "\n" + "\n".join(dead) + "\nENDKBD\n"

    def test_dead_keys_and_modifier_columns(self):
        text = self.klc()
        rows, dead, dead_names = parse_klc(text)
        self.assertEqual(len(rows), 48)
        self.assertEqual(dead[0x00b4], [(0x61, 0xe1), (0x20, 0xb4)])
        self.assertEqual(dead_names[0x00b4], "accent")
        self.assertEqual(character("00b4@"), (WCH_DEAD, 0xb4))
        self.assertEqual(character("-1"), (WCH_NONE, None))
        result = render_tables(text)
        self.assertIn("{0xc0, 0, {0x0060, 0x007e, 0xf000, 0xf000, 0xf001, 0x0301}}", result)
        self.assertIn("{0xff, 0, {0xf000, 0xf000, 0xf000, 0xf000, 0x00b4, 0xf000}}", result)
        self.assertIn("{0x00b40061, 0x00e1, 0}", result)
        self.assertIn('PTR(L"\\x00b4" L"accent")', result)
        with self.assertRaisesRegex(ValueError, "Missing dead-key"):
            render_tables(text.replace("00b4@", "0301@"))

    def test_windows_versions_and_unique_stable_ids(self):
        self.assertEqual(windows_version("v1.2.3-rc1"), "1.2.3")
        self.assertEqual(windows_version("preview"), "0.0.0")
        for invalid in ("v256.0.0", "v1.256.0", "v1.1.65536", "1.0.0"):
            with self.assertRaises(ValueError):
                windows_version(invalid)
        profiles = load_sources()[1]["profiles"]
        ids = [identifiers(profile)[0] for profile in profiles]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(re.fullmatch(r"00[c-f][0-9a-f]", item) for item in ids))

    def test_us_control_keys_and_shift_scancodes(self):
        text = self.klc().replace("02 A 1 a A 00e0 00c0", "02 2 0 2 0040 -1 -1")
        text = text.replace("03 A 1 a A 00e0 00c0", "03 OEM_5 0 005c 007c -1 -1")
        result = render_tables(text)
        self.assertIn("{0x32, 0, {0x0032, 0x0040, 0xf000, 0x0000, 0xf000, 0xf000}}", result)
        self.assertIn("{0xdc, 0, {0x005c, 0x007c, 0x001c, 0xf000, 0xf000, 0xf000}}", result)
        scans = result.split("{", 1)[1].split("}", 1)[0].split(", ")
        self.assertEqual(int(scans[0x1d], 16), 0xA2)
        self.assertEqual(int(scans[0x2a], 16), 0xA0)
        self.assertEqual(int(scans[0x36], 16), 0xA1)
        self.assertEqual(int(scans[0x47], 16), 0xC24)

    @patch("build_windows.subprocess.check_output")
    @patch("build_windows.subprocess.run")
    @patch("build_windows.name_data_section")
    def test_refuse_keyboard_dll_with_writable_section(self, rename, run, check_output):
        headers = """file format pei-x86-64
AddressOfEntryPoint 00000000
Subsystem 00000001 (NT native)
DllCharacteristics 00000000
Ordinal Base 1
 [   0] KbdLayerDescriptor
  0 .data 00001000 00001000
                  CONTENTS, ALLOC, LOAD, READONLY, CODE
  1 .edata 00000100 00002000
                  CONTENTS, ALLOC, LOAD, READONLY, DATA
  2 .rsrc 00000200 00003000
                  CONTENTS, ALLOC, LOAD, READONLY, DATA
  3 .reloc 00000100 00004000
                  CONTENTS, ALLOC, LOAD, READONLY, DATA
"""
        with tempfile.TemporaryDirectory() as directory:
            dll = Path(directory) / "keyboard.dll"
            resource = Path(directory) / "keyboard.rc"
            resource.write_text("", encoding="utf-8")
            run.side_effect = lambda args, **kw: (
                Path(args[args.index("-o") + 1]).write_bytes(b"")
                if args[0].endswith("windres") else None
            )
            check_output.return_value = headers
            build_keyboard("x86_64-w64-mingw32-gcc", dll, Path("."), "pei-x86-64", resource)
            self.assertNotIn("-DBUILD_WOW6432", run.call_args_list[1].args[0])
            check_output.return_value = headers.replace("pei-x86-64", "pei-i386")
            build_keyboard("i686-w64-mingw32-gcc", dll, Path("."), "pei-i386", resource)
            self.assertIn("-DBUILD_WOW6432", run.call_args_list[4].args[0])
            check_output.return_value = headers.replace("READONLY, CODE", "CODE")
            with self.assertRaisesRegex(ValueError, "Invalid native keyboard DLL"):
                build_keyboard("x86_64-w64-mingw32-gcc", dll, Path("."), "pei-x86-64", resource)

    def test_display_name_resource_and_wix(self):
        profile = {"name": "urfrca", "locale": "fr-CA", "localeId": "00000c0c"}
        rc = keyboard_rc_source(profile, "preview")
        self.assertIn('1000 "US-Reformed Regional (fr-CA)"', rc)
        self.assertIn('VALUE "OriginalFilename", "urfrca.dll"', rc)
        wix = wix_source(profile, "preview", "0" * 64)
        self.assertIn('Name="Layout Display Name" Type="string" Value="@%SystemRoot%\\system32\\urfrca.dll,-1000"', wix)

    def test_installer_data_identifies_each_profile(self):
        for profile in load_sources()[1]["profiles"]:
            with self.subTest(locale=profile["locale"]):
                header = installer_data(profile)
                layout_id, klid = identifiers(profile)
                self.assertIn(f'#define EXPECTED_KLID L"{klid}"', header)
                self.assertIn(f'#define EXPECTED_ID L"{layout_id}"', header)
                self.assertIn(f'#define MSI_FILE L"{profile["name"]}.msi"', header)
                self.assertIn(f'#define LANGUAGE_LABEL L"{profile["label"]}"', header)
                self.assertIn(f'#define LOCALE_NAME L"{profile["locale"]}"', header)

    def test_name_data_section_preserves_readonly_code_and_updates_checksum(self):
        image = bytearray(512)
        image[:2] = b"MZ"
        struct.pack_into("<I", image, 0x3c, 0x80)
        image[0x80:0x84] = b"PE\0\0"
        struct.pack_into("<H", image, 0x86, 1)
        struct.pack_into("<H", image, 0x94, 0xF0)
        section = 0x80 + 24 + 0xF0
        image[section:section + 8] = b".text\0\0\0"
        struct.pack_into("<I", image, section + 36, 0x60000020)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "keyboard.dll"
            path.write_bytes(image)
            name_data_section(path)
            result = path.read_bytes()
            self.assertEqual(result[section:section + 8], b".data\0\0\0")
            self.assertEqual(struct.unpack_from("<I", result, section + 36)[0], 0x60000060)
            checksum_offset = 0x80 + 24 + 64
            stored = struct.unpack_from("<I", result, checksum_offset)[0]
            without_checksum = bytearray(result)
            struct.pack_into("<I", without_checksum, checksum_offset, 0)
            total = sum(struct.unpack("<256H", without_checksum))
            total = (total & 0xFFFF) + (total >> 16)
            total = (total & 0xFFFF) + (total >> 16)
            self.assertEqual(stored, total + len(result))
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                name_data_section(path)


if __name__ == "__main__":
    unittest.main()
