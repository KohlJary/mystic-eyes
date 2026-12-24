-- mystic-eyes drill runner for Third Strike: Kohl is P1, the dummy is P2.
-- Load this instead of watcher.lua (it loads the watcher too). Offline only: the dummy writes P2's
-- inputs, and that never happens in an online match.
--
--   1. The dummy (hands/drill_antiair.lua) sees only perception's delayed, screen-only frame and returns intents.
--   2. This runner turns intents into P2 inputs (relative to the dummy's facing).
--   3. The scorer (the coach, which may read everything) grades each jump: anti-aired, got hit, or let it land.
--
-- To get P2 into the match: from the title screen it presses P2 Coin / Start / LP on a timer until a
-- versus round starts, so you only pick your own character.

local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = script_dir()

dofile(DIR .. "watcher.lua")                         -- logs every frame as usual (registerafter)
local perception = dofile(DIR .. "hands\\perception.lua")
local dummy = perception.load_hands(DIR .. "hands\\drill_antiair.lua")

local REACTION = tonumber(os.getenv("MYSTIC_REACTION") or "") or 15   -- frames the dummy's view lags
local P1, P2 = 0x02068C6C, 0x02069104
local read = { rb = memory.readbyte, rbs = memory.readbytesigned, rw = memory.readword, rws = memory.readwordsigned }
local eyes = perception.new(REACTION)

local function in_match()
  return (memory.readbyte(0x020154C6) == 0xFF or memory.readbyte(0x020154C8) == 0xFF)
     and memory.readbyte(0x020154A7) == 0x02
end

-- ---- scoring (coach side: full memory) -------------------------------------------------------------
local tally = { anti_aired = 0, got_hit = 0, let_land = 0 }
local jump = nil  -- { routine, p1_hits, p2_hits }
local results = io.open(DIR .. "mystic-watch\\drill-antiair-" .. os.date("%Y%m%d-%H%M%S") .. ".jsonl", "w")
local last_result = ""

local function score(frame)
  local y2 = memory.readwordsigned(P2 + 0x68)
  local h1, h2 = memory.readword(P1 + 0x33E), memory.readword(P2 + 0x33E)
  if not jump and y2 > 0 then
    jump = { routine = dummy.current or "?", h1 = h1, h2 = h2, start = frame }
  elseif jump then
    local outcome
    if h2 > jump.h2 then outcome = "anti_aired"
    elseif h1 > jump.h1 then outcome = "got_hit"
    elseif y2 <= 0 then outcome = "let_land" end
    if outcome then
      if jump.routine == "jump_in" then tally[outcome] = tally[outcome] + 1 end
      last_result = outcome:gsub("_", " ") .. " (" .. jump.routine .. ")"
      if results then
        results:write(string.format('{"t":%d,"routine":"%s","outcome":"%s","air_frames":%d,"reaction":%d}\n',
          frame, jump.routine, outcome, frame - jump.start, REACTION))
        results:flush()
      end
      jump = nil
    end
  end
end

-- ---- inputs -----------------------------------------------------------------------------------------
local BUTTON = { lp = "Weak Punch", mp = "Medium Punch", hp = "Strong Punch",
                 lk = "Weak Kick", mk = "Medium Kick", hk = "Strong Kick" }
local join_clock = 0

local function before()
  local inp = joypad.get()
  for _, k in ipairs({ "Up", "Down", "Left", "Right", "Coin", "Start", "Weak Punch", "Medium Punch",
                       "Strong Punch", "Weak Kick", "Medium Kick", "Strong Kick" }) do
    inp["P2 " .. k] = false
  end

  if not in_match() then
    join_clock = (join_clock + 1) % 120
    if join_clock == 10 then inp["P2 Coin"] = true end
    if join_clock == 40 then inp["P2 Start"] = true end
    if join_clock == 80 then inp["P2 Weak Punch"] = true end
    joypad.set(inp)
    return
  end

  local frame = memory.readdword(0x02007F00)
  local me, them = perception.read_player(read, P2), perception.read_player(read, P1)
  eyes.push(frame, me, them)
  score(frame)

  local seen = eyes.get()
  if seen then
    local intent = dummy.step(seen) or {}
    local right = seen.me.facing == 1  -- facing as the dummy last saw itself
    if intent.fwd then inp[right and "P2 Right" or "P2 Left"] = true end
    if intent.back then inp[right and "P2 Left" or "P2 Right"] = true end
    if intent.up then inp["P2 Up"] = true end
    if intent.down then inp["P2 Down"] = true end
    for b, name in pairs(BUTTON) do
      if intent[b] then inp["P2 " .. name] = true end
    end
  end
  joypad.set(inp)
end

local function draw()
  local n = tally.anti_aired + tally.got_hit + tally.let_land
  gui.text(8, 30, string.format("ANTI-AIR DRILL  %d/%d anti-aired   %d hit you   %d let land   (reaction %df)",
    tally.anti_aired, n, tally.got_hit, tally.let_land, REACTION))
  if last_result ~= "" then gui.text(8, 40, "last: " .. last_result) end
end

emu.registerbefore(before)
gui.register(draw)
print("mystic-eyes anti-air drill loaded: dummy on P2, reaction " .. REACTION .. " frames")
