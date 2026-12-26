-- menureplay: replay a menuscan route from a cold boot with inputs only, then report where it landed.
-- Game-neutral. The route is MYSTIC_ROUTE: "boot:90,start:94,wait:720,a:94,..." (input:frames, from menuscan's json
-- via tools/menuscan.py route). A normal input is held 4 frames and then nothing for the rest; "wait" holds nothing.
-- Optional judge, game-specific and used only to check the result: MYSTIC_JUDGE="0x020154A7:u8==2" is read every frame
-- for 600 frames after the route ends. Writes menureplay-<tag>.txt and a screenshot menureplay-<tag>.gd.
local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = os.getenv("MYSTIC_SCAN_DIR") or (script_dir() .. "..\\sfiii3\\mystic-watch\\")
local TAG = os.getenv("MYSTIC_RUN_TAG") or os.date("%Y%m%d-%H%M%S")
local ROUTE = os.getenv("MYSTIC_ROUTE") or ""
local JUDGE = os.getenv("MYSTIC_JUDGE") or ""
local KEYS = { coin = { "P1 Coin" }, start = { "P1 Start" }, up = { "P1 Up" }, down = { "P1 Down" },
               left = { "P1 Left" }, right = { "P1 Right" }, a = { "P1 Weak Punch" }, b = { "P1 Weak Kick" } }
local out = io.open(DIR .. "menureplay-" .. TAG .. ".txt", "w")
local function say(...) local l = string.format(...); print("menureplay: " .. l); out:write(l .. "\n"); out:flush() end
local function step(keys)
  local inp = {}
  for _, k in ipairs(keys or {}) do inp[k] = true end
  joypad.set(inp); emu.frameadvance()
end
emu.speedmode("turbo")
local total = 0
for name, n in ROUTE:gmatch("([%a]+):(%d+)") do
  n = tonumber(n)
  local keys = KEYS[name]
  for f = 1, n do step((keys and f <= 4) and keys or nil) end
  total = total + n
  say("%s %d (frame %d)", name, n, total)
end
local addr, typ, want = JUDGE:match("^(0x%x+):(%a+%d*)==(%d+)$")
local hits = 0
for f = 1, 600 do
  step(nil)
  if addr then
    local v = (typ == "u16") and memory.readword(tonumber(addr)) or memory.readbyte(tonumber(addr))
    if v == tonumber(want) then hits = hits + 1 end
  end
end
if addr then say("judge %s: true on %d of the 600 frames after the route", JUDGE, hits) end
local shot = gui.gdscreenshot()
local f = io.open(DIR .. "menureplay-" .. TAG .. ".gd", "wb"); if f and shot then f:write(shot); f:close() end
say("done")
out:close()
emu.speedmode("normal")
