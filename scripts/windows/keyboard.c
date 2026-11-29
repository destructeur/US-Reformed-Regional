#include <windows.h>
#include <stdint.h>

#ifdef BUILD_WOW6432
#define KBD_PTR(T) union { T p; uint64_t u64; } __attribute__((aligned(8)))
#define PTR(x) { .p = (x) }
#else
#define KBD_PTR(T) T
#define PTR(x) (x)
#endif

typedef struct { BYTE vk, bits; } VkBit;
typedef struct { KBD_PTR(VkBit *) bits; WORD max; BYTE levels[8]; } Modifiers;
typedef struct { BYTE vk, flags; WCHAR chars[6]; } KeyChars;
typedef struct { KBD_PTR(KeyChars *) keys; BYTE levels, size; } KeyTable;
typedef struct { DWORD pair; WCHAR result; USHORT flags; } DeadKey;
typedef struct { BYTE scan; USHORT vk; } ExtendedKey;
typedef struct { BYTE scan; KBD_PTR(const WCHAR *) name; } KeyName;
typedef KBD_PTR(const WCHAR *) DeadKeyName;
typedef struct {
    KBD_PTR(Modifiers *) modifiers;
    KBD_PTR(KeyTable *) key_tables;
    KBD_PTR(DeadKey *) dead_keys;
    KBD_PTR(void *) key_names;
    KBD_PTR(void *) extended_names;
    KBD_PTR(DeadKeyName *) dead_names;
    KBD_PTR(USHORT *) scan_codes;
    BYTE scan_count;
    KBD_PTR(ExtendedKey *) extended;
    KBD_PTR(ExtendedKey *) extended_e1;
    DWORD locale_flags;
    BYTE ligature_max, ligature_size;
    KBD_PTR(void *) ligatures;
    DWORD type, subtype;
} KeyboardTables;

_Static_assert(sizeof(Modifiers) == 24, "Modifiers size must match x64 KBDTABLES");
_Static_assert(sizeof(KeyTable) == 16, "KeyTable size must match x64 KBDTABLES");
_Static_assert(sizeof(KeyName) == 16, "KeyName size must match x64 KBDTABLES");
_Static_assert(sizeof(DeadKeyName) == 8, "DeadKeyName size must match x64 KBDTABLES");
_Static_assert(sizeof(KeyboardTables) == 104, "KeyboardTables size must match x64 KBDTABLES");

#include "layout_data.h"

