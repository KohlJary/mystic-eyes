-- Ken sparring partner (loaded by perception.load_hands: no memory, no controller, only `seen`).
--
-- It sees the screen through a reaction delay and returns intents (relative: fwd/back/up/down, button names).
-- Its choices lean on Ken's measured frame data (knowledge/sfiii3/ken-normals.json, lab run 5):
--   cr.LP 4f startup, +3 on block   cr.MP 5f, +3/+4   cr.MK 6f, cancels into specials, -4 on block (wiki)
--   cl.MP 4f, frame-trap tool        cr.HP 7f, anti-air  cr.HK 6f sweep, -14 on block: only as a whiff punish
-- Habits are deliberate and readable, like a human's: the point is to give Kohl something to learn against.
-- H.level (0..1, set by the runner) scales how often it reacts and how hard it presses.

local H = { level = 0.6, current = nil }

local rng = 2463534242
local function rand(n)                       -- xorshift-ish LCG, no os/math.random needed
  rng = (rng * 1103515245 + 12345) % 2147483648
  return rng % n
end
local function chance(p) return rand(1000) < p * 1000 end

-- ---- routines: lists of { frames, intent } ------------------------------------------------------------
local function seq(...) return { ... } end
local R = {
  walk_in     = seq({ 14, { fwd = true } }),
  walk_out    = seq({ 12, { back = true } }),
  dash_in     = seq({ 1, { fwd = true } }, { 2, {} }, { 1, { fwd = true } }, { 14, {} }),
  wait        = seq({ 10, {} }),
  guard       = seq({ 16, { back = true, down = true } }),   -- a patient player sits in down-back
  block_low   = seq({ 14, { back = true, down = true } }),
  block_high  = seq({ 14, { back = true } }),
  crmk        = seq({ 1, { down = true, mk = true } }, { 26, { down = true } }),
  crmk_fb     = seq({ 1, { down = true, mk = true } }, { 4, { down = true } }, { 2, { down = true, fwd = true } },
                    { 1, { fwd = true } }, { 1, { fwd = true, lp = true } }, { 30, {} }),
  crmp        = seq({ 1, { down = true, mp = true } }, { 16, { down = true } }),
  stmk        = seq({ 1, { mk = true } }, { 30, {} }),
  sweep       = seq({ 1, { down = true, hk = true } }, { 36, { down = true } }),
  chain_low   = seq({ 1, { down = true, lk = true } }, { 5, { down = true } }, { 1, { down = true, lp = true } },
                    { 5, { down = true } }, { 1, { down = true, lp = true } }, { 14, { down = true } }),
  clmp        = seq({ 1, { mp = true } }, { 18, {} }),
  throw       = seq({ 1, { fwd = true, lp = true, lk = true } }, { 24, {} }),
  hadoken     = seq({ 1, { down = true } }, { 1, { down = true, fwd = true } }, { 1, { fwd = true, lp = true } },
                    { 40, {} }),
  shoryu      = seq({ 1, { fwd = true } }, { 1, { down = true } }, { 1, { down = true, fwd = true, lp = true } },
                    { 45, {} }),
  crhp        = seq({ 1, { down = true, hp = true } }, { 28, { down = true } }),
  jump_in     = seq({ 1, { up = true, fwd = true } }, { 16, {} }, { 1, { hk = true } }, { 30, {} }),
  neutral_jmk = seq({ 1, { up = true } }, { 8, {} }, { 1, { mk = true } }, { 34, {} }),
}

local cur, step, left = nil, 0, 0
local function start(name)
  cur, step, left = R[name], 1, R[name][1][1]
  H.current = name
end
local function busy() return cur ~= nil end
local function advance()
  local intent = cur[step][2]
  left = left - 1
  if left <= 0 then
    step = step + 1
    if cur[step] then left = cur[step][1] else cur = nil end
  end
  return intent
end

