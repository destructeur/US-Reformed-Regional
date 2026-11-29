"""Build x64 Windows keyboard installers with Linux cross-compilation tools."""

import hashlib
import json
import re
import struct
import subprocess
import uuid
from pathlib import Path
from xml.sax.saxutils import quoteattr

from generate import ROOT
from windows_layout import write_tables

NAMESPACE = uuid.UUID("0de85796-a780-43bb-90aa-8dc33a90473c")
SOURCE = ROOT / "scripts/windows"


def identifiers(profile):
    digest = hashlib.sha256(profile["name"].encode("ascii")).digest()
    layout_id = 0xC0 + int.from_bytes(digest[:2], "big") % 0x40
    langid = int(profile["localeId"], 16) & 0xFFFF
    return f"{layout_id:04x}", f"a{layout_id:03x}{langid:04x}"


def guid(name):
    return str(uuid.uuid5(NAMESPACE, name)).upper()


def installer_data(profile):
    layout_id, klid = identifiers(profile)
    values = {
        "EXPECTED_KLID": klid,
        "EXPECTED_ID": layout_id,
        "EXPECTED_DLL": f'{profile["name"]}.dll',
        "MSI_FILE": f'{profile["name"]}.msi',
        "LANGUAGE_LABEL": profile["label"],
        "LOCALE_NAME": profile["locale"],
    }
    return "".join(f'#define {name} L{json.dumps(value, ensure_ascii=True)}\n'
                   for name, value in values.items())


def windows_version(version):
    if version == "preview":
        return "0.0.0"
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-[a-zA-Z0-9.-]+)?", version)
    if not match:
        raise ValueError(f"Invalid Windows package version: {version}")
    parts = [int(x) for x in match.groups()]
    if parts[0] > 255 or parts[1] > 255 or parts[2] > 65535:
        raise ValueError("Windows Installer version must fit 255.255.65535")
    return ".".join(str(x) for x in parts)


def keyboard_rc_source(profile, version):
    name = profile["name"]
    locale = profile["locale"]
    display = f"US-Reformed Regional ({locale})"
    win_ver = windows_version(version)
    ver_csv = ",".join([*win_ver.split("."), "0"])
    escaped = display.replace("\\", "\\\\").replace('"', '""')
    return f"""#include <winver.h>

LANGUAGE 0x09, 0x01

STRINGTABLE
BEGIN
    1000 "{escaped}"
END

1 VERSIONINFO
FILEVERSION {ver_csv}
PRODUCTVERSION {ver_csv}
FILEFLAGSMASK 0x3fL
FILEFLAGS 0x0L
FILEOS 0x40004L
FILETYPE 0x2L
FILESUBTYPE 0x0L
BEGIN
    BLOCK "StringFileInfo"
    BEGIN
        BLOCK "040904b0"
        BEGIN
            VALUE "CompanyName", "US-Reformed-Regional contributors"
            VALUE "FileDescription", "{escaped}"
            VALUE "FileVersion", "{win_ver}.0"
            VALUE "InternalName", "{name}"
            VALUE "OriginalFilename", "{name}.dll"
            VALUE "ProductName", "{escaped}"
            VALUE "ProductVersion", "{win_ver}.0"
        END
    END
    BLOCK "VarFileInfo"
    BEGIN
        VALUE "Translation", 0x0409, 1200
    END
END
"""


