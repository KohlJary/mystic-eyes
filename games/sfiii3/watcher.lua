-- mystic-eyes watcher for Street Fighter III: 3rd Strike (sfiii3nr1) on Fightcade's FBNeo.
-- Read-only: it never writes game memory or sets inputs. One jsonl file per match in mystic-watch/
-- (next to fcadefbneo.exe), one line per frame, both players' raw state and inputs.
-- Run it from FBNeo: Game > Lua Scripting > New Lua Script Window > Browse > watcher.lua > Run.
--
-- Addresses: player structs and offsets as mapped by the FGC (fbneo-training-mode's cps3-hitboxes.lua and
-- Grouflon's 3rd_training_lua). Classification (wakeup, blocked, hit) happens in Python, not here:
-- this file logs facts.
--
-- This log is the coach's data (inputs included). The AI player never reads it or raw memory: the hands
-- see the match only through a perception layer (screen-visible state, delayed by a reaction time).
-- See PLAN.md, "What the AI player can see".

-- Logs go to MYSTIC_WATCH_DIR if set, else a mystic-watch/ folder beside this script (gitignored).
-- (The emulator's working directory isn't the exe's folder, so a bare relative path doesn't work.)
local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local OUT_DIR = os.getenv("MYSTIC_WATCH_DIR") or (script_dir() .. "mystic-watch\\")
os.execute('mkdir "' .. OUT_DIR:gsub("[/\\]$", "") .. '" 2>nul')
local warned = false
local SCHEMA = 1

local PLAYERS = {
  { prefix = "P1", base = 0x02068C6C },
  { prefix = "P2", base = 0x02069104 },
}

local rb, rbs = memory.readbyte, memory.readbytesigned
local rw, rws, rd = memory.readword, memory.readwordsigned, memory.readdword

-- Directions in numpad notation, absolute (not relative to facing): 5 neutral, 6 right, 4 left, 8 up, 2 down
local function numpad(inp, p)
  local u, d = inp[p .. " Up"], inp[p .. " Down"]
  local l, r = inp[p .. " Left"], inp[p .. " Right"]
  local x = (r and not l) and 1 or ((l and not r) and -1 or 0)
  local y = (u and not d) and 1 or ((d and not u) and -1 or 0)
  return 5 + x + 3 * y
end

-- Buttons as a bitmask: LP 1, MP 2, HP 4, LK 8, MK 16, HK 32
local BUTTONS = { "Weak Punch", "Medium Punch", "Strong Punch", "Weak Kick", "Medium Kick", "Strong Kick" }
local function buttons(inp, p)
  local m = 0
  for i, name in ipairs(BUTTONS) do
    if inp[p .. " " .. name] then m = m + 2 ^ (i - 1) end
  end
  return m
end

-- 1 if any of the player's attack boxes is non-empty this frame
local function attack_box(base)
  local ptr = rd(base + 0x2C8)
  if ptr == 0 then return 0 end
  for i = 0, 3 do
    local p = ptr + i * 8
    if rws(p + 2) ~= 0 and rws(p + 6) ~= 0 then return 1 end -- width and height
  end
  return 0
end

local function player_json(pl, inp)
  local b = pl.base
  return string.format(
    '{"chara":%d,"x":%d,"y":%d,"flip":%d,"life":%d,"posture":%d,"stand":%d,"action":%d,"anim":%d,"aframe":%d,'
    .. '"busy":%d,"recov":%d,"freeze":%d,"incap":%d,"atk":%d,"atkx":%d,"box":%d,"block":%d,"hits":%d,"conn":%d,'
    .. '"thrown":%d,"dir":%d,"btn":%d}',
    rw(b + 0x3C0), rws(b + 0x64), rws(b + 0x68), rbs(b + 0x0A), rb(b + 0x9F), rb(b + 0x20E), rb(b + 0x297),
    rd(b + 0xAC), rw(b + 0x202), rw(b + 0x21A),
    rw(b + 0x3D1), rb(b + 0x187), rb(b + 0x45), rw(b + 0x46C), rb(b + 0x428), rb(b + 0x429), attack_box(b),
    rb(b + 0x3D3), rw(b + 0x33E), rw(b + 0x32E),
    rb(b + 0x3CF), numpad(inp, pl.prefix), buttons(inp, pl.prefix))
end

local function in_match()
  return (rb(0x020154C6) == 0xFF or rb(0x020154C8) == 0xFF) and rb(0x020154A7) == 0x02
end

local out, lines, last_frame = nil, 0, nil

-- Confirmed frames only: online, GGPO rolls back and re-runs frames. Lines wait in a buffer until they're
-- older than any rollback can reach; when the frame counter goes back, buffered lines from there on are
-- dropped and the re-run frames replace them.
local CONFIRM_DEPTH = 20
local pending = {}  -- { {t, line}, ... } oldest first

local function write_confirmed(keep)
  while out and #pending > keep do
    out:write(table.remove(pending, 1)[2])
    lines = lines + 1
    if lines % 60 == 0 then out:flush() end
  end
end

local function close()
  write_confirmed(0)
  pending = {}
  if out then
    out:close()
    print(string.format("mystic-eyes: closed match log (%d frames)", lines))
    out = nil
  end
end

local function open()
  local name = OUT_DIR .. os.date("%Y%m%d-%H%M%S") .. ".jsonl"
  out = io.open(name, "w")
  if not out then
    if not warned then print("mystic-eyes: can't write " .. name) end
    warned = true
    return
  end
  lines = 0
  out:write(string.format(
    '{"schema":%d,"game":"sfiii3","rom":"%s","p1":{"chara":%d},"p2":{"chara":%d},'
    .. '"buttons":"LP=1 MP=2 HP=4 LK=8 MK=16 HK=32","dir":"numpad, absolute","confirmed_frames":true}\n',
    SCHEMA, emu.romname(), rw(PLAYERS[1].base + 0x3C0), rw(PLAYERS[2].base + 0x3C0)))
  print("mystic-eyes: logging " .. name)
end

local function on_frame()
  if not in_match() then
    close()
    return
  end
  local frame = rd(0x02007F00)
  local rewound = false
  while #pending > 0 and pending[#pending][1] >= frame do  -- rollback: drop what's being re-run
    table.remove(pending)
    rewound = true
  end
  if frame == last_frame and not rewound then return end -- paused
  last_frame = frame
  if not out then open() end
  if not out then return end
  local inp = joypad.get()
  pending[#pending + 1] = { frame, string.format('{"t":%d,"timer":%d,"p1":%s,"p2":%s}\n',
    frame, rb(0x02011377), player_json(PLAYERS[1], inp), player_json(PLAYERS[2], inp)) }
  write_confirmed(CONFIRM_DEPTH)
end

emu.registerafter(on_frame)
emu.registerexit(close)
print("mystic-eyes watcher loaded (read-only); logs -> " .. OUT_DIR .. "; waiting for a match")