-- weighted pick: { {"name", weight}, ... }
local function pick(list)
  local total = 0
  for _, e in ipairs(list) do total = total + e[2] end
  local r = rand(total)
  for _, e in ipairs(list) do
    if r < e[2] then return e[1] end
    r = r - e[2]
  end
  return list[#list][1]
end

-- ---- memory of the last few seen frames (what a human remembers from a moment ago) -------------------
local prev = nil          -- previous seen
local last_attack = -999  -- frame (as seen) when they last were visibly attacking
local guarded = 0         -- frames spent guarding under the current pressure
local was_down = false
local their_jump_seen = false

-- seen -> intent. Called once per frame.
function H.step(seen)
  local me, them, d = seen.me, seen.them, seen.distance
  local L = H.level

  -- an interrupt: a jump coming at me is answered even mid-walk (not mid-attack)
  local approaching = prev and math.abs(them.x - me.x) < math.abs(prev.them.x - prev.me.x)
  if them.airborne and not their_jump_seen then
    their_jump_seen = true
    local walking = cur == R.walk_in or cur == R.walk_out or cur == R.wait or cur == R.guard or cur == nil
    if walking and not me.airborne and not me.down and d < 170 and approaching ~= false
       and chance(0.25 + 0.6 * L) then
      start(chance(0.55) and "shoryu" or "crhp")
    end
  end
  if not them.airborne then their_jump_seen = false end

  -- an attack seen coming while I'm idle or walking: block it (crouching: most of what's coming is low/mid)
  if them.attacking and not (prev and prev.them.attacking) and d < 150 and not me.airborne then
    local walking = cur == R.walk_in or cur == R.walk_out or cur == R.wait or cur == R.guard or cur == nil
    if walking and chance(0.35 + 0.55 * L) then start(them.airborne and "block_high" or "block_low") end
  end

  prev = seen
  if them.attacking then last_attack = seen.frame end
  local pressured = seen.frame - last_attack < 40 and d < 130 and not them.airborne

  -- under pressure: a person doesn't react-block a 4-frame jab, they hold down-back because they're being
  -- pressed. Walking and waiting give way to guarding at once; after a few blocks, sometimes take a turn.
  if pressured and (cur == nil or cur == R.walk_in or cur == R.wait or cur == R.dash_in) and not me.airborne then
    cur = nil
  end
  if busy() then return advance() end
  if pressured and not me.airborne and not me.down then
    guarded = guarded + 1
    if guarded > 20 and chance(0.04 + 0.06 * L) then
      guarded = 0
      start(pick({ { "shoryu", 1 + L }, { "throw", 2 }, { "chain_low", 1.5 }, { "walk_out", 1 } }))
      return advance()
    end
    return { back = true, down = true }
  end
  guarded = 0
  if me.airborne then return {} end

  -- waking up: mostly block, sometimes the reversal
  if me.down then was_down = true; return {} end
  if was_down then
    was_down = false
    start(chance(0.25 * L + 0.05) and "shoryu" or "block_low")
    return advance()
  end

  -- whiff punish: they're mid-attack and out of reach of their own button, I'm in sweep range
  if them.attacking and d > 110 and d < 175 and chance(0.15 + 0.35 * L) then
    start(chance(0.5) and "crmk" or "sweep")
    return advance()
  end

  if d > 230 then
    start(pick({ { "walk_in", 6 }, { "dash_in", 2 }, { "hadoken", 3 } }))
  elseif d > 165 then
    start(pick({ { "walk_in", 6 }, { "dash_in", 1 }, { "hadoken", 2 }, { "guard", 3 }, { "jump_in", 0.5 + 0.5 * L } }))
  elseif d > 105 then                                  -- footsie range: cr.MK / st.MK distance
    start(pick({ { "crmk", 1.5 + 1.5 * L }, { "crmk_fb", 1.5 * L }, { "stmk", 1 }, { "crmp", 1 },
                 { "walk_in", 2.5 }, { "walk_out", 2 }, { "guard", 5 }, { "jump_in", 0.4 + 0.6 * L },
                 { "neutral_jmk", 0.4 } }))
  else                                                  -- close: throws, chains, frame traps, or get out
    start(pick({ { "throw", 1 + L }, { "chain_low", 1.5 }, { "clmp", 1 }, { "crmp", 0.8 },
                 { "guard", 4 - L }, { "walk_out", 2 }, { "shoryu", 0.3 * L } }))
  end
  return advance()
end

return H