def wix_source(profile, version, dll_hash):
    name = profile["name"]
    locale = profile["locale"]
    layout_id, klid = identifiers(profile)
    text = quoteattr(f'US-Reformed Regional ({locale})')
    display_name = quoteattr(f"@%SystemRoot%\\system32\\{name}.dll,-1000")
    product = guid(f"product:{name}:{version}:{dll_hash}")
    upgrade = guid(f"upgrade:{name}")
    component = guid(f"component:{name}")
    component32 = guid(f"component32:{name}")
    return f"""<?xml version="1.0" encoding="utf-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product Id="{product}" Name={text} Language="1033" Version="{windows_version(version)}"
           Manufacturer="US-Reformed-Regional contributors" UpgradeCode="{upgrade}">
    <Package InstallerVersion="500" Compressed="yes" InstallScope="perMachine" />
    <MajorUpgrade DowngradeErrorMessage="A newer version of this keyboard layout is installed." />
    <MediaTemplate EmbedCab="yes" />
    <Binary Id="CheckDll" SourceFile="check_install.dll" />
    <CustomAction Id="CheckLayout" BinaryKey="CheckDll" DllEntry="CheckLayout"
                  Execute="immediate" Return="check" />
    <InstallExecuteSequence>
      <Custom Action="CheckLayout" Before="InstallInitialize">1</Custom>
    </InstallExecuteSequence>
    <Directory Id="TARGETDIR" Name="SourceDir">
      <Directory Id="System64Folder">
        <Component Id="Keyboard" Guid="{component}" Win64="yes">
          <File Id="KeyboardDll" Source="{name}.dll" Name="{name}.dll" KeyPath="yes" />
          <RegistryKey Root="HKLM" Key="SYSTEM\\CurrentControlSet\\Control\\Keyboard Layouts\\{klid}">
            <RegistryValue Name="Layout File" Type="string" Value="{name}.dll" />
            <RegistryValue Name="Layout Text" Type="string" Value={text} />
            <RegistryValue Name="Layout Display Name" Type="string" Value={display_name} />
            <RegistryValue Name="Layout Id" Type="string" Value="{layout_id}" />
            <RegistryValue Name="Layout Product Code" Type="string" Value="{{{product}}}" />
          </RegistryKey>
        </Component>
      </Directory>
      <Directory Id="SystemFolder">
        <Component Id="Keyboard32" Guid="{component32}" Win64="no">
          <File Id="KeyboardDll32" Source="wow64/{name}.dll" Name="{name}.dll" KeyPath="yes" />
        </Component>
      </Directory>
    </Directory>
    <Feature Id="KeyboardFeature" Title={text} Level="1">
      <ComponentRef Id="Keyboard" /><ComponentRef Id="Keyboard32" />
    </Feature>
  </Product>
</Wix>
"""


def name_data_section(path):
    image = bytearray(path.read_bytes())
    if len(image) < 64 or image[:2] != b"MZ":
        raise ValueError("Invalid keyboard DLL DOS header")
    pe = struct.unpack_from("<I", image, 0x3c)[0]
    if pe + 24 > len(image) or image[pe:pe + 4] != b"PE\0\0":
        raise ValueError("Invalid keyboard DLL PE header")
    sections, optional_size = struct.unpack_from("<H12xH", image, pe + 6)
    optional = pe + 24
    table = optional + optional_size
    checksum = optional + 64
    if optional_size < 68 or table + sections * 40 > len(image):
        raise ValueError("Invalid keyboard DLL section table")
    matches = [table + i * 40 for i in range(sections)
               if image[table + i * 40:table + i * 40 + 8] == b".text\0\0\0"]
    if len(matches) != 1 or struct.unpack_from("<I", image, matches[0] + 36)[0] != 0x60000020:
        raise ValueError("Unexpected keyboard DLL code section")
    if any(image[table + i * 40:table + i * 40 + 8] == b".data\0\0\0" for i in range(sections)):
        raise ValueError("Duplicate keyboard DLL data section")
    image[matches[0]:matches[0] + 8] = b".data\0\0\0"
    struct.pack_into("<I", image, matches[0] + 36, 0x60000060)
    struct.pack_into("<I", image, checksum, 0)
    total = 0
    for offset in range(0, len(image), 2):
        word = image[offset] | ((image[offset + 1] if offset + 1 < len(image) else 0) << 8)
        total += word
        total = (total & 0xFFFF) + (total >> 16)
    total = (total & 0xFFFF) + (total >> 16)
    struct.pack_into("<I", image, checksum, total + len(image))
    path.write_bytes(image)


