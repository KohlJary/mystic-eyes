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
--   MYSTIC_REPLAY_MOMENTS  key moments (tools/replay.py writes them), one per line: frame<TAB>headline<TAB>result.
--                        The replay drops to quarter speed SLOW frames before each, freezes on its frame for
--                        FREEZE/60 seconds with the caption, then carries on. Needs MYSTIC_REPLAY_SCRATCH, a .fs path
--                        for the frame it keeps re-showing. What it did goes to mystic-watch/replay-<tag>-moments.log.
-- Lua hotkeys (Alt+1, Alt+2 by default): Alt+1 pauses or resumes anywhere; Alt+2, while paused, steps one frame.
-- Quarter speed waits out each frame's extra time on the clock. Freezing and pausing re-show a frame by loading the
-- state from just before it and feeding the same inputs (a savestate per frame costs ~0.3 s, too slow for slow
-- motion), so every frame shown is the real one and the end of the replay is still checked exactly.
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

-- key moments, sorted by frame
local MOM = {}
local MFILE = env("MYSTIC_REPLAY_MOMENTS")
if MFILE and io.open(MFILE, "r") then
  for line in io.lines(MFILE) do
    local t, head, res = line:match("^(%d+)\t([^\t]*)\t(.*)$")
    if t then MOM[#MOM + 1] = { t = tonumber(t), head = head, res = res } end
  end
  table.sort(MOM, function(a, b) return a.t < b.t end)
end
local SLOW, SLOW_K, FREEZE, LINGER = 45, 4, 150, 60
local SCRATCH = env("MYSTIC_REPLAY_SCRATCH")
local scratch = SCRATCH and savestate.create(SCRATCH)
local mlog = (#MOM > 0 or scratch) and io.open(DIR .. "mystic-watch\\replay-" .. TAG .. "-moments.log", "w")
local function note(msg)
  print("replay: " .. msg)
  if mlog then mlog:write(string.format("%7.2f s  ", os.clock()) .. msg .. "\n"); mlog:flush() end
end
if MFILE then note(string.format("%d moments from %s", #MOM, MFILE)) end

-- pause and step: Lua hotkeys 1 and 2 (Alt+1, Alt+2 unless remapped in the emulator's input settings)
local paused, step = false, false
local hk = pcall(function()
  input.registerhotkey(1, function() paused = not paused; note(paused and "paused" or "resumed") end)
  input.registerhotkey(2, function() if paused then step = true end end)
end)
if not hk then print("replay: no Lua hotkeys in this build; pause and step are off") end

local cap = nil          -- { n, head, res, until_t }
local function wrap(str, n)
  local out, line = {}, ""
  for w in tostring(str):gmatch("%S+") do
    if #line + #w + 1 > n and line ~= "" then out[#out + 1] = line; line = w
    else line = (line == "" and w) or (line .. " " .. w) end
  end
  if line ~= "" then out[#out + 1] = line end
  return out
end
gui.register(function()
  if CAPTION then gui.text(8, 8, CAPTION, 0xFFFF40FF) end
  if paused then gui.text(8, 18, "PAUSED   Alt+2: next frame   Alt+1: play", 0xFFFFFFFF) end
  if cap then
    local lines = wrap(cap.head, 72)
    if cap.res then for _, l in ipairs(wrap(cap.res, 72)) do lines[#lines + 1] = l end end
    local y0 = 222 - 9 * #lines - 12
    gui.box(4, y0, 380, 220, 0x0B0F22D0, 0x6F9BE0FF)
    gui.text(10, y0 + 3, string.format("%s %d/%d", cap.res and "MOMENT" or "WATCH", cap.n, #MOM), 0xFF5A44FF)
    for k, l in ipairs(lines) do
      gui.text(10, y0 + 3 + 9 * k, l, k > #wrap(cap.head, 72) and 0xFFFF40FF or 0xEFEAE0FF)
    end
  end
end)

local hold = tonumber(env("MYSTIC_REPLAY_HOLD") or "") or 0
for _ = 1, hold do                         -- a still first frame while a recorder starts
  joypad.set(inputs(L[1]))
  emu.frameadvance()
  savestate.load(st)
end

local function show(r)
  joypad.set(inputs(r))
  emu.frameadvance()
end

local diverged = nil
local mi = 1
local shown_at = os.clock()            -- os.clock is wall time on the emulator's (Windows) C runtime
for i = 2, #L do
  local r = L[i]
  while mi <= #MOM and MOM[mi].t < r.t do mi = mi + 1 end   -- a moment the log skipped past (shouldn't happen)
  local m = MOM[mi]
  local slow = scratch and m and r.t >= m.t - SLOW
  local freeze = scratch and m and r.t >= m.t
  if slow and not (cap and cap.n == mi) then
    cap = { n = mi, head = m.head }
    note(string.format("t=%d quarter speed into moment %d (at t=%d)", r.t, mi, m.t))
  end
  if freeze then cap.res, cap.until_t = m.res, r.t + LINGER end
  local reshow = scratch and (freeze or paused)
  if reshow then savestate.save(scratch) end
  show(r)
  if slow and not freeze then          -- quarter speed: this frame stays up for SLOW_K frames' time
    local due = shown_at + SLOW_K / 60
    while os.clock() < due do end
  end
  shown_at = os.clock()
  if freeze then                       -- re-show the moment's frame (state from just before it, same inputs)
    note(string.format("t=%d freeze %.1f s: %s %s", r.t, FREEZE / 60, m.head, m.res))
    local done = os.clock() + FREEZE / 60
    while os.clock() < done do savestate.load(scratch); show(r) end
    mi = mi + 1
    shown_at = os.clock()
  end
  while reshow and paused and not step do savestate.load(scratch); show(r) end   -- held until resumed or stepped
  if step then step = false; note(string.format("t=%d step", r.t)) end
  if cap and cap.until_t and r.t >= cap.until_t then cap = nil end
  if not diverged then
    local why = differs(r)
    if why then diverged = string.format("diverged at t=%d (frame %d of %d): %s", r.t, i, #L, why) end
  end
end
if MFILE then note(string.format("played to t=%d, %d of %d moments shown", L[#L].t, mi - 1, #MOM)) end
report(diverged or string.format("exact %d frames (t=%d..%d)", #L, L[1].t, L[#L].t))
for _ = 1, tonumber(env("MYSTIC_REPLAY_TAIL") or "") or 120 do emu.frameadvance() end
-- watching from the launcher: close when the round is over, so the launcher comes back on its own
if env("MYSTIC_REPLAY_EXIT") == "1" then os.exit(0) end