static VkBit vk_bits[] = {{VK_SHIFT, 1}, {VK_CONTROL, 2}, {VK_MENU, 4}, {0, 0}};
static Modifiers modifiers = {PTR(vk_bits), 7, {0, 1, 2, 3, 15, 15, 4, 5}};
static KeyTable key_tables[] = {
    {PTR(key_chars), 6, sizeof(KeyChars)},
    {PTR(NULL), 0, 0},
};
static KeyName key_names[] = {
    {0x01, PTR(L"Esc")}, {0x0e, PTR(L"Backspace")}, {0x0f, PTR(L"Tab")},
    {0x1c, PTR(L"Enter")}, {0x1d, PTR(L"Ctrl")}, {0x2a, PTR(L"Shift")},
    {0x36, PTR(L"Right Shift")}, {0x37, PTR(L"Num *")}, {0x38, PTR(L"Alt")},
    {0x39, PTR(L"Space")}, {0x3a, PTR(L"Caps Lock")},
    {0x3b, PTR(L"F1")}, {0x3c, PTR(L"F2")}, {0x3d, PTR(L"F3")},
    {0x3e, PTR(L"F4")}, {0x3f, PTR(L"F5")}, {0x40, PTR(L"F6")},
    {0x41, PTR(L"F7")}, {0x42, PTR(L"F8")}, {0x43, PTR(L"F9")},
    {0x44, PTR(L"F10")}, {0x45, PTR(L"Pause")}, {0x46, PTR(L"Scroll Lock")},
    {0x47, PTR(L"Num 7")}, {0x48, PTR(L"Num 8")}, {0x49, PTR(L"Num 9")},
    {0x4a, PTR(L"Num -")}, {0x4b, PTR(L"Num 4")}, {0x4c, PTR(L"Num 5")},
    {0x4d, PTR(L"Num 6")}, {0x4e, PTR(L"Num +")}, {0x4f, PTR(L"Num 1")},
    {0x50, PTR(L"Num 2")}, {0x51, PTR(L"Num 3")}, {0x52, PTR(L"Num 0")},
    {0x53, PTR(L"Num Del")}, {0x54, PTR(L"Sys Req")},
    {0x57, PTR(L"F11")}, {0x58, PTR(L"F12")}, {0, PTR(NULL)}
};
static KeyName extended_names[] = {
    {0x1c, PTR(L"Num Enter")}, {0x1d, PTR(L"Right Ctrl")}, {0x35, PTR(L"Num /")},
    {0x37, PTR(L"Prnt Scrn")}, {0x38, PTR(L"Right Alt")},
    {0x45, PTR(L"Num Lock")}, {0x46, PTR(L"Break")}, {0x47, PTR(L"Home")},
    {0x48, PTR(L"Up")}, {0x49, PTR(L"Page Up")}, {0x4b, PTR(L"Left")},
    {0x4d, PTR(L"Right")}, {0x4f, PTR(L"End")}, {0x50, PTR(L"Down")},
    {0x51, PTR(L"Page Down")}, {0x52, PTR(L"Insert")}, {0x53, PTR(L"Delete")},
    {0x54, PTR(L"<00>")}, {0x56, PTR(L"Help")}, {0x5b, PTR(L"Left Windows")},
    {0x5c, PTR(L"Right Windows")}, {0x5d, PTR(L"Application")}, {0, PTR(NULL)}
};
static ExtendedKey extended[] = {
    {0x10, VK_MEDIA_PREV_TRACK | 0x100}, {0x19, VK_MEDIA_NEXT_TRACK | 0x100},
    {0x1c, VK_RETURN | 0x100}, {0x1d, VK_RCONTROL | 0x100},
    {0x20, VK_VOLUME_MUTE | 0x100}, {0x21, VK_LAUNCH_APP2 | 0x100},
    {0x22, VK_MEDIA_PLAY_PAUSE | 0x100}, {0x24, VK_MEDIA_STOP | 0x100},
    {0x2e, VK_VOLUME_DOWN | 0x100}, {0x30, VK_VOLUME_UP | 0x100},
    {0x32, VK_BROWSER_HOME | 0x100},
    {0x35, VK_DIVIDE | 0x100}, {0x37, VK_SNAPSHOT | 0x100},
    {0x38, VK_RMENU | 0x100}, {0x46, VK_CANCEL | 0x100},
    {0x47, VK_HOME | 0x100},
    {0x48, VK_UP | 0x100}, {0x49, VK_PRIOR | 0x100},
    {0x4b, VK_LEFT | 0x100}, {0x4d, VK_RIGHT | 0x100},
    {0x4f, VK_END | 0x100}, {0x50, VK_DOWN | 0x100},
    {0x51, VK_NEXT | 0x100}, {0x52, VK_INSERT | 0x100},
    {0x53, VK_DELETE | 0x100}, {0x5b, VK_LWIN | 0x100},
    {0x5c, VK_RWIN | 0x100}, {0x5d, VK_APPS | 0x100},
    {0x5f, VK_SLEEP | 0x100}, {0x65, VK_BROWSER_SEARCH | 0x100},
    {0x66, VK_BROWSER_FAVORITES | 0x100}, {0x67, VK_BROWSER_REFRESH | 0x100},
    {0x68, VK_BROWSER_STOP | 0x100}, {0x69, VK_BROWSER_FORWARD | 0x100},
    {0x6a, VK_BROWSER_BACK | 0x100}, {0x6b, VK_LAUNCH_APP1 | 0x100},
    {0x6c, VK_LAUNCH_MAIL | 0x100}, {0x6d, VK_LAUNCH_MEDIA_SELECT | 0x100},
    {0, 0}
};
static ExtendedKey extended_e1[] = {{0x1d, VK_PAUSE}, {0, 0}};
static KeyboardTables tables = {
    PTR(&modifiers), PTR(key_tables), PTR(dead_keys), PTR(key_names),
    PTR(extended_names), PTR(dead_names), PTR(scan_codes),
    sizeof(scan_codes) / sizeof(scan_codes[0]), PTR(extended),
    PTR(extended_e1), 0x00010001, 0, 0, PTR(NULL), 0, 0
};

__declspec(dllexport) KeyboardTables *WINAPI KbdLayerDescriptor(void) { return &tables; }
