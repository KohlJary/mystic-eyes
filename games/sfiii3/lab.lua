-- mystic-eyes lab: frame data by savestate experiment (Third Strike, offline). Bet #246.
--
-- Setup: start a round with Ken as P1 (any P2), both standing; then load this script. It takes both
-- controllers, walks P1 in close, saves a state, and for each standing and crouching normal measures:
--   first_active  frame (press frame = 1) on which P1's attack box first exists
--   active        frames the box exists (box_frames: every frame, for multi-hit moves)
--   total         earliest frame after the press on which P1 can start a jump, found by experiment:
--                 press the move, press up on frame k, see whether the jump starts on time (jumps can't
--                 be cancelled into, so this measures when P1 is actionable)
--   adv_block / adv_hit  P2's earliest jump frame minus P1's, with P2 crouch-blocking / not blocking
-- Results: mystic-watch/lab-<chara>-<date>.json. Hitbox reads follow the FGC mapping (cps3-hitboxes).

local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = script_dir()
local TAG = os.getenv("MYSTIC_RUN_TAG") or ""   -- per-instance suffix, so parallel labs never share files
if TAG ~= "" then TAG = "-" .. TAG end
local P1, P2 = 0x02068C6C, 0x02069104
local rb, rbs, rw, rws, rd = memory.readbyte, memory.readbytesigned, memory.readword, memory.readwordsigned, memory.readdword

local CLOSE = tonumber(os.getenv("MYSTIC_LAB_DISTANCE") or "") or 50   -- target gap for the saved state
local RUN = 120                                                         -- frames recorded per run
local FAR = tonumber(os.getenv("MYSTIC_LAB_FAR") or "") or 260          -- whiff gap
local BUTTONS = { LP = "Weak Punch", MP = "Medium Punch", HP = "Strong Punch",
                  LK = "Weak Kick", MK = "Medium Kick", HK = "Strong Kick" }
local ORDER = { "LP", "MP", "HP", "LK", "MK", "HK" }

local function box(base)
  local ptr = rd(base + 0x2C8)
  if ptr == 0 then return false end
  for i = 0, 3 do
    local p = ptr + i * 8
    if rws(p + 2) ~= 0 and rws(p + 6) ~= 0 then return true end
  end
  return false
end
-- attack-box geometry: farthest horizontal edge from the character (reach) and highest top edge
local function box_geo(base)
  local ptr = rd(base + 0x2C8)
  if ptr == 0 then return nil end
  local reach, top = nil, nil
  for i = 0, 3 do
    local p = ptr + i * 8
    local l, w, b, h = rws(p), rws(p + 2), rws(p + 4), rws(p + 6)
    if w ~= 0 and h ~= 0 then
      local r = math.max(math.abs(l), math.abs(l + w))
      reach = math.max(reach or r, r)
      local t = math.max(b, b + h)
      top = math.max(top or t, t)
    end
  end
  return reach, top
end
local function facing_right(base) return rbs(base + 0x0A) == 1 end
local function x(base) return rws(base + 0x64) end
local function y(base) return rws(base + 0x68) end
local function in_match()
  return (rb(0x020154C6) == 0xFF or rb(0x020154C8) == 0xFF) and rb(0x020154A7) == 0x02
end

-- inputs for one frame: p1/p2 = { fwd, back, up, down, btn = "LP" }
local function press(p1, p2)
  local inp = {}
  local function put(pfx, base, c)
    if not c then return end
    local r = facing_right(base)
    if c.fwd then inp[pfx .. (r and " Right" or " Left")] = true end
    if c.back then inp[pfx .. (r and " Left" or " Right")] = true end
    if c.up then inp[pfx .. " Up"] = true end
    if c.down then inp[pfx .. " Down"] = true end
    if c.btn then inp[pfx .. " " .. BUTTONS[c.btn]] = true end
    if c.btn2 then inp[pfx .. " " .. BUTTONS[c.btn2]] = true end   -- two-button presses (throws)
  end
  put("P1", P1, p1)
  put("P2", P2, p2)
  joypad.set(inp)
  emu.frameadvance()
end

local function wait(n) for _ = 1, n do press({}, {}) end end

-- ---- setup: walk in, settle, save ----------------------------------------------------------------
print("mystic-eyes lab: waiting for a round...")
while not in_match() do emu.frameadvance() end
wait(60)
for _ = 1, 300 do
  if math.abs(x(P1) - x(P2)) <= CLOSE then break end
  press({ fwd = true }, {})
end
wait(40)
local chara = rw(P1 + 0x3C0)
local state = savestate.create(DIR .. "mystic-watch\\lab-close" .. TAG .. ".fs")
savestate.save(state)
local gap = math.abs(x(P1) - x(P2))
-- a second state out of reach: startup, active and total are measured on whiff (a box vanishes on contact,
-- and contact adds hitstop), the close state is for advantage on block and hit
for _ = 1, 400 do
  if math.abs(x(P1) - x(P2)) >= FAR then break end
  press({ back = true }, { back = true })
