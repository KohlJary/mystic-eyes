-- menuscan: map a game's screens by savestate exploration. Game-neutral: no addresses, no game knowledge.
--
-- From wherever the game is, wait for the screen to settle, take its signature, save a state and a screenshot. Then
-- for each input in the alphabet: load the state, press it, let things settle, take the signature. A signature not
-- seen before is a new screen. Best-first (confirm inputs, then directions, then waiting), capped.
--
-- A signature is a 96x56 grid of pixels sampled five times over a second of doing nothing. Cells that change during
-- that second are the screen's animated region; the rest are static, and emulation is deterministic, so static cells
-- compare exactly. Two screens are the same when their static cells agree and their animated regions match: a moved
-- cursor is a new screen, an animated background caught at another moment is not.
-- Output (in mystic-watch/ next to this game's scripts, or MYSTIC_SCAN_DIR): menuscan-<tag>.json (screens, edges)
-- and menuscan-<tag>-<n>.gd screenshots (tools/menuscan.py turns them into PNGs, reads them, and routes).
-- "wait" is special: hold nothing until the screen changes by itself (boot screens, splashes, attract) or
-- MYSTIC_SCAN_IDLE frames pass, so "nothing happened" and "the game is still busy" aren't confused.
-- Env: MYSTIC_SCAN_MAX (screens, default 40), MYSTIC_SCAN_SETTLE (frames after an input, default 90),
-- MYSTIC_SCAN_IDLE (longest wait, default 1800 = 30 s).
-- An input only counts if it changed something: its result is compared with doing nothing for the same frames.
-- Search order is confirm inputs
-- (coin, start, buttons) first, then directions, then waiting: menus advance on confirm, and this keeps attract
-- loops and cursor positions from spending the cap before the path forward is found.

local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = os.getenv("MYSTIC_SCAN_DIR") or (script_dir() .. "..\\sfiii3\\mystic-watch\\")
local TAG = os.getenv("MYSTIC_RUN_TAG") or os.date("%Y%m%d-%H%M%S")
local MAX = tonumber(os.getenv("MYSTIC_SCAN_MAX") or "") or 40
local SETTLE = tonumber(os.getenv("MYSTIC_SCAN_SETTLE") or "") or 90
local IDLE = tonumber(os.getenv("MYSTIC_SCAN_IDLE") or "") or 1800
local W, H = 384, 224                    -- sampled area; getpixel outside the screen just returns 0
local GX, GY = 96, 56                    -- signature grid: a cell every 4 pixels
local N = GX * GY
local SAMPLES, GAP = 5, 15               -- a signature: 5 samples, 15 frames apart
local STATIC_TOL = 2                     -- static cells that may differ and still be the same screen
local MASK_TOL = math.floor(N * 0.005)   -- animated-region cells that may differ (sampling phase)

-- the input alphabet: what any arcade-style game takes. Names are joypad keys for player 1.
local ALPHABET = {
  { "coin", { "P1 Coin" } }, { "start", { "P1 Start" } },
  { "up", { "P1 Up" } }, { "down", { "P1 Down" } }, { "left", { "P1 Left" } }, { "right", { "P1 Right" } },
  { "a", { "P1 Weak Punch" } }, { "b", { "P1 Weak Kick" } }, { "wait", {} },
}
local CLASS = { coin = 1, start = 1, a = 1, b = 1, up = 2, down = 2, left = 2, right = 2, wait = 3 }

local function press(keys, n)
  for _ = 1, n or 1 do
    local inp = {}
    for _, k in ipairs(keys or {}) do inp[k] = true end
    joypad.set(inp)
    emu.frameadvance()
  end
end

local XS, YS = {}, {}
for i = 0, GX - 1 do XS[i + 1] = math.floor((i + 0.5) * W / GX) end
for j = 0, GY - 1 do YS[j + 1] = math.floor((j + 0.5) * H / GY) end
local function grab()
  local v, k = {}, 0
  for j = 1, GY do
    local y = YS[j]
    for i = 1, GX do
      local r, g, b = gui.getpixel(XS[i], y)
      if type(r) ~= "number" then r, g, b = 0, 0, 0 end
      if g == nil then k = k + 1; v[k] = r   -- one packed colour
      else k = k + 1; v[k] = r * 65536 + g * 256 + b end
    end
  end
  return v
end
-- the signature of whatever is on screen now; advances (SAMPLES - 1) * GAP frames
local function signature()
  local v = grab()
  local mask = {}
  for s = 2, SAMPLES do
    press({}, GAP)
    local w = grab()
    for c = 1, N do if w[c] ~= v[c] then mask[c] = true end end
  end
  return { v = v, mask = mask }
end
-- how two signatures differ: static cells that disagree, and animated-region cells that don't match
local function compare(a, b)
  local d, m = 0, 0
  for c = 1, N do
    local am, bm = a.mask[c], b.mask[c]
    if am ~= bm then m = m + 1 elseif not am and a.v[c] ~= b.v[c] then d = d + 1 end
  end
  return d, m
end
local function same(a, b)
  local d, m = compare(a, b)
  return d <= STATIC_TOL and m <= MASK_TOL
end

local screens, edges = {}, {}
local queues = { {}, {}, {} }            -- by the class of input that found the screen
local LOG = io.open(DIR .. "menuscan-" .. TAG .. ".log", "w")
local function log(...) if LOG then LOG:write(string.format(...) .. "\n"); LOG:flush() end end
local CAND = savestate.create(DIR .. "menuscan-" .. TAG .. "-cand.fs")

-- hold nothing until the screen becomes a different screen (checked every 30 frames), then settle; up to IDLE.
-- Leaves the game settled at the new screen (or at IDLE) and returns the frames waited.
local function wait_change(origin)
  local waited = 0
  while waited < IDLE do
    press({}, 30); waited = waited + 30
    local v, d = grab(), 0
    for c = 1, N do if not origin.mask[c] and v[c] ~= origin.v[c] then d = d + 1 end end
    if d > STATIC_TOL then
      press({}, SETTLE); waited = waited + SETTLE
      savestate.save(CAND)
      local sig = signature()
      if not same(sig, origin) then savestate.load(CAND); return waited end
      savestate.load(CAND)   -- a flicker that settled back: keep waiting from here
    end
  end
  return waited
end
local function find(sig)
  for id, s in ipairs(screens) do if same(sig, s.sig) then return id end end
  return nil
end
-- add the screen whose state is in CAND
local function add(sig, class)
  local id = #screens + 1
  savestate.load(CAND)
  local st = savestate.create(DIR .. "menuscan-" .. TAG .. "-" .. id .. ".fs")
  savestate.save(st)
  local shot = gui.gdscreenshot()
  local f = io.open(DIR .. "menuscan-" .. TAG .. "-" .. id .. ".gd", "wb")
  if f and shot then f:write(shot); f:close() end
  screens[id] = { sig = sig, state = st }
  local q = queues[class or 1]; q[#q + 1] = id
  print(string.format("menuscan: screen %d", id))
  return id
end

emu.speedmode("turbo")
press({}, SETTLE)
savestate.save(CAND)
add(signature(), 1)
local heads = { 1, 1, 1 }
local function pop()
  for c = 1, 3 do
    if heads[c] <= #queues[c] then heads[c] = heads[c] + 1; return queues[c][heads[c] - 1] end
  end
end
while #screens < MAX do
  local from = pop()
  if not from then break end
  local origin = screens[from].sig
  -- what doing nothing for an input's length looks like from here, to tell inputs that did nothing
  savestate.load(screens[from].state)
  press({}, 4); press({}, SETTLE)
  local idle = signature()
  for _, a in ipairs(ALPHABET) do
    savestate.load(screens[from].state)
    local waited = 0
    if a[1] == "wait" then
      waited = wait_change(origin)
    else
      press(a[2], 4)                       -- held 4 frames: some games ignore 1-frame taps on menus
      press({}, SETTLE)
      waited = 4 + SETTLE
    end
    savestate.save(CAND)
    local sig = signature()
    local d, m = compare(sig, origin)
    local noop = a[1] ~= "wait" and same(sig, idle)
    local to = noop and from or find(sig) or (#screens < MAX and add(sig, CLASS[a[1]])) or nil
    log("from %d %s: waited %d, vs origin: %d static cells differ, %d animated differ%s -> %s",
        from, a[1], waited, d, m, noop and " (no effect)" or "", tostring(to))
    if to then edges[#edges + 1] = { from = from, input = a[1], to = to, frames = waited } end
  end
end

local out = io.open(DIR .. "menuscan-" .. TAG .. ".json", "w")
out:write('{"tag":"' .. TAG .. '","settle":' .. SETTLE .. ',"boot_frames":' .. SETTLE .. ',"screens":[')
for id, s in ipairs(screens) do out:write((id > 1 and "," or "") .. '{"id":' .. id .. ',"shot":"menuscan-' .. TAG .. "-" .. id .. '.gd"}') end
out:write('],"edges":[')
for i, e in ipairs(edges) do
  out:write((i > 1 and "," or "") .. string.format('{"from":%d,"input":"%s","to":%d,"frames":%d}', e.from, e.input, e.to, e.frames))
end
out:write("]}\n")
out:close()
emu.speedmode("normal")
print(string.format("menuscan: done, %d screens, %d edges", #screens, #edges))
