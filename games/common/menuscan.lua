-- menuscan: map a game's screens by savestate exploration. Game-neutral: no addresses, no game knowledge.
--
-- From wherever the game is, wait for the screen to settle, fingerprint it (a coarse grid of pixels), save a state
-- and a screenshot. Then for each input in the alphabet: load the state, press it, let things settle, fingerprint.
-- A fingerprint not seen before (beyond a tolerance, for animated backgrounds) is a new screen. Breadth-first, capped.
-- Output (in mystic-watch/ next to this game's scripts, or MYSTIC_SCAN_DIR): menuscan-<tag>.json (screens, edges)
-- and menuscan-<tag>-<n>.gd screenshots (tools/menuscan.py turns them into PNGs, reads them, and routes).
-- "wait" is special: hold nothing until the screen changes by itself (boot screens, splashes, attract) or
-- MYSTIC_SCAN_IDLE frames pass, so "nothing happened" and "the game is still busy" aren't confused.
-- Env: MYSTIC_SCAN_MAX (screens, default 40), MYSTIC_SCAN_SETTLE (frames after an input, default 90),
-- MYSTIC_SCAN_IDLE (longest wait, default 1800 = 30 s).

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
local GX, GY = 24, 14                    -- fingerprint grid
local TOL = 0.12                         -- share of cells that may differ and still be the same screen

-- the input alphabet: what any arcade-style game takes. Names are joypad keys for player 1.
local ALPHABET = {
  { "coin", { "P1 Coin" } }, { "start", { "P1 Start" } },
  { "up", { "P1 Up" } }, { "down", { "P1 Down" } }, { "left", { "P1 Left" } }, { "right", { "P1 Right" } },
  { "a", { "P1 Weak Punch" } }, { "b", { "P1 Weak Kick" } }, { "wait", {} },
}

local function press(keys, n)
  for _ = 1, n or 1 do
    local inp = {}
    for _, k in ipairs(keys or {}) do inp[k] = true end
    joypad.set(inp)
    emu.frameadvance()
  end
end

local function fingerprint()
  local fp = {}
  for j = 0, GY - 1 do
    for i = 0, GX - 1 do
      local x, y = math.floor((i + 0.5) * W / GX), math.floor((j + 0.5) * H / GY)
      local r, g, b = gui.getpixel(x, y)
      if type(r) ~= "number" then r, g, b = 0, 0, 0 end
      if g == nil then  -- some builds return one packed colour
        local c = r; r, g, b = math.floor(c / 65536) % 256, math.floor(c / 256) % 256, c % 256
      end
      fp[#fp + 1] = math.floor(r / 64) * 16 + math.floor(g / 64) * 4 + math.floor(b / 64)   -- 2 bits per channel
    end
  end
  return fp
end
local function differ(a, b)
  local d = 0
  for i = 1, #a do if a[i] ~= b[i] then d = d + 1 end end
  return d / #a
end

local screens, edges, queue = {}, {}, {}
-- wait until the screen stops being fp0 (checked every 30 frames), then settle; up to IDLE frames
local function wait_change(fp0)
  local waited = 0
  while waited < IDLE do
    press({}, 30); waited = waited + 30
    if differ(fingerprint(), fp0) > TOL then press({}, SETTLE); return end
  end
end
local function find(fp)
  for id, s in ipairs(screens) do if differ(fp, s.fp) <= TOL then return id end end
  return nil
end
local function add(fp)
  local id = #screens + 1
  local st = savestate.create(DIR .. "menuscan-" .. TAG .. "-" .. id .. ".fs")
  savestate.save(st)
  local shot = gui.gdscreenshot()
  local f = io.open(DIR .. "menuscan-" .. TAG .. "-" .. id .. ".gd", "wb")
  if f and shot then f:write(shot); f:close() end
  screens[id] = { fp = fp, state = st, frame = emu.framecount and emu.framecount() or 0 }
  queue[#queue + 1] = id
  print(string.format("menuscan: screen %d", id))
  return id
end

emu.speedmode("turbo")
press({}, SETTLE)
add(fingerprint())
local head = 1
while head <= #queue and #screens < MAX do
  local from = queue[head]; head = head + 1
  for _, a in ipairs(ALPHABET) do
    savestate.load(screens[from].state)
    if a[1] == "wait" then
      wait_change(screens[from].fp)
    else
      press(a[2], 4)                       -- held 4 frames: some games ignore 1-frame taps on menus
      press({}, SETTLE)
    end
    local fp = fingerprint()
    local to = find(fp) or (#screens < MAX and add(fp)) or nil
    if to then edges[#edges + 1] = { from = from, input = a[1], to = to } end
  end
end

local out = io.open(DIR .. "menuscan-" .. TAG .. ".json", "w")
out:write('{"tag":"' .. TAG .. '","settle":' .. SETTLE .. ',"screens":[')
for id, s in ipairs(screens) do out:write((id > 1 and "," or "") .. '{"id":' .. id .. ',"shot":"menuscan-' .. TAG .. "-" .. id .. '.gd"}') end
out:write('],"edges":[')
for i, e in ipairs(edges) do
  out:write((i > 1 and "," or "") .. string.format('{"from":%d,"input":"%s","to":%d}', e.from, e.input, e.to))
end
out:write("]}\n")
out:close()
emu.speedmode("normal")
print(string.format("menuscan: done, %d screens, %d edges", #screens, #edges))