end
wait(40)
local far_gap = math.abs(x(P1) - x(P2))
local far = savestate.create(DIR .. "mystic-watch\\lab-far" .. TAG .. ".fs")
savestate.save(far)
savestate.load(state)
print(string.format("lab: saved states, chara %d, gap %d / far %d", chara, gap, far_gap))
emu.speedmode("turbo")

-- ---- one run ---------------------------------------------------------------------------------------
-- stance "stand"/"crouch"; p2mode "block"/"hit"; jump_at = { who = "p1"/"p2", k = frame } or nil
-- Frame 1 is the press. Crouch moves hold down for 4 frames first (the press still counts as frame 1).
-- A move: a normal ("MP" + stance) or a spec { pre = inputs before the press, press = the press frame's input,
-- hold = input held after it }. Specials and command normals are specs; frame 1 is the button press.
local function spec(btn, stance)
  if type(btn) == "table" then return btn end
  local d = stance == "crouch"
  local pre = {}
  if d then for i = 1, 4 do pre[i] = { down = true } end end
  return { pre = pre, press = { down = d, btn = btn }, hold = { down = d } }
end

local function run(btn, stance, p2mode, jump_at, frames, st)
  savestate.load(st or state)
  local mv = spec(btn, stance)
  local hold = mv.hold or {}
  local p2hold = (p2mode == "block") and { back = true, down = true } or (p2mode == "standblock") and { back = true } or {}
  for _, c in ipairs(mv.pre or {}) do press(c, p2hold) end
  local rec = {}
  local h2_0, hit_seen = rw(P2 + 0x33E), false
  for f = 1, frames do
    local c1 = { down = hold.down, fwd = hold.fwd, back = hold.back }
    local c2 = { back = p2hold.back, down = p2hold.down }
    if f == 1 then c1 = mv.press end
    if mv.script and mv.script[f] then c1 = mv.script[f] end   -- a second move's inputs (combo search)
    if jump_at and jump_at.jab and f == jump_at.k then
      c2 = { btn = "LP" }
    elseif jump_at and jump_at.after_hit then
      -- combo search: P2 holds up from the frame after the first hit lands, so any free frame lets them out
      if hit_seen then c2 = { up = true } end
    elseif jump_at and not jump_at.jab and f >= jump_at.k then
      if jump_at.who == "p1" then c1 = { up = true } else c2 = { up = true } end
    end
    press(c1, c2)
    local rch, top = box_geo(P1)
    rec[f] = { box = box(P1), box2 = box(P2), reach = rch, top = top, anim = rw(P1 + 0x202), atk2 = rb(P2 + 0x428), y1 = y(P1), y2 = y(P2), h2 = rw(P2 + 0x33E),
               frz = rb(P1 + 0x45), blk = rb(P2 + 0x3D3), gap = math.abs(x(P1) - x(P2)) }
    if rec[f].h2 ~= h2_0 then hit_seen = true end
  end
  return rec
end

-- latency of a jump: frames from pressing up until y > 0, from standing or from a crouch (block) posture
local function jump_latency(who, crouch)
  savestate.load(state)
  if crouch then
    for _ = 1, 10 do
      if who == "p1" then press({ down = true }, {}) else press({}, { back = true, down = true }) end
    end
  end
  for f = 1, 30 do
    if who == "p1" then press({ up = true }, {}) else press({}, { up = true }) end
    if (who == "p1" and y(P1) or y(P2)) > 0 then return f end
  end
  return nil
end
-- latency of P2's standing jab from neutral: frames from the press until P2's attack box exists
local function jab_latency()
  savestate.load(state)
  for f = 1, 30 do
    press({}, f == 1 and { btn = "LP" } or {})
    if box(P2) then return f end
  end
  return nil
end
local L2 = jab_latency()
local J1, J2 = jump_latency("p1"), jump_latency("p2")
local J1c, J2c = jump_latency("p1", true), jump_latency("p2", true)
print(string.format("lab: jump latency standing p1 %s p2 %s, from crouch p1 %s p2 %s",
  tostring(J1), tostring(J2), tostring(J1c), tostring(J2c)))

