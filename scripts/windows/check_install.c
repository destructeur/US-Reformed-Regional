#include <windows.h>
#include <msi.h>
#include <msiquery.h>
#include <wchar.h>

#include "installer_data.h"

static UINT fail(MSIHANDLE install, const WCHAR *message) {
    MSIHANDLE record = MsiCreateRecord(1);
    if (record) {
        MsiRecordSetStringW(record, 0, message);
        MsiProcessMessage(install, INSTALLMESSAGE_ERROR, record);
        MsiCloseHandle(record);
    }
    return ERROR_INSTALL_FAILURE;
}

static int property_set(MSIHANDLE install, const WCHAR *name) {
    WCHAR value[2];
    DWORD size = 2;
    UINT status = MsiGetPropertyW(install, name, value, &size);
    return status == ERROR_MORE_DATA || (status == ERROR_SUCCESS && size > 0);
}

static int file_available(UINT (WINAPI *directory)(LPWSTR, UINT)) {
    WCHAR target[MAX_PATH + 1];
    UINT size = directory(target, MAX_PATH);
    if (!size || size >= MAX_PATH || wcslen(target) + wcslen(EXPECTED_DLL) + 2 > MAX_PATH)
        return 0;
    wcscat(target, L"\\");
    wcscat(target, EXPECTED_DLL);
    if (GetFileAttributesW(target) != INVALID_FILE_ATTRIBUTES) return 0;
    return GetLastError() == ERROR_FILE_NOT_FOUND;
}

__declspec(dllexport) UINT __stdcall CheckLayout(MSIHANDLE install) {
    SYSTEM_INFO system;
    GetNativeSystemInfo(&system);
    if (system.wProcessorArchitecture != PROCESSOR_ARCHITECTURE_AMD64)
        return fail(install, L"This keyboard layout supports x64 Windows only.");
    const WCHAR *path = L"SYSTEM\\CurrentControlSet\\Control\\Keyboard Layouts";
    HKEY layouts;
    LONG status = RegOpenKeyExW(HKEY_LOCAL_MACHINE, path, 0, KEY_READ, &layouts);
    if (status != ERROR_SUCCESS) return fail(install, L"Cannot inspect installed keyboard layouts.");

    int registered = 0;
    DWORD index = 0;
    WCHAR name[256];
    for (;;) {
        DWORD length = sizeof(name) / sizeof(*name);
        status = RegEnumKeyExW(layouts, index++, name, &length, NULL, NULL, NULL, NULL);
        if (status == ERROR_NO_MORE_ITEMS) break;
        if (status != ERROR_SUCCESS) {
            RegCloseKey(layouts);
            return fail(install, L"Cannot enumerate installed keyboard layouts.");
        }
        HKEY key;
        status = RegOpenKeyExW(layouts, name, 0, KEY_READ, &key);
        if (status != ERROR_SUCCESS) {
            RegCloseKey(layouts);
            return fail(install, L"Cannot inspect an installed keyboard layout.");
        }
        WCHAR file[256] = L"", id[64] = L"";
        DWORD bytes = sizeof(file), type;
        status = RegQueryValueExW(key, L"Layout File", NULL, &type, (BYTE *)file, &bytes);
        if (status != ERROR_SUCCESS && status != ERROR_FILE_NOT_FOUND) {
            RegCloseKey(key); RegCloseKey(layouts);
            return fail(install, L"Cannot read a keyboard layout file name.");
        }
        if (status == ERROR_SUCCESS && (type != REG_SZ || bytes < sizeof(WCHAR) ||
            bytes % sizeof(WCHAR) || file[bytes / sizeof(WCHAR) - 1] != 0)) {
            RegCloseKey(key); RegCloseKey(layouts);
            return fail(install, L"Invalid keyboard layout file name.");
        }
        bytes = sizeof(id);
        status = RegQueryValueExW(key, L"Layout Id", NULL, &type, (BYTE *)id, &bytes);
        if (status != ERROR_SUCCESS && status != ERROR_FILE_NOT_FOUND) {
            RegCloseKey(key); RegCloseKey(layouts);
            return fail(install, L"Cannot read a keyboard layout identifier.");
        }
        if (status == ERROR_SUCCESS && (type != REG_SZ || bytes < sizeof(WCHAR) ||
            bytes % sizeof(WCHAR) || id[bytes / sizeof(WCHAR) - 1] != 0)) {
            RegCloseKey(key); RegCloseKey(layouts);
            return fail(install, L"Invalid keyboard layout identifier.");
        }
        RegCloseKey(key);
        if (_wcsicmp(name, EXPECTED_KLID) == 0) {
            if (_wcsicmp(file, EXPECTED_DLL) != 0 || _wcsicmp(id, EXPECTED_ID) != 0) {
                RegCloseKey(layouts);
                return fail(install, L"The keyboard layout identifier is already in use.");
            }
            registered = 1;
        } else if (_wcsicmp(id, EXPECTED_ID) == 0 || _wcsicmp(file, EXPECTED_DLL) == 0) {
            RegCloseKey(layouts);
            return fail(install, L"The keyboard layout ID or file is already in use.");
        }
    }
    RegCloseKey(layouts);

    if (registered && !property_set(install, L"Installed") &&
        !property_set(install, L"WIX_UPGRADE_DETECTED"))
        return fail(install, L"The keyboard layout registration is not owned by this installer.");
    if (!registered && (!file_available(GetSystemDirectoryW) ||
                        !file_available(GetSystemWow64DirectoryW)))
        return fail(install, L"A keyboard layout file already exists or cannot be inspected.");
    return ERROR_SUCCESS;
}
