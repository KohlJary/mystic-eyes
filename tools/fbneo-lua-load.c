// fbneo-lua-load: open FBNeo's Lua script window, fill in a script path, and press Run.
// Drives the window controls directly (menu command, WM_SETTEXT, BM_CLICK), no keystrokes.
// Usage (in the emulator's Wine prefix): wine fbneo-lua-load.exe Z:\path\to\script.lua [timeout_s]
//        wine fbneo-lua-load.exe --launch "fcadefbneo.exe sfiii3nr1" Z:\path\to\script.lua [timeout_s]
// --launch starts the emulator itself and only touches windows owned by that process, so several emulators can run
// at once (they share one wineserver, and the first window titled FBNeo is anyone's). It then waits for the emulator
// to exit. Without --launch it takes the first emulator window it finds, as before.
// Build: i686-w64-mingw32-gcc -O2 -o fbneo-lua-load.exe fbneo-lua-load.c -luser32 (the .exe is not committed)
// Exit codes: 0 ok, 2 no emulator window, 3 no Lua menu item, 4 no Lua window, 5 no edit/Run control.
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

static HWND found;
static DWORD want_pid;          // 0: any process; else only windows owned by this emulator

static int owned(HWND w)
{
    DWORD pid = 0;
    if (!want_pid) return 1;
    GetWindowThreadProcessId(w, &pid);
    return pid == want_pid;
}

static BOOL CALLBACK find_main(HWND w, LPARAM lp)
{
    char t[256];
    (void) lp;
    if (!IsWindowVisible(w) || !GetMenu(w) || !owned(w)) return TRUE;
    GetWindowTextA(w, t, sizeof t);
    if (strstr(t, "FBNeo") || strstr(t, "FinalBurn") || strstr(t, "Fightcade")) { found = w; return FALSE; }
    return TRUE;
}

static BOOL CALLBACK find_lua(HWND w, LPARAM lp)
{
    char t[256];
    (void) lp;
    if (!IsWindowVisible(w) || !owned(w)) return TRUE;
    GetWindowTextA(w, t, sizeof t);
    if (strstr(t, "Lua Script")) { found = w; return FALSE; }
    return TRUE;
}

// depth-first search of a menu for an item whose text contains `want`; returns its command id or 0
static int dump;
static UINT menu_find(HMENU m, const char *want)
{
    int n = GetMenuItemCount(m);
    for (int i = 0; i < n; i++) {
        char t[256] = {0};
        GetMenuStringA(m, i, t, sizeof t, MF_BYPOSITION);
        if (dump) printf("menu[%d] %s (id %u)\n", i, t, GetMenuItemID(m, i));
        HMENU sub = GetSubMenu(m, i);
        if (sub) { UINT id = menu_find(sub, want); if (id) return id; continue; }
        if (strstr(t, want)) return GetMenuItemID(m, i);
    }
    return 0;
}

static HWND edit, run, stop;

static BOOL CALLBACK find_controls(HWND w, LPARAM lp)
{
    char cls[64], t[64];
    (void) lp;
    GetClassNameA(w, cls, sizeof cls);
    GetWindowTextA(w, t, sizeof t);
    if (!edit && !_stricmp(cls, "Edit") && !(GetWindowLongA(w, GWL_STYLE) & ES_MULTILINE)) edit = w;
    // a running script's window labels the button "Restart"
    if (!run && !_stricmp(cls, "Button") && (!strcmp(t, "Run") || !strcmp(t, "Restart"))) run = w;
    if (!stop && !_stricmp(cls, "Button") && !strcmp(t, "Stop")) stop = w;
    return TRUE;
}

int main(int argc, char **argv)
{
    PROCESS_INFORMATION pi = {0};
    int launched = 0;
    if (argc > 3 && !strcmp(argv[1], "--launch")) {
        STARTUPINFOA si = { sizeof si };
        // run it from its own folder (the emulator finds its ROMs and config relative to it): the folder of the
        // first token of the command line, if that token is a path
        char dir[MAX_PATH] = {0};
        const char *cmd = argv[2], *end = cmd[0] == '"' ? strchr(cmd + 1, '"') : strchr(cmd, ' ');
        size_t n = end ? (size_t) (end - cmd) : strlen(cmd);
        if (cmd[0] == '"') { cmd++; n--; }
        if (n < sizeof dir) { memcpy(dir, cmd, n); char *slash = strrchr(dir, '\\'); if (slash) *slash = 0; else dir[0] = 0; }
        if (!CreateProcessA(NULL, argv[2], NULL, NULL, FALSE, 0, NULL, dir[0] ? dir : NULL, &si, &pi)) {
            fprintf(stderr, "couldn't start %s\n", argv[2]); return 6;
        }
        want_pid = pi.dwProcessId;
        launched = 1;
        argv += 2; argc -= 2;
    }
    if (argc < 2) { fprintf(stderr, "usage: fbneo-lua-load [--launch \"emu args\"] <script.lua> [timeout_s]\n"); return 1; }
    int timeout = argc > 2 ? atoi(argv[2]) : 60;
    dump = getenv("MYSTIC_DUMP_MENU") != NULL;

    HWND main_w = NULL;
    for (int i = 0; i < timeout * 4 && !main_w; i++) { found = NULL; EnumWindows(find_main, 0); main_w = found; if (!main_w) Sleep(250); }
    if (!main_w) { fprintf(stderr, "no emulator window\n"); return 2; }

    // FBNeo draws its own menu bar, so GetMenu() is usually empty. Fall back to the command id from
    // fcadefbneo.exe's menu resource ('&New Lua Script Window...' = 11812 in Fightcade's v0.2.97.44-55).
    UINT id = menu_find(GetMenu(main_w), "New Lua Script Window");
    if (!id) id = getenv("FBNEO_LUA_MENU_ID") ? (UINT) atoi(getenv("FBNEO_LUA_MENU_ID")) : 11812;
    PostMessageA(main_w, WM_COMMAND, MAKEWPARAM(id, 0), 0);

    HWND lua = NULL;
    for (int i = 0; i < 40 && !lua; i++) { Sleep(250); found = NULL; EnumWindows(find_lua, 0); lua = found; }
    if (!lua) { fprintf(stderr, "Lua window didn't open\n"); return 4; }

    EnumChildWindows(lua, find_controls, 0);
    if (!edit || !run) { fprintf(stderr, "no path box or Run button in the Lua window\n"); return 5; }
    if (stop && IsWindowEnabled(stop)) { SendMessageA(stop, BM_CLICK, 0, 0); Sleep(200); }  // replace a running script
    SendMessageA(edit, WM_SETTEXT, 0, (LPARAM) argv[1]);
    Sleep(100);
    SendMessageA(run, BM_CLICK, 0, 0);
    printf("loaded %s\n", argv[1]);
    fflush(stdout);
    if (launched) WaitForSingleObject(pi.hProcess, INFINITE);    // the sandbox script's `wait` still means the game
    return 0;
}