-- earliest k such that holding up from frame k makes `who` jump by frame k + J - 1: its height then differs
-- from the same run with no up held (so a move that is itself airborne, like a shoryuken, doesn't count)
local controls = {}
local function earliest_jump(btn, stance, p2mode, who, lo, hi, st)
  local mv = spec(btn, stance)
  local key = tostring(mv) .. p2mode .. tostring(st)
  controls[key] = controls[key] or run(btn, stance, p2mode, nil, RUN, st)
  local ctl = controls[key]
  -- the jump starts from whatever posture the character holds: P2 crouch-blocks in "block" mode,
  -- P1 holds down through crouching moves
  local J
  if who == "p1" then J = (mv.hold and mv.hold.down) and J1c or J1
  else J = (p2mode == "block") and J2c or J2 end
  local function ok(k)
    local rec = run(btn, stance, p2mode, { who = who, k = k }, k + J + 1, st)
    local i = k + J - 1
    local yy, cc = rec[i], ctl[i]
    if not (yy and cc) then return false end
    if who == "p1" then return yy.y1 > 0 and yy.y1 ~= cc.y1 end
    return yy.y2 > 0 and yy.y2 ~= cc.y2
  end
  if not ok(hi) then return nil end
  while lo < hi do
    local mid = math.floor((lo + hi) / 2)
    if ok(mid) then hi = mid else lo = mid + 1 end
  end
  return lo
end

-- earliest k at which P2's jab, pressed on frame k, starts on frame k (attack flag up). Not timed by the box:
-- blockstun pushes P2 out of close-jab range, and far jab's box comes a frame later (probe, 2026-12-24)
local function earliest_jab(btn, stance, p2mode, lo, hi)
  local function ok(k)
    local rec = run(btn, stance, p2mode, { who = "p2", k = k, jab = true }, k)
    return rec[k].atk2 ~= 0 and (k == 1 or rec[k - 1].atk2 == 0)
  end
  if not ok(hi) then return nil end
  while lo < hi do
    local mid = math.floor((lo + hi) / 2)
    if ok(mid) then hi = mid else lo = mid + 1 end
  end
  return lo
end

-- ---- measure ---------------------------------------------------------------------------------------
local results = {}
local LOG = io.open(DIR .. "mystic-watch\\lab-progress" .. TAG .. ".txt", "w")
local function log(m) if LOG then LOG:write(m, "\n"); LOG:flush() end end
do  -- (no xpcall: frameadvance yields, and Lua 5.1 cannot yield across it)
local ITEMS = {}
for _, stance in ipairs({ "stand", "crouch" }) do
  for _, b in ipairs(ORDER) do
    ITEMS[#ITEMS + 1] = { name = (stance == "crouch" and "cr." or "st.") .. b, btn = b, stance = stance }
  end
end
-- command normals (tapped: holding MK/HK gives the long/feint versions) and specials. A projectile's box belongs
-- to a separate object, so a fireball's first_active/active here are the player's only (none): total and
-- advantage still hold.
local function cmd(dir, b) return { pre = { { [dir] = true } }, press = { [dir] = true, btn = b } } end
local function qcf(b) return { pre = { { down = true }, { down = true, fwd = true } }, press = { fwd = true, btn = b } } end
local function qcb(b) return { pre = { { down = true }, { down = true, back = true } }, press = { back = true, btn = b } } end
local function hcb(b) return { pre = { { fwd = true }, { down = true, fwd = true }, { down = true }, { down = true, back = true } },
                                press = { back = true, btn = b } } end
local function hcf(b) return { pre = { { back = true }, { down = true, back = true }, { down = true }, { down = true, fwd = true } },
                                press = { fwd = true, btn = b } } end
local function spd(b) return { pre = { { fwd = true }, { down = true, fwd = true }, { down = true }, { down = true, back = true },
                                       { back = true }, { up = true, back = true } }, press = { up = true, btn = b } } end
local function dp(b) return { pre = { { fwd = true }, { down = true }, { down = true, fwd = true } }, press = { down = true, fwd = true, btn = b } } end
local EXTRA = {
  { "b.MK", cmd("back", "MK") }, { "f.MK", cmd("fwd", "MK") }, { "f.HK", cmd("fwd", "HK") },
  { "hadoken.LP", qcf("LP") }, { "hadoken.HP", qcf("HP") },
  { "shoryu.LP", dp("LP") }, { "shoryu.MP", dp("MP") }, { "shoryu.HP", dp("HP") },
  { "tatsu.LK", qcb("LK") }, { "tatsu.MK", qcb("MK") }, { "tatsu.HK", qcb("HK") },
}
local COMBOS = os.getenv("MYSTIC_LAB_COMBOS")
if COMBOS == "" then COMBOS = nil end   -- the wrapper passes unset options as "" (truthy in Lua)
if (os.getenv("MYSTIC_LAB_SPECIALS_ONLY") or "") ~= "" or COMBOS then ITEMS = {} end
local function charge(dir1, dir2, b)   -- hold dir1 for 50 frames, then dir2 + button
  local pre = {}
  for i = 1, 50 do pre[i] = { [dir1] = true } end
  return { pre = pre, press = { [dir2] = true, btn = b } }
end
-- other characters: generic motion inputs, named by input. Whether one produced a special shows in its anim id
-- (different from the plain button's) and its frame data; an input a character doesn't have reads as a normal.
local GENERIC = {
  { "qcf+LP", qcf("LP") }, { "qcf+HP", qcf("HP") }, { "qcf+LK", qcf("LK") }, { "qcf+HK", qcf("HK") },
  { "qcb+LP", qcb("LP") }, { "qcb+LK", qcb("LK") }, { "qcb+HK", qcb("HK") },
  { "dp+LP", dp("LP") }, { "dp+LK", dp("LK") },
  { "charge b,f+LP", charge("back", "fwd", "LP") }, { "charge b,f+LK", charge("back", "fwd", "LK") },
  { "charge d,u+LK", charge("down", "up", "LK") }, { "charge d,u+LP", charge("down", "up", "LP") },
  -- grapplers: half circles and 360s (the 360 ends on up + button: the special comes out in the prejump frames)
  { "hcb+LP", hcb("LP") }, { "hcb+LK", hcb("LK") }, { "hcf+LP", hcf("LP") }, { "hcf+LK", hcf("LK") },
  { "360+LP", spd("LP") }, { "360+LK", spd("LK") },
}
for _, e in ipairs(chara == 11 and EXTRA or GENERIC) do ITEMS[#ITEMS + 1] = { name = e[1], btn = e[2] } end
-- MYSTIC_LAB_KIT=1: the rest of a character's kit, for the eyes' move table (tools/moveids.py): command normals
-- (forward and back with each button), neutral-jump normals, forward and back throws. A command normal the
-- character doesn't have comes out as the plain normal, with its anim id, and the table drops it. Frame data for
-- air moves and throws is measured as for the rest but means less (no jump cancel from the air); the anim id is
-- what this run is for.
if (os.getenv("MYSTIC_LAB_KIT") or "") ~= "" then
  ITEMS = {}
  for _, b in ipairs({ "LP", "MP", "HP", "LK", "MK", "HK" }) do
    ITEMS[#ITEMS + 1] = { name = "f." .. b, btn = cmd("fwd", b) }
    ITEMS[#ITEMS + 1] = { name = "b." .. b, btn = cmd("back", b) }
  end
  for _, b in ipairs({ "LP", "MP", "HP", "LK", "MK", "HK" }) do
    local pre = {}
    for i = 1, 4 do pre[i] = { up = true } end           -- jump (prejump ~5 frames), then wait to be airborne
    for i = 5, 12 do pre[i] = {} end
    ITEMS[#ITEMS + 1] = { name = "j." .. b, btn = { pre = pre, press = { btn = b } } }
  end
  ITEMS[#ITEMS + 1] = { name = "throw", btn = { pre = { { fwd = true } }, press = { fwd = true, btn = "LP", btn2 = "LK" } } }
  ITEMS[#ITEMS + 1] = { name = "b.throw", btn = { pre = { { back = true } }, press = { back = true, btn = "LP", btn2 = "LK" } } }
end
if COMBOS then ITEMS = {} end

-- ---- combo search (MYSTIC_LAB_COMBOS="A>B@lo-hi;..."): game-neutral test of "is it a combo" --------------
-- From the close state, P1 does A on frame 1 and B pressed on frame k; P2 holds up from the first hit on. It's a combo
-- when both moves deal damage and P2 never leaves the ground before the last hit: if P2 had a free frame
-- between the hits, they'd have jumped. Every k in lo..hi is tried; the frames that work are the window.
local combo_results = {}
if COMBOS then
  local SPECS = {}
  for _, e in ipairs(EXTRA) do SPECS[e[1]] = e[2] end
  for _, e in ipairs(GENERIC) do SPECS[e[1]] = e[2] end
  local function move_spec(name)
    if SPECS[name] then return SPECS[name] end
    local st, b = name:match("^(%a%a)%.(%u%u)$")
    if st then return spec(b, st == "cr" and "crouch" or "stand") end
    return nil
  end
  for item in COMBOS:gmatch("[^;]+") do
    local a, b, lo, hi = item:match("^(.-)>(.-)@(%d+)%-(%d+)$")
    local A, B = move_spec(a), move_spec(b)
    if A and B then
      local ok = {}
      for k = tonumber(lo), tonumber(hi) do
        local script = {}
        local n = #(B.pre or {})
        for i, c in ipairs(B.pre or {}) do script[k - n + i - 1] = c end
        script[k] = B.press
        if B.hold then for f = k + 1, k + 30 do script[f] = B.hold end end
        local mv = { pre = A.pre, press = A.press, hold = A.hold, script = script }
        local rec = run(mv, nil, "hit", { who = "p2", after_hit = true }, 80)
        local hits, last, air_before = 0, 0, false
        for f = 2, 80 do
          if rec[f].h2 > rec[f - 1].h2 then hits = hits + 1; last = f end
        end
        for f = 1, last do if rec[f].y2 > 0 then air_before = true end end
        local first_hit
        for f = 2, 80 do if rec[f].h2 > rec[f - 1].h2 then first_hit = f; break end end
        if hits >= 2 and not air_before and first_hit and first_hit < k and last > k then ok[#ok + 1] = k end
      end
      combo_results[#combo_results + 1] = { a = a, b = b, ok = ok }
      print(string.format("lab: combo %s > %s: %s", a, b, #ok > 0 and table.concat(ok, ",") or "no"))
      log("combo " .. a .. " > " .. b .. " " .. table.concat(ok, ","))
    end
  end
  local cf = io.open(DIR .. "mystic-watch\\combos-" .. chara .. "-" .. os.date("%Y%m%d-%H%M%S") .. TAG .. ".json", "w")
  cf:write('{"game":"sfiii3","chara":' .. chara .. ',"method":"A on frame 1, B pressed on frame k, P2 holds up from the first hit on; combo = 2+ damage events and P2 grounded until the last","combos":[\n')
  for i, r in ipairs(combo_results) do
    cf:write(string.format('  {"a":"%s","b":"%s","frames":[%s]}%s\n', r.a, r.b, table.concat(r.ok, ","), i < #combo_results and "," or ""))
  end
  cf:write("]}\n"); cf:close()
end

-- ---- combo exhibition (MYSTIC_LAB_EXHIBIT="A>B@k;...", MYSTIC_LAB_EXHIBIT_TOP=n): the combo video's footage --------
-- Measure every verified combo's damage at turbo, then play the n nastiest at normal speed, each three times from the
-- close state with a beat of standing before and after. The frame-number strip (as in spar's MYSTIC_REC) is drawn
-- every frame; each savestate load sends the counter back, so tools/crusty_video.py splits the take into one
-- segment per showing, in the order logged here.
local EXHIBIT = os.getenv("MYSTIC_LAB_EXHIBIT")
if EXHIBIT == "" then EXHIBIT = nil end
if EXHIBIT then
  ITEMS = {}
  local showing = 0                                  -- which showing is on screen (1-based); 0 between them
  gui.register(function()
    local f = rd(0x02007F00)
    for i = 0, 15 do
      local on = math.floor(f / 2 ^ i) % 2 == 1
      gui.box(i * 4, 0, i * 4 + 3, 3, on and 0xFFFFFFFF or 0x000000FF, on and 0xFFFFFFFF or 0x000000FF)
    end
    for i = 0, 7 do                                  -- second row: the showing's index, so segments name themselves
      local on = math.floor(showing / 2 ^ i) % 2 == 1
      gui.box(i * 4, 4, i * 4 + 3, 7, on and 0xFFFFFFFF or 0x000000FF, on and 0xFFFFFFFF or 0x000000FF)
    end
  end)
  local SPECS = {}
  for _, e in ipairs(EXTRA) do SPECS[e[1]] = e[2] end
  for _, e in ipairs(GENERIC) do SPECS[e[1]] = e[2] end
  local function move_spec(name)
    if SPECS[name] then return SPECS[name] end
    local st, b = name:match("^(%a%a)%.(%u%u)$")
    if st then return spec(b, st == "cr" and "crouch" or "stand") end
    return nil
  end
  local function combo_mv(a, b, k)
    local A, B = move_spec(a), move_spec(b)
    if not (A and B) then return nil end
    local script, n = {}, #(B.pre or {})
    for i, c in ipairs(B.pre or {}) do script[k - n + i - 1] = c end
    script[k] = B.press
    if B.hold then for f = k + 1, k + 30 do script[f] = B.hold end end
    return { pre = A.pre, press = A.press, hold = A.hold, script = script }
  end
  local list = {}
  for item in EXHIBIT:gmatch("[^;]+") do
    local a, b, k = item:match("^(.-)>(.-)@(%d+)$")
    local mv = a and combo_mv(a, b, tonumber(k))
    if mv then
      savestate.load(state)
      local life0 = rb(P2 + 0x9F)
      run(mv, nil, "hit", nil, 90)
      local dmg = life0 - rb(P2 + 0x9F)
      if dmg > 0 and dmg <= 160 then list[#list + 1] = { a = a, b = b, k = tonumber(k), dmg = dmg, mv = mv } end
      log(string.format("exhibit measure %s > %s @%s dmg %d", a, b, k, dmg))
    end
  end
  table.sort(list, function(x, y) return x.dmg > y.dmg end)
  local top = tonumber(os.getenv("MYSTIC_LAB_EXHIBIT_TOP") or "") or 3
  emu.speedmode("normal")
  savestate.load(state)
  for _ = 1, 360 do press({}, {}) end                 -- 6 s at normal speed: the recorder is surely rolling
  local shown = {}
  for i = 1, math.min(top, #list) do
    local c = list[i]
    for rep = 1, 3 do
      showing = #shown + 1
      run(c.mv, nil, "hit", nil, 110)                   -- the combo and its recovery (run loads the close state)
      for _ = 1, 20 do press({}, {}) end
      showing = 0
      shown[#shown + 1] = string.format('{"a":"%s","b":"%s","k":%d,"dmg":%d,"rep":%d}', c.a, c.b, c.k, c.dmg, rep)
    end
  end
  local ef = io.open(DIR .. "mystic-watch\\exhibit-" .. chara .. "-" .. os.date("%Y%m%d-%H%M%S") .. TAG .. ".json", "w")
  ef:write('{"game":"sfiii3","chara":' .. chara .. ',"measured":' .. #list .. ',"shown":[' .. table.concat(shown, ",") .. ']}\n')
  ef:close()
  log("done")
end
-- ---- punish search (MYSTIC_LAB_PUNISH="X;X;..", MYSTIC_LAB_PUNISHERS="Y;Y;.."): game-neutral ----------------------
-- P2 does X (one of its unsafe moves); P1 blocks it (crouching, or standing if X hits a crouch), then presses Y on
-- frame k (frame 1 = P2's press of X). Y punishes when P2, holding block from X's end, takes a hit anyway, and does so
-- both crouch-blocking and stand-blocking (an overhead or a low that only beats one guard is a mixup, not a punish).
-- k0 = P1's first frame free to act (binary search with the fastest button); Y is tried at k0 .. k0+2 (with its own
-- input lead-in before that). Needs only save/load, both players' inputs, a hit counter and the block flags.
local PUNISH = os.getenv("MYSTIC_LAB_PUNISH")
if PUNISH == "" then PUNISH = nil end
if PUNISH then
  ITEMS = {}
  local SPECS = {}
  for _, e in ipairs(EXTRA) do SPECS[e[1]] = e[2] end
  for _, e in ipairs(GENERIC) do SPECS[e[1]] = e[2] end
  for _, b in ipairs({ "LP", "MP", "HP", "LK", "MK", "HK" }) do
    SPECS["f." .. b] = SPECS["f." .. b] or cmd("fwd", b); SPECS["b." .. b] = SPECS["b." .. b] or cmd("back", b)
  end
  SPECS["throw"] = { pre = { { fwd = true } }, press = { fwd = true, btn = "LP", btn2 = "LK" } }
  local function move_spec(name)
    if SPECS[name] then return SPECS[name] end
    local st, b = name:match("^(%a%a)%.(%u%u)$")
    if st then return spec(b, st == "cr" and "crouch" or "stand") end
    return nil
  end
  local H1 = function() return rw(P1 + 0x33E) end
  local H2 = function() return rw(P2 + 0x33E) end
  local LIFE2 = function() return rb(P2 + 0x9F) end
  -- one exchange: returns { p1_hit = P1 got hit by X, blocked = P1 blocked X, acted = P1 had a box after k,
  --                         hit = P2 got hit at/after k, dmg = P2 life lost }
  local function exchange(X, guard, Y, k, p2guard, frames)
    savestate.load(state)
    local g1 = guard == "stand" and { back = true } or { back = true, down = true }
    local g2 = p2guard == "stand" and { back = true } or { back = true, down = true }
    for _, c in ipairs(X.pre or {}) do press(g1, c) end
    local h1, h2, life = H1(), H2(), LIFE2()
    local out = { p1_hit = false, blocked = false, acted = false, hit = false, dmg = 0 }
    local ypre = Y and (Y.pre or {}) or {}
    for f = 1, frames do
      local c1 = g1
      if Y then
        local i = f - k + #ypre + 1                -- lead-in on frames k-#pre .. k-1, the press on k
        if i >= 1 and i <= #ypre then c1 = ypre[i]
        elseif f == k then c1 = Y.press
        elseif f > k then c1 = Y.hold or {} end
      end
      local c2
      if f == 1 then c2 = X.press elseif f <= 6 then c2 = X.hold or {} else c2 = g2 end
      press(c1, c2)
      if H1() ~= h1 and (not Y or f < k) then out.p1_hit = true end
      if rb(P1 + 0x3D3) ~= 0 then out.blocked = true end
      if Y and f == k then out.gap = math.abs(rws(P1 + 0x64) - rws(P2 + 0x64)) end   -- the spacing it was tested at
      if Y and f >= k then
        if rb(P1 + 0x428) ~= 0 then out.acted = true end   -- attacking flag: the box vanishes on contact up close
        if H2() ~= h2 then out.hit = true end
      end
    end
    out.dmg = life - LIFE2()
    return out
  end
  local JAB = spec("LP", "crouch")
  local Ys = {}
  for y in (os.getenv("MYSTIC_LAB_PUNISHERS") or "cr.LP;st.LP;cr.MP;st.MP;cr.MK;st.MK;st.HP;cr.HP;st.HK;cr.HK;throw"):gmatch("[^;]+") do
    if move_spec(y) then Ys[#Ys + 1] = { name = y, spec = move_spec(y) } end
  end
  local rows = {}
  for xname in PUNISH:gmatch("[^;]+") do
    local X = move_spec(xname)
    local row = { x = xname, punishes = {} }
    if X then
      -- the guard that blocks X
      local guard = "crouch"
      local t = exchange(X, "crouch", nil, 0, "crouch", 90)
      if t.p1_hit then guard = "stand"; t = exchange(X, "stand", nil, 0, "crouch", 90) end
      row.guard, row.blocked = guard, t.blocked and not t.p1_hit
      if row.blocked then
        -- k0: the first frame a jab comes out (acting is monotonic in k once blockstun ends)
        local lo, hi = 2, 120
        local function acts(k) local e = exchange(X, guard, JAB, k, "crouch", k + 12); return e.acted end
        if acts(hi) then
          while lo < hi do local m = math.floor((lo + hi) / 2); if acts(m) then hi = m else lo = m + 1 end end
          row.k0 = lo
          for _, y in ipairs(Ys) do
            for k = row.k0, row.k0 + 2 do
              local a = exchange(X, guard, y.spec, k, "crouch", k + 50)
              if a.hit then
                local b = exchange(X, guard, y.spec, k, "stand", k + 50)
                if b.hit then
                  row.punishes[#row.punishes + 1] = { y = y.name, k = k, dmg = math.min(a.dmg, b.dmg), gap = a.gap or 0 }
                  break
                end
              end
            end
          end
        end
      end
    end
    rows[#rows + 1] = row
    local best = nil
    for _, p in ipairs(row.punishes) do if not best or p.dmg > best.dmg then best = p end end
    print(string.format("lab: punish %s (%s, k0 %s): %d punishes%s", xname, tostring(row.guard), tostring(row.k0),
      #row.punishes, best and (", best " .. best.y .. " " .. best.dmg) or ""))
    log("punish " .. xname)
  end
  local p2c = rw(P2 + 0x3C0)
  local pf = io.open(DIR .. "mystic-watch\\punish-" .. chara .. "-vs-" .. p2c .. "-" .. os.date("%Y%m%d-%H%M%S") .. TAG .. ".json", "w")
  pf:write(string.format('{"game":"sfiii3","punisher":%d,"attacker":%d,"method":%q,"rows":[\n', chara, p2c,
    "P2 does X (frame 1 = its press); P1 holds the guard that blocks it and presses Y on frame k (k0 = first frame a jab comes out, Y tried at k0..k0+2); a punish hits P2 both crouch- and stand-blocking; dmg = the smaller life loss"))
  for i, r in ipairs(rows) do
    local ps = {}
    for _, p in ipairs(r.punishes) do ps[#ps + 1] = string.format('{"y":"%s","k":%d,"dmg":%d,"gap":%d}', p.y, p.k, p.dmg, p.gap or 0) end
    pf:write(string.format('  {"x":"%s","guard":%s,"blocked":%s,"k0":%s,"punishes":[%s]}%s\n', r.x,
      r.guard and ('"' .. r.guard .. '"') or "null", tostring(r.blocked or false), tostring(r.k0 or "null"),
      table.concat(ps, ","), i < #rows and "," or ""))
  end
  pf:write("]}\n"); pf:close()
  log("done")                                -- the runner closes the emulator on this line
end
for _, item in ipairs(ITEMS) do
  do
    local name, btn, stance = item.name, item.btn, item.stance
    log("start " .. name)
    local rec = run(btn, stance, "block", nil, RUN, far)   -- whiff
    -- Hitstop: on contact both characters freeze (P1+0x45 counts it down) and the box stays out.
    -- Frame data doesn't count frozen frames, so they're left out of first_active, active and total.
    local first, active, frames, net, contact = nil, 0, {}, 0, nil
    for f = 1, RUN do
      local frozen = rec[f].frz > 0
      if not frozen then net = net + 1 end
      if not contact and (rec[f].blk ~= 0 or rec[f].h2 > rec[1].h2) then contact = f end
      if rec[f].box and not frozen then
        first = first or net
        active = active + 1
        frames[#frames + 1] = net
      end
    end
    -- effect probe (game-neutral): fired from out of reach at a standing-blocking P2 (high projectiles pass
    -- over a crouch). Contact from there means a ranged tool or a rush; how far I traveled tells them apart.
    local probe = run(btn, stance, "standblock", nil, RUN, far)
    local far_contact, travel = nil, 0
    for f = 1, RUN do
      if not far_contact and (probe[f].blk ~= 0 or probe[f].h2 > probe[1].h2) then far_contact = f end
      travel = math.max(travel, probe[1].gap - probe[f].gap)
    end
    local close = run(btn, stance, "block", nil, 40)
    contact = nil
    for f = 1, 40 do
      if not contact and (close[f].blk ~= 0 or close[f].h2 > close[1].h2) then contact = f end
    end
    local r = { move = name, first_active = first, active = active, box_frames = frames, contact = contact,
                far_contact = far_contact, travel = travel, far_gap = far_gap,
                anim = rec[2] and rec[2].anim }
    for f = 1, RUN do
      if rec[f].reach then r.reach = math.max(r.reach or 0, rec[f].reach); r.top = math.max(r.top or -999, rec[f].top) end
    end
    do  -- no box (a fireball): still measure total and advantage, searching from frame 1
      local lo = first or 1
      local p1_whiff = earliest_jump(btn, stance, "block", "p1", lo, RUN - 30, far)
      local p1_free = earliest_jump(btn, stance, "block", "p1", lo, RUN - 30)
      local p2_free_b = earliest_jump(btn, stance, "block", "p2", 1, RUN - 30)
      local p2_free_h = earliest_jump(btn, stance, "hit", "p2", 1, RUN - 30)
      local p1_free_h = earliest_jump(btn, stance, "hit", "p1", lo, RUN - 30)
      r.total = p1_whiff and (p1_whiff - 1) or nil   -- on whiff: no hitstop to subtract
      r.adv_block = (p1_free and p2_free_b) and (p2_free_b - p1_free) or nil
      local p2_jab_b = earliest_jab(btn, stance, "block", 1, RUN - 30)
      local p2_jab_h = earliest_jab(btn, stance, "hit", 1, RUN - 30)
      r.adv_block_jab = (p1_free and p2_jab_b) and (p2_jab_b - p1_free) or nil
      r.adv_hit_jab = (p1_free_h and p2_jab_h) and (p2_jab_h - p1_free_h) or nil
      r.adv_hit = (p1_free_h and p2_free_h) and (p2_free_h - p1_free_h) or nil
    end
    results[#results + 1] = r
    log(name .. " total " .. tostring(r.total))
    print(string.format("lab: %-7s first_active %s active %d total %s adv block %s hit %s", name,
      tostring(r.first_active), r.active, tostring(r.total), tostring(r.adv_block), tostring(r.adv_hit)))
  end
end
end
log("done")
emu.speedmode("normal")
savestate.load(state)

-- ---- write -----------------------------------------------------------------------------------------
local out = io.open(DIR .. "mystic-watch\\lab-" .. chara .. "-" .. os.date("%Y%m%d-%H%M%S") .. TAG .. ".json", "w")
if not out then error("lab: can't write results to " .. DIR .. "mystic-watch") end
out:write(string.format('{"game":"sfiii3","chara":%d,"gap":%d,"far_gap":%d,"jump_latency":[%s,%s],"jump_latency_crouch":[%s,%s],"jab_latency_p2":%s,"conventions":%q,"moves":[\n',
  chara, gap, far_gap, tostring(J1), tostring(J2), tostring(J1c), tostring(J2c), tostring(L2),
  "press frame = 1; first_active, active, box_frames, total measured on whiff (far state); first_active = first frame with an attack box; total = frames before P1 can start a jump; contact = frame P2 first blocks at the close gap; far_contact = frame P2 (standing block) is first touched from the far gap, travel = how much closer P1 got (ranged tool vs rush); adv = P2 earliest jump - P1 earliest jump at the close gap"))
for i, r in ipairs(results) do
  local bf = table.concat(r.box_frames, ",")
  out:write(string.format('  {"move":"%s","first_active":%s,"active":%d,"box_frames":[%s],"contact":%s,"hitstop":%s,"total":%s,"adv_block":%s,"adv_hit":%s,"adv_block_jab":%s,"adv_hit_jab":%s,"reach":%s,"top":%s,"anim":%s,"far_contact":%s,"travel":%s}%s\n',
    r.move, tostring(r.first_active or "null"), r.active, bf, tostring(r.contact or "null"), tostring(r.hitstop or "null"), tostring(r.total or "null"),
    tostring(r.adv_block or "null"), tostring(r.adv_hit or "null"),
    tostring(r.adv_block_jab or "null"), tostring(r.adv_hit_jab or "null"),
    tostring(r.reach or "null"), tostring(r.top or "null"), tostring(r.anim or "null"),
    tostring(r.far_contact or "null"), tostring(r.travel or 0), i < #results and "," or ""))
end
out:write("]}\n")
out:close()
print("lab: done; results in mystic-watch/")
