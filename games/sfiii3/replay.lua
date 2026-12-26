-- mystic-eyes replay: one round, exactly as it happened, from spar's round-start savestate and the watcher's log.
--
-- The watcher writes one log per round and its first line is the frame spar saved the state on. From there,
-- each next line's inputs (both players, numpad absolute + button bits) are fed for one frame, with no brain, and
-- the result is checked against that line: frame counter, both players' life and x. The first frame that differs
-- is reported, so footage can't silently drift from what happened.
--
-- Env (Windows paths, as the emulator sees them):
--   MYSTIC_REPLAY_STATE  the .fs spar saved (local\replays\spar-...-mN.fs)
--   MYSTIC_REPLAY_LOG    the watcher's round log (games\sfiii3\mystic-watch\YYYYMMDD-HHMMSS.jsonl)
--   MYSTIC_REPLAY_HOLD   frames to hold on the first frame before playing (time for a recorder to start); default 0
--   MYSTIC_REPLAY_TAIL   frames to keep running after the log ends; default 120
--   MYSTIC_TURBO=1       run as fast as possible (verification); otherwise real time (recording)
-- Result: mystic-watch/replay-<tag>.txt, one line: "exact <n> frames" or "diverged at t=..., ...".

local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = script_dir()
local function env(k) local v = os.getenv(k); if v == "" then return nil end; return v end
local TAG = env("MYSTIC_RUN_TAG") or "replay"
local OUT = DIR .. "mystic-watch\\replay-" .. TAG .. ".txt"
local function report(msg)
  print("replay: " .. msg)
  local f = io.open(OUT, "w")
  if f then f:write(msg .. "\n"); f:close() end
end

local STATE, LOGF = env("MYSTIC_REPLAY_STATE"), env("MYSTIC_REPLAY_LOG")
if not STATE or not LOGF then report("error: set MYSTIC_REPLAY_STATE and MYSTIC_REPLAY_LOG"); return end

-- the log: per frame t, both players' x, life, dir, btn
local L = {}
local lf = io.open(LOGF, "r")
if not lf then report("error: can't open " .. LOGF); return end
lf:close()
for line in io.lines(LOGF) do
  local t = line:match('^{"t":(%d+)')
  if t then
    local r = { t = tonumber(t) }
    for _, p in ipairs({ "p1", "p2" }) do
      local x, life, dir, btn = line:match('"' .. p .. '":{"chara":%d+,"x":(%-?%d+),"y":%-?%d+,"flip":%-?%d+,"life":(%d+).-"dir":(%d+),"btn":(%d+)}')
      r[p] = { x = tonumber(x), life = tonumber(life), dir = tonumber(dir), btn = tonumber(btn) }
    end
    -- a line cut off mid-write (the last one, when a set ends) has no inputs to feed: skip it
    if r.p1.dir and r.p2.dir then L[#L + 1] = r end
  end
end
if #L < 2 then report("error: no frames in " .. LOGF); return end

local P = { p1 = 0x02068C6C, p2 = 0x02069104 }
local rb, rws, rd = memory.readbyte, memory.readwordsigned, memory.readdword
local BTN = { "Weak Punch", "Medium Punch", "Strong Punch", "Weak Kick", "Medium Kick", "Strong Kick" }
local KEYS = { "Up", "Down", "Left", "Right", "Coin", "Start" }

local function inputs(r)
  local inp = {}
  for _, pfx in ipairs({ "P1", "P2" }) do
    for _, k in ipairs(KEYS) do inp[pfx .. " " .. k] = false end
    for _, b in ipairs(BTN) do inp[pfx .. " " .. b] = false end
    local q = r[pfx:lower()]
    local d = q.dir
    if d >= 7 then inp[pfx .. " Up"] = true elseif d <= 3 then inp[pfx .. " Down"] = true end
    if d % 3 == 1 then inp[pfx .. " Left"] = true elseif d % 3 == 0 then inp[pfx .. " Right"] = true end
    for i, b in ipairs(BTN) do
      if math.floor(q.btn / 2 ^ (i - 1)) % 2 == 1 then inp[pfx .. " " .. b] = true end
    end
  end
  return inp
end

local function differs(r)
  local t = rd(0x02007F00)
  if t ~= r.t then return string.format("frame counter %d, log %d", t, r.t) end
  for _, p in ipairs({ "p1", "p2" }) do
    local x, life = rws(P[p] + 0x64), rb(P[p] + 0x9F)
    if x ~= r[p].x then return string.format("%s x %d, log %d", p, x, r[p].x) end
    if life ~= r[p].life then return string.format("%s life %d, log %d", p, life, r[p].life) end
  end
  return nil
end

-- let the emulator boot the game, then take over from the saved frame
for _ = 1, 60 do emu.frameadvance() end
local st = savestate.create(STATE)
savestate.load(st)
local bad = differs(L[1])
if bad then report(string.format("diverged at t=%d (the saved state itself): %s", L[1].t, bad)); return end
if env("MYSTIC_TURBO") == "1" then emu.speedmode("turbo") end

local CAPTION = env("MYSTIC_REPLAY_CAPTION")      -- e.g. "REPLAY  your set 06:07, round 3"
if CAPTION then gui.register(function() gui.text(8, 8, CAPTION, 0xFFFF40FF) end) end
local hold = tonumber(env("MYSTIC_REPLAY_HOLD") or "") or 0
for _ = 1, hold do                         -- a still first frame while a recorder starts
  joypad.set(inputs(L[1]))
  emu.frameadvance()
  savestate.load(st)
end

local diverged = nil
for i = 2, #L do
  joypad.set(inputs(L[i]))
  emu.frameadvance()
  if not diverged then
    local why = differs(L[i])
    if why then diverged = string.format("diverged at t=%d (frame %d of %d): %s", L[i].t, i, #L, why) end
  end
end
report(diverged or string.format("exact %d frames (t=%d..%d)", #L, L[1].t, L[#L].t))
for _ = 1, tonumber(env("MYSTIC_REPLAY_TAIL") or "") or 120 do emu.frameadvance() end
-- watching from the launcher: close when the round is over, so the launcher comes back on its own
if env("MYSTIC_REPLAY_EXIT") == "1" then os.exit(0) end