def build_keyboard(cc, output, include, architecture, resource):
    # win32k loads keyboard DLLs as native images; writable sections can prevent activation.
    prefix = cc.removesuffix("gcc")
    res_obj = output.with_suffix(".res")
    subprocess.run([prefix + "windres", "-O", "coff", str(resource), "-o", str(res_obj)],
                   check=True)
    flags = ["-shared", "-nostdlib", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
             "-Wl,--entry,0,--subsystem,native,--disable-dynamicbase,--disable-nxcompat",
             f"-Wl,-T,{SOURCE / 'keyboard.ld'}", "-Wl,--no-insert-timestamp",
             "-Wall", "-Wextra", "-Werror", "-O2", f"-I{include}"]
    if architecture == "pei-x86-64":
        flags.append("-Wl,--disable-high-entropy-va")
    else:
        flags.extend(["-DBUILD_WOW6432", "-Wl,--kill-at"])
    subprocess.run([cc, *flags, str(SOURCE / "keyboard.c"), str(res_obj), "-o", str(output)],
                   check=True)
    res_obj.unlink()
    subprocess.run([prefix + "objcopy", "--set-section-flags",
                    ".text=alloc,load,readonly,code,contents", str(output)], check=True)
    # BFD forces a section named .data writable, so rename it after setting its flags.
    name_data_section(output)
    headers = subprocess.check_output([prefix + "objdump", "-f", "-p", "-h", str(output)],
                                      text=True)
    sections = re.findall(r"^\s+\d+\s+(\.\S+)\s+[^\n]+\n\s+([^\n]+)", headers, re.MULTILINE)
    if (f"file format {architecture}" not in headers or
            not re.search(r"AddressOfEntryPoint\s+0+\s*$", headers, re.MULTILINE) or
            not re.search(r"Subsystem\s+0*1\s+\(NT native\)", headers) or
            not re.search(r"DllCharacteristics\s+0+\s*$", headers, re.MULTILINE) or
            not re.search(r"Ordinal Base\s+1\s*$", headers, re.MULTILINE) or
            not re.search(r"^\s*\[\s*0\]\s+KbdLayerDescriptor$", headers, re.MULTILINE) or
            "DLL Name:" in headers or
            [name for name, _ in sections] != [".data", ".edata", ".rsrc", ".reloc"] or
            any("READONLY" not in flags for _, flags in sections)):
        raise ValueError(f"Invalid native keyboard DLL: {output}")


def build_windows(target, profile, version):
    name = profile["name"]
    output = target / "installer"
    output.mkdir()
    write_tables(target / "klc" / f"{name}.klc", output / "layout_data.h")
    (output / "installer_data.h").write_text(installer_data(profile), encoding="utf-8")
    resource = output / f"{name}.rc"
    resource.write_text(keyboard_rc_source(profile, version), encoding="utf-8")
    cc = "x86_64-w64-mingw32-gcc"
    common = [cc, "-Wall", "-Wextra", "-Werror", "-O2", "-Wl,--no-insert-timestamp",
              f"-I{output}"]
    dll = output / f"{name}.dll"
    build_keyboard(cc, dll, output, "pei-x86-64", resource)
    (output / "wow64").mkdir()
    dll32 = output / "wow64" / f"{name}.dll"
    build_keyboard("i686-w64-mingw32-gcc", dll32, output, "pei-i386", resource)
    subprocess.run(common + ["-shared", str(SOURCE / "check_install.c"), "-lmsi", "-ladvapi32",
                            "-o", str(output / "check_install.dll")], check=True)
    subprocess.run(common + ["-municode", "-mwindows", str(SOURCE / "installer.c"), "-lshell32",
                            "-o", str(output / "setup.exe")], check=True)
    wix = output / "installer.wxs"
    wix.write_text(wix_source(profile, version,
                              hashlib.sha256(dll.read_bytes() + dll32.read_bytes()).hexdigest()),
                   encoding="utf-8")
    msi = f"{name}.msi"
    result = subprocess.run(["wixl", "-a", "x64", "-o", msi, wix.name], cwd=output,
                            check=True, capture_output=True, text=True)
    if result.stderr.strip():
        raise ValueError(f"wixl reported warnings: {result.stderr}")
    upgrade = subprocess.check_output(["msiinfo", "export", msi, "Upgrade"], cwd=output, text=True)
    lines = upgrade.splitlines()
    matching = [i for i, line in enumerate(lines) if line.endswith("\tWIX_UPGRADE_DETECTED")]
    if len(matching) != 1:
        raise ValueError("Unexpected MSI upgrade table")
    fields = lines[matching[0]].split("\t")
    if len(fields) != 7 or fields[4] != "1":
        raise ValueError("Unexpected MSI upgrade attributes")
    fields[4] = "513"
    lines[matching[0]] = "\t".join(fields)
    (output / "upgrade.idt").write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    subprocess.run([
        "msibuild", msi, "-i", "upgrade.idt",
        "-q", "UPDATE `InstallExecuteSequence` SET `Sequence` = 1501 WHERE `Action` = 'RemoveExistingProducts'",
    ], cwd=output, check=True)
    for generated in ("layout_data.h", "installer_data.h", "installer.wxs",
                      "check_install.dll", "upgrade.idt", f"{name}.dll"):
        (output / generated).unlink()
    dll32.unlink()
    (output / "wow64").rmdir()
