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

-- RUN_PRELUDE (set by the combo search when it wants a full super meter) runs after every state load
local RUN_PRELUDE
-- p2mode "crouchhit": P2 crouches (no guard) until the first hit, then holds up like "hit"
local function run(btn, stance, p2mode, jump_at, frames, st)
  savestate.load(st or state)
  if RUN_PRELUDE then RUN_PRELUDE() end
  local mv = spec(btn, stance)
  local hold = mv.hold or {}
  local p2hold = (p2mode == "block") and { back = true, down = true } or (p2mode == "standblock") and { back = true } or {}
  if p2mode == "crouchhit" then
    p2hold = { down = true }
    for _ = 1, 10 do press({}, p2hold) end
  end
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
      -- combo search: once hit, P2 tries to block (jump_at.guard: crouching or standing; the test runs both). It
      -- used to hold up, and a jump's grounded startup frames can be hit, so 1-3 frame gaps counted (bet #308)
      if hit_seen then c2 = jump_at.guard or { up = true } elseif p2mode == "crouchhit" then c2 = { down = true } end
    elseif jump_at and not jump_at.jab and f >= jump_at.k then
      if jump_at.who == "p1" then c1 = { up = true } else c2 = { up = true } end
    end
    press(c1, c2)
    local rch, top = box_geo(P1)
    rec[f] = { box = box(P1), box2 = box(P2), reach = rch, top = top, anim = rw(P1 + 0x202), atk2 = rb(P2 + 0x428), y1 = y(P1), y2 = y(P2), h2 = rw(P2 + 0x33E), l2 = rb(P2 + 0x9F), stock = rb(0x020695BF),
               frz = rb(P1 + 0x45), blk = rb(P2 + 0x3D3), gap = math.abs(x(P1) - x(P2)) }
    if rec[f].h2 ~= h2_0 then hit_seen = true end
    if jump_at and jump_at.stop_air_before and f < jump_at.stop_air_before and rec[f].y2 > 0 then break end   -- already no combo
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

