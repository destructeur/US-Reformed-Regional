#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

#include "installer_data.h"

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command, int show) {
    (void)instance; (void)previous; (void)command; (void)show;
    WCHAR path[MAX_PATH + 1], parameters[MAX_PATH + 64];
    DWORD length = GetModuleFileNameW(NULL, path, MAX_PATH);
    if (!length || length >= MAX_PATH) {
        MessageBoxW(NULL, L"Cannot locate the installer.", L"Keyboard layout", MB_OK | MB_ICONERROR);
        return 1;
    }
    WCHAR *separator = wcsrchr(path, L'\\');
    if (!separator || (size_t)(separator - path) + wcslen(MSI_FILE) + 2 > MAX_PATH) {
        MessageBoxW(NULL, L"Cannot locate the installer package.", L"Keyboard layout", MB_OK | MB_ICONERROR);
        return 1;
    }
    wcscpy(separator + 1, MSI_FILE);
    if (GetFileAttributesW(path) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"The MSI package is missing. Extract all files from the archive.",
                    L"Keyboard layout", MB_OK | MB_ICONERROR);
        return 1;
    }
    swprintf(parameters, sizeof(parameters) / sizeof(*parameters), L"/i \"%ls\" /qb /norestart", path);
    SHELLEXECUTEINFOW execute = {0};
    execute.cbSize = sizeof(execute);
    execute.fMask = SEE_MASK_NOCLOSEPROCESS;
    execute.lpFile = L"msiexec.exe";
    execute.lpParameters = parameters;
    execute.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&execute) || !execute.hProcess) {
        MessageBoxW(NULL, L"Could not start Windows Installer.", L"Keyboard layout", MB_OK | MB_ICONERROR);
        return 1;
    }
    DWORD wait = WaitForSingleObject(execute.hProcess, INFINITE);
    DWORD result;
    if (wait != WAIT_OBJECT_0 || !GetExitCodeProcess(execute.hProcess, &result)) result = 1;
    CloseHandle(execute.hProcess);
    if (result == ERROR_SUCCESS || result == ERROR_SUCCESS_REBOOT_REQUIRED) {
        const WCHAR *restart = result == ERROR_SUCCESS_REBOOT_REQUIRED
            ? L"Windows requires a restart to complete installation.\n\n" : L"";
        WCHAR message[1024];
        swprintf(message, sizeof(message) / sizeof(*message),
                 L"%lsIn Windows language settings, add %ls (%ls) if needed. "
                 L"Open its language options and add US-Reformed Regional (%ls) under Keyboards.\n\n"
                 L"Sign out and back in, then select it with Win+Space. "
                 L"Keep an existing keyboard available. If old layouts remain or the switcher fails, "
                 L"remove the custom keyboard, sign out and back in, then add it again and sign out once more.\n\n"
                 L"Open language settings now?",
                 restart, LANGUAGE_LABEL, LOCALE_NAME, LOCALE_NAME);
        if (MessageBoxW(NULL, message, L"Keyboard layout", MB_YESNO | MB_ICONINFORMATION) == IDYES &&
            (INT_PTR)ShellExecuteW(NULL, L"open", L"ms-settings:regionlanguage", NULL, NULL,
                                   SW_SHOWNORMAL) <= 32) {
            MessageBoxW(NULL, L"Open Settings > Time & language > Language & region manually.",
                        L"Keyboard layout", MB_OK | MB_ICONINFORMATION);
        }
    } else if (result != ERROR_INSTALL_USEREXIT) {
        MessageBoxW(NULL, L"Installation failed. The MSI package can be run directly for details.",
                    L"Keyboard layout", MB_OK | MB_ICONERROR);
    }
    return (int)result;
}
