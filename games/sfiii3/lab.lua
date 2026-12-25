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
local P1, P2 = 0x02068C6C, 0x02069104
local rb, rbs, rw, rws, rd = memory.readbyte, memory.readbytesigned, memory.readword, memory.readwordsigned, memory.readdword

local CLOSE = tonumber(os.getenv("MYSTIC_LAB_DISTANCE") or "") or 50   -- target gap for the saved state
local RUN = 90                                                          -- frames recorded per run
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
local state = savestate.create(DIR .. "mystic-watch\\lab-close.fs")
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
local far = savestate.create(DIR .. "mystic-watch\\lab-far.fs")
savestate.save(far)
savestate.load(state)
print(string.format("lab: saved states, chara %d, gap %d / far %d", chara, gap, far_gap))
emu.speedmode("turbo")

-- ---- one run ---------------------------------------------------------------------------------------
-- stance "stand"/"crouch"; p2mode "block"/"hit"; jump_at = { who = "p1"/"p2", k = frame } or nil
-- Frame 1 is the press. Crouch moves hold down for 4 frames first (the press still counts as frame 1).
local function run(btn, stance, p2mode, jump_at, frames, st)
  savestate.load(st or state)
  local down = stance == "crouch"
  local p2hold = (p2mode == "block") and { back = true, down = true } or {}
  if down then for _ = 1, 4 do press({ down = true }, p2hold) end end
  local rec = {}
  for f = 1, frames do
    local c1 = { down = down }
    local c2 = { back = p2hold.back, down = p2hold.down }
    if f == 1 then c1.btn = btn end
    if jump_at and jump_at.jab and f == jump_at.k then
      c2 = { btn = "LP" }
    elseif jump_at and not jump_at.jab and f >= jump_at.k then
      if jump_at.who == "p1" then c1 = { up = true } else c2 = { up = true } end
    end
    press(c1, c2)
    rec[f] = { box = box(P1), box2 = box(P2), atk2 = rb(P2 + 0x428), y1 = y(P1), y2 = y(P2), h2 = rw(P2 + 0x33E),
               frz = rb(P1 + 0x45), blk = rb(P2 + 0x3D3) }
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

-- earliest k such that pressing up from frame k makes `who` airborne by frame k + J - 1
local function earliest_jump(btn, stance, p2mode, who, lo, hi, st)
  -- the jump starts from whatever posture the character holds: P2 crouch-blocks in "block" mode,
  -- P1 holds down through crouching moves
  local J
  if who == "p1" then J = (stance == "crouch") and J1c or J1
  else J = (p2mode == "block") and J2c or J2 end
  local function ok(k)
    local rec = run(btn, stance, p2mode, { who = who, k = k }, k + J + 1, st)
    local yy = rec[k + J - 1]
    return yy and ((who == "p1" and yy.y1 or yy.y2) > 0)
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
for _, stance in ipairs({ "stand", "crouch" }) do
  for _, btn in ipairs(ORDER) do
    local name = (stance == "crouch" and "cr." or "st.") .. btn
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
    local close = run(btn, stance, "block", nil, 40)
    contact = nil
    for f = 1, 40 do
      if not contact and (close[f].blk ~= 0 or close[f].h2 > close[1].h2) then contact = f end
    end
    local r = { move = name, first_active = first, active = active, box_frames = frames, contact = contact }
    if first then
      local p1_whiff = earliest_jump(btn, stance, "block", "p1", first, RUN - 30, far)
      local p1_free = earliest_jump(btn, stance, "block", "p1", first, RUN - 30)
      local p2_free_b = earliest_jump(btn, stance, "block", "p2", 1, RUN - 30)
      local p2_free_h = earliest_jump(btn, stance, "hit", "p2", 1, RUN - 30)
      local p1_free_h = earliest_jump(btn, stance, "hit", "p1", first, RUN - 30)
      r.total = p1_whiff and (p1_whiff - 1) or nil   -- on whiff: no hitstop to subtract
      r.adv_block = (p1_free and p2_free_b) and (p2_free_b - p1_free) or nil
      local p2_jab_b = earliest_jab(btn, stance, "block", 1, RUN - 30)
      local p2_jab_h = earliest_jab(btn, stance, "hit", 1, RUN - 30)
      r.adv_block_jab = (p1_free and p2_jab_b) and (p2_jab_b - p1_free) or nil
      r.adv_hit_jab = (p1_free_h and p2_jab_h) and (p2_jab_h - p1_free_h) or nil
      r.adv_hit = (p1_free_h and p2_free_h) and (p2_free_h - p1_free_h) or nil
    end
    results[#results + 1] = r
    print(string.format("lab: %-7s first_active %s active %d total %s adv block %s hit %s", name,
      tostring(r.first_active), r.active, tostring(r.total), tostring(r.adv_block), tostring(r.adv_hit)))
  end
end
emu.speedmode("normal")
savestate.load(state)

-- ---- write -----------------------------------------------------------------------------------------
local out = io.open(DIR .. "mystic-watch\\lab-" .. chara .. "-" .. os.date("%Y%m%d-%H%M%S") .. ".json", "w")
if not out then error("lab: can't write results to " .. DIR .. "mystic-watch") end
out:write(string.format('{"game":"sfiii3","chara":%d,"gap":%d,"far_gap":%d,"jump_latency":[%s,%s],"jump_latency_crouch":[%s,%s],"jab_latency_p2":%s,"conventions":%q,"moves":[\n',
  chara, gap, far_gap, tostring(J1), tostring(J2), tostring(J1c), tostring(J2c), tostring(L2),
  "press frame = 1; first_active, active, box_frames, total measured on whiff (far state); first_active = first frame with an attack box; total = frames before P1 can start a jump; contact = frame P2 first blocks at the close gap; adv = P2 earliest jump - P1 earliest jump at the close gap"))
for i, r in ipairs(results) do
  local bf = table.concat(r.box_frames, ",")
  out:write(string.format('  {"move":"%s","first_active":%s,"active":%d,"box_frames":[%s],"contact":%s,"hitstop":%s,"total":%s,"adv_block":%s,"adv_hit":%s,"adv_block_jab":%s,"adv_hit_jab":%s}%s\n',
    r.move, tostring(r.first_active or "null"), r.active, bf, tostring(r.contact or "null"), tostring(r.hitstop or "null"), tostring(r.total or "null"),
    tostring(r.adv_block or "null"), tostring(r.adv_hit or "null"),
    tostring(r.adv_block_jab or "null"), tostring(r.adv_hit_jab or "null"), i < #results and "," or ""))
end
out:write("]}\n")
out:close()
print("lab: done; results in mystic-watch/")