-- ---- jump probe (MYSTIC_LAB_JUMP_PROBE=1): P1's height per frame for crouch-to-jump input sequences, to compare
-- how inputs reach the game here and on the fast lab (tools/fastlab)
if (os.getenv("MYSTIC_LAB_JUMP_PROBE") or "") ~= "" then
  ITEMS = {}
  local seqs = { { "stand>up", false, { "Up" } }, { "down>up", true, { "Up" } }, { "down>neutral>up", true, { "N", "Up" } },
                 { "down>up+down>up", true, { "UpDown", "Up" } } }
  for _, sq in ipairs(seqs) do
    savestate.load(state)
    for _ = 1, 10 do press(sq[2] and { down = true } or {}, {}) end
    local ys = {}
    for f = 1, 10 do
      local stp = sq[3][math.min(f, #sq[3])]
      press(stp == "Up" and { up = true } or stp == "UpDown" and { up = true, down = true } or {}, {})
      ys[#ys + 1] = y(P1)
    end
    log("jump " .. sq[1] .. " " .. table.concat(ys, ","))
  end
  log("done")
end

-- ---- meter probe (MYSTIC_LAB_METER_PROBE=1): which bytes are the super meter? ---------------------------------
-- A special that hits builds meter; standing still doesn't. Bytes that rose after a hadoken-type special on hit, and
-- held still over the same frames idle, are the candidates; each is logged with its before and after values.
if (os.getenv("MYSTIC_LAB_METER_PROBE") or "") ~= "" then
  ITEMS = {}
  local ranges = { { 0x02068000, 0x0206A000 }, { 0x02010000, 0x02012000 }, { 0x02028000, 0x02029000 } }
  local function snap()
    local t = {}
    for _, r in ipairs(ranges) do for a = r[1], r[2] - 1 do t[a] = rb(a) end end
    return t
  end
  local sp = chara == 11 and EXTRA[5][2] or GENERIC[2][2]
  savestate.load(state); local s0 = snap()
  for _ = 1, 100 do press({}, {}) end
  local idle = snap()
  savestate.load(state)
  local mv = spec(sp)
  for _, c in ipairs(mv.pre or {}) do press(c, {}) end
  press(mv.press, {})
  for _ = 1, 99 - #(mv.pre or {}) do press({}, {}) end
  local hit = snap()
  local n = 0
  for _, r in ipairs(ranges) do
    for a = r[1], r[2] - 1 do
      if idle[a] == s0[a] and hit[a] > s0[a] and n < 60 then
        n = n + 1
        log(string.format("meter? %08X %d -> %d", a, s0[a], hit[a]))
      end
    end
  end
  log("meter probe: " .. n .. " candidates")
  log("done")
end

-- ---- super meter: P1's gauge (found by the meter probe above), its stock count and their maxima ------------------
-- Found by experiment (MYSTIC_LAB_METER_PROBE, MYSTIC_LAB_STOCK_PROBE): the gauge rises when a special hits; when it
-- wraps, the stock at 0x020695BF steps up (the one a super spends) and so does the HUD's copy at 0x020286AB.
local GAUGE, STOCK, STOCK_HUD, STOCK_MAX = 0x020695B5, 0x020695BF, 0x020286AB, 0x020695BD
local function fill_meter()
  local n = math.max(rb(STOCK_MAX), 1)
  memory.writebyte(STOCK, n); memory.writebyte(STOCK_HUD, n)
end
local function qcf2(b) return { pre = { { down = true }, { down = true, fwd = true }, { fwd = true }, {}, { down = true }, { down = true, fwd = true } },
  press = { fwd = true, btn = b } } end
local function qcb2(b) return { pre = { { down = true }, { down = true, back = true }, { back = true }, {}, { down = true }, { down = true, back = true } },
  press = { back = true, btn = b } } end
local function ex(m, b, b2) local s = m(b); s.press.btn2 = b2; return s end
local SUPERS = {
  { "qcf2+P", qcf2("HP") }, { "qcf2+K", qcf2("HK") }, { "qcb2+P", qcb2("HP") }, { "qcb2+K", qcb2("HK") },
  { "ex.qcf+P", ex(qcf, "LP", "MP") }, { "ex.qcf+K", ex(qcf, "LK", "MK") }, { "ex.qcb+P", ex(qcb, "LP", "MP") },
  { "ex.qcb+K", ex(qcb, "LK", "MK") }, { "ex.dp+P", ex(dp, "LP", "MP") }, { "ex.dp+K", ex(dp, "LK", "MK") },
}
-- the stock probe: hadoken on hit until the gauge wraps (a bar filled); the bytes that stepped by +1 right then
if (os.getenv("MYSTIC_LAB_STOCK_PROBE") or "") ~= "" then
  ITEMS = {}
  local ranges = { { 0x02010000, 0x02030000 }, { 0x02068000, 0x0206A000 } }
  local function snap() local t = {} for _, r in ipairs(ranges) do for a = r[1], r[2] - 1 do t[a] = rb(a) end end return t end
  savestate.load(state)
  local sp = chara == 11 and EXTRA[5][2] or GENERIC[2][2]
  local prev, before, wraps = rb(GAUGE), snap(), 0
  for i = 1, 60 do
    if wraps == 0 then before = snap() end
    for _, c in ipairs(sp.pre or {}) do press(c, {}) end
    press(sp.press, {})
    for _ = 1, 70 do
      press({}, {}); memory.writebyte(P2 + 0x9F, 160)
      local g = rb(GAUGE)
      if g < prev then
        wraps = wraps + 1
        local now = snap()
        for _, r in ipairs(ranges) do for a = r[1], r[2] - 1 do
          if now[a] == before[a] + 1 then log(string.format("stock? wrap %d %08X %d -> %d", wraps, a, before[a], now[a])) end
        end end
        log(string.format("wrap %d after hadoken %d: gauge %d -> %d", wraps, i, prev, g))
        for _ = 1, 60 do press({}, {}) end
        local metered = savestate.create(DIR .. "mystic-watch\\lab-meter" .. TAG .. ".fs"); savestate.save(metered)
        local function try(e, st, label, poke)
          savestate.load(st); if poke then poke() end
          local l0 = rb(P2 + 0x9F)
          for _, c in ipairs(e[2].pre or {}) do press(c, {}) end
          press(e[2].press, {})
          local stock_lo = 99
          for _ = 1, 150 do press({}, {}); stock_lo = math.min(stock_lo, rb(STOCK)) end
          log(string.format("super %s %s dmg %d stock min %d", label, e[1], l0 - rb(P2 + 0x9F), stock_lo))
        end
        for _, e in ipairs(SUPERS) do try(e, metered, "earned") end
        for _, e in ipairs(SUPERS) do try(e, state, "none") end
        for _, e in ipairs(SUPERS) do try(e, state, "filled", fill_meter) end
      end
      prev = g
      if wraps >= 1 then break end
    end
    if wraps >= 1 then break end
  end
  log("done")
end

if (os.getenv("MYSTIC_LAB_SUPER_PROBE") or "") ~= "" then
  ITEMS = {}
  savestate.load(state)
  log(string.format("meter: gauge %d stock %d/%d", rb(GAUGE), rb(STOCK), rb(STOCK_MAX)))
  for _, fill in ipairs({ false, true }) do
    for _, e in ipairs(SUPERS) do
      savestate.load(state)
      if fill then fill_meter() end
      local l0 = rb(P2 + 0x9F)
      local mv = e[2]
      for _, c in ipairs(mv.pre or {}) do press(c, {}) end
      press(mv.press, {})
      for _ = 1, 150 do press({}, {}) end
      log(string.format("super %s %s dmg %d gauge after %d stock %d", fill and "full" or "asis", e[1], l0 - rb(P2 + 0x9F), rb(GAUGE), rb(STOCK)))
    end
  end
  log("done")
end

-- ---- combos: chains of any length ------------------------------------------------------------------------------
-- A chain is "A>B@k>C@k2...": A pressed on frame 1, B on frame k, C on k2 (each press frame counted from A's). Each
-- move's own inputs (its motion) go in the frames before its press. P2 holds up from the first hit on (crouching
-- until then in "crouchhit"), so any free frame between hits lets them out: a chain combos when P2 stays grounded to
-- the last hit, the first hit lands before B's press, every later move lands a hit after its own press (before the
-- next press), and a super or EX move (a name from SUPERS) actually spends stock.
local IS_METERED = {}
for _, e in ipairs(SUPERS) do IS_METERED[e[1]] = true end
local CSPECS = {}
for _, e in ipairs(EXTRA) do CSPECS[e[1]] = e[2] end
for _, e in ipairs(GENERIC) do CSPECS[e[1]] = e[2] end
for _, e in ipairs(SUPERS) do CSPECS[e[1]] = e[2] end
local function move_spec(name)
  if CSPECS[name] then return CSPECS[name] end
  local st, b = name:match("^(%a%a)%.(%u%u)$")
  if st then return spec(b, st == "cr" and "crouch" or "stand") end
  return nil
end
-- parse "A>B@9>C@20-30" into { {name=A,k=1}, {name=B,k=9}, {name=C,lo=20,hi=30} }
local function chain_parse(str)
  local out = {}
  for part in str:gmatch("[^>]+") do
    local name, lo, hi = part:match("^(.-)@(%d+)%-(%d+)$")
    if name then out[#out + 1] = { name = name, lo = tonumber(lo), hi = tonumber(hi) }
    else
      local n2, k = part:match("^(.-)@(%d+)$")
      if n2 then out[#out + 1] = { name = n2, k = tonumber(k) } else out[#out + 1] = { name = part, k = 1 } end
    end
  end
  return out
end
local function chain_mv(names, ks)
  local A = move_spec(names[1])
  if not A then return nil end
  local script = {}
  for i = 2, #names do
    local B, k = move_spec(names[i]), ks[i]
    if not B then return nil end
    local n = #(B.pre or {})
    for j, c in ipairs(B.pre or {}) do script[k - n + j - 1] = c end
    script[k] = B.press
    if B.hold then for f = k + 1, k + 30 do script[f] = B.hold end end
  end
  return { pre = A.pre, press = A.press, hold = A.hold, script = script }
end
-- run a chain; returns combo?, damage
local chain_once
local function chain_test(names, ks, p2mode)       -- true only if every move lands with P2 blocking low and high
  local ok1, d1 = chain_once(names, ks, p2mode, { back = true, down = true })
  if not ok1 then return false, 0 end
  local ok2, d2 = chain_once(names, ks, p2mode, { back = true })
  if not ok2 then return false, 0 end
  return true, math.max(d1, d2)
end
chain_once = function(names, ks, p2mode, guard)
  local mv = chain_mv(names, ks)
  if not mv then return false, 0 end
  local rec = run(mv, nil, p2mode, { who = "p2", after_hit = true, guard = guard, stop_air_before = ks[#ks] }, ks[#ks] + 100)
  local F = #rec
  if F < ks[#ks] then return false, 0 end
  local hitf = {}
  for f = 2, F do if rec[f].h2 > rec[f - 1].h2 then hitf[#hitf + 1] = f end end
  if #hitf < #names then return false, 0 end
  local last = hitf[#hitf]
  for f = 1, last do if rec[f].y2 > 0 then return false, 0 end end
  if hitf[1] >= ks[2] then return false, 0 end
  for i = 2, #names do
    local lo, hi, landed = ks[i], ks[i + 1] or F, false
    for _, f in ipairs(hitf) do if f > lo and f <= hi then landed = true end end
    if not landed then return false, 0 end
    if IS_METERED[names[i]] then
      local s0, spent = rec[math.max(ks[i] - 1, 1)].stock, false
      for f = ks[i], math.min(F, (ks[i + 1] or F)) do if rec[f].stock < s0 then spent = true end end
      if not spent then return false, 0 end
    end
  end
  local l0 = rec[1].l2
  return true, (l0 - rec[F].l2) % 256
end

-- ---- combo search (MYSTIC_LAB_COMBOS="chain;chain;...", the last move given as @lo-hi) ----------------------
-- MYSTIC_LAB_COMBO_P2=crouch tests against a crouching P2; MYSTIC_LAB_COMBO_METER=1 fills the super meter first.
-- Every k in lo..hi is tried for the last press; the frames that work are its window.
local COMBO_P2 = (os.getenv("MYSTIC_LAB_COMBO_P2") or "") == "crouch" and "crouchhit" or "hit"
local COMBO_METER = (os.getenv("MYSTIC_LAB_COMBO_METER") or "") ~= ""
local combo_results = {}
if COMBOS then
  if COMBO_METER then RUN_PRELUDE = fill_meter end
  -- which supers and EX moves this character has on this art: each, from neutral with the meter full, must spend
  -- stock; a chain that names any other is skipped untested
  local real = {}
  if COMBO_METER then
    for _, e in ipairs(SUPERS) do
      savestate.load(state); fill_meter()
      local s0, spent = rb(STOCK), false
      for _, c in ipairs(e[2].pre or {}) do press(c, {}) end
      press(e[2].press, {})
      for _ = 1, 150 do press({}, {}); if rb(STOCK) < s0 then spent = true; break end end   -- the super flash comes first
      real[e[1]] = spent
      log("metered " .. e[1] .. " " .. (spent and "yes" or "no"))
    end
  end
  for item in COMBOS:gmatch("[^;]+") do
    local ch = chain_parse(item)
    local tail = ch[#ch]
    local named_ok = true
    for _, m in ipairs(ch) do if IS_METERED[m.name] and not real[m.name] then named_ok = false end end
    if #ch >= 2 and tail.lo and named_ok then
      local names, ks = {}, {}
      for i, m in ipairs(ch) do names[i] = m.name; ks[i] = m.k end
      -- every other frame, then outward from each frame that works until the window ends: the same windows,
      -- half the runs where nothing combos (a 1-frame link can fall between samples)
      local res = {}
      local function at(k)
        if k < tail.lo or k > tail.hi then return false end
        if res[k] == nil then
          ks[#ch] = k
          local good, d = chain_test(names, ks, COMBO_P2)
          res[k] = good and d or false
        end
        return res[k]
      end
      for k = tail.lo, tail.hi, 2 do
        if at(k) then
          local j = k - 1; while at(j) do j = j - 1 end
          j = k + 1; while at(j) do j = j + 1 end
        end
      end
      local ok, dmg = {}, {}
      for k = tail.lo, tail.hi do if res[k] then ok[#ok + 1] = k; dmg[#dmg + 1] = res[k] end end
      local prefix = item:match("^(.*)>[^>]*$")
      combo_results[#combo_results + 1] = { a = ch[1].name, b = tail.name, prefix = prefix, n = #ch, ok = ok, dmg = dmg }
      log("combo " .. prefix .. " > " .. tail.name .. " " .. table.concat(ok, ",") .. (#dmg > 0 and (" dmg " .. table.concat(dmg, ",")) or ""))
    end
  end
  RUN_PRELUDE = nil
  local cf = io.open(DIR .. "mystic-watch\\combos-" .. chara .. "-" .. os.date("%Y%m%d-%H%M%S") .. TAG .. ".json", "w")
  cf:write('{"game":"sfiii3","chara":' .. chara .. ',"p2":"' .. COMBO_P2 .. '","meter":' .. tostring(COMBO_METER) ..
    ',"method":"moves pressed on the given frames, the last tried on each frame of its range; P2 holds up from the first hit on; combo = P2 grounded to the last hit, each move landing after its press, supers and EX moves spending stock","combos":[\n')
  for i, r in ipairs(combo_results) do
    cf:write(string.format('  {"a":"%s","b":"%s","prefix":"%s","n":%d,"frames":[%s],"dmg":[%s]}%s\n', r.a, r.b, r.prefix, r.n,
      table.concat(r.ok, ","), table.concat(r.dmg, ","), i < #combo_results and "," or ""))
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
  -- an item is a chain with every press frame fixed, "A>B@k>C@k2", optionally "|cm": c = P2 crouching, m = full meter
  local list = {}
  for item in EXHIBIT:gmatch("[^;]+") do
    local chs, flags = item:match("^([^|]*)|?(.*)$")
    local ch = chain_parse(chs)
    local names, ks = {}, {}
    for i, m in ipairs(ch) do names[i] = m.name; ks[i] = m.k or 1 end
    local mv = #ch >= 2 and chain_mv(names, ks)
    if mv then
      local p2m = flags:find("c") and "crouchhit" or "hit"
      local pre = flags:find("m") and fill_meter or nil
      RUN_PRELUDE = pre
      local good, dmg = chain_test(names, ks, p2m)
      RUN_PRELUDE = nil
      if good and dmg > 0 and dmg <= 160 then
        list[#list + 1] = { a = names[1], b = table.concat(names, ">", 2), chain = chs, k = ks[2], dmg = dmg, mv = mv,
                            p2m = p2m, pre = pre, flags = flags, n = #names }
      end
      log(string.format("exhibit measure %s |%s dmg %d%s", chs, flags, dmg, good and "" or " (no combo)"))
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
      RUN_PRELUDE = c.pre
      run(c.mv, nil, c.p2m, nil, 110 + c.n * 20)        -- the combo and its recovery (run loads the close state)
      RUN_PRELUDE = nil
      for _ = 1, 20 do press({}, {}) end
      showing = 0
      shown[#shown + 1] = string.format('{"a":"%s","b":"%s","k":%d,"chain":"%s","flags":"%s","dmg":%d,"rep":%d}',
        c.a, c.b, c.k, c.chain, c.flags, c.dmg, rep)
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
