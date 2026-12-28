-- Ken sparring partner (loaded by perception.load_hands: no memory, no controller, only `seen`).
--
-- It sees the screen through a reaction delay and returns intents (relative: fwd/back/up/down, button names).
-- Its choices lean on Ken's measured frame data (knowledge/sfiii3/ken-normals.json, lab run 5):
--   cr.LP 4f startup, +3 on block   cr.MP 5f, +3/+4   cr.MK 6f, cancels into specials, -4 on block (wiki)
--   cl.MP 4f, frame-trap tool        cr.HP 7f, anti-air  cr.HK 6f sweep, -14 on block: only as a whiff punish
-- Habits are deliberate and readable, like a human's: the point is to give Kohl something to learn against.
-- H.level (0..1, set by the runner) scales how often it reacts and how hard it presses.

local H = { level = 0.6, current = nil, adaptive = false, last_choice = nil,
            read_jumps = true, read_situations = true }   -- which parts of the read are used (for ablations)

local rng = 2463534242
-- LCG, no os/math.random needed. The HIGH bits: an LCG's low bits are correlated from one roll to the next
-- (`rng % n` made a pick right after a chance() check come out 0.3% where 37.5% was meant: bet 257, Mona).
local function rand(n)
  rng = (rng * 1103515245 + 12345) % 2147483648
  local x = rng / 2147483648 * n
  return (n == math.floor(n)) and math.floor(x) or x
end
local function chance(p) return rand(1000) < p * 1000 end
function H.seed(n) rng = n % 2147483648 end   -- each regular rolls its own dice

-- a style (regulars): multipliers per option name, applied to every weighted pick, plus two scalars:
-- _reversal (how often it gambles a DP getting up) and _antiair (how eagerly it answers jumps). nil = the bot.
H.style = nil
local function sty(name) return H.style and H.style[name] or 1 end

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
  bait_dp     = seq({ 10, { back = true, down = true } }, { 1, { fwd = true } }, { 1, { down = true } },
                    { 1, { down = true, fwd = true, lp = true } }, { 45, {} }),
  jump_in     = seq({ 5, { up = true, fwd = true } }, { 12, {} }, { 1, { hk = true } }, { 30, {} }),  -- direction held through the prejump
  neutral_jmk = seq({ 1, { up = true } }, { 8, {} }, { 1, { mk = true } }, { 34, {} }),
}

-- ---- character profile (optional): built from the lab's knowledge for whoever this brain plays ---------
-- { poke = {btn=, down=, total=}, sweep = {...}, aa = {...}, fireball = "qcf+LP"|"charge b,f+LP"|nil,
--   dp = "dp+LP"|nil, scale = poke reach / Ken's cr.MK reach }. Without one, it plays Ken as before.
local function normal_routine(m)
  local hold = m.down and { down = true } or {}
  local press = { down = m.down, [string.lower(m.btn)] = true }
  return seq({ 1, press }, { math.max(8, (m.total or 20) - 1), hold })
end
local function motion_routine(input, btn)
  local b = string.lower(btn)
  if input:find("^charge b,f") then
    return seq({ 50, { back = true } }, { 1, { fwd = true, [b] = true } }, { 40, {} })
  elseif input:find("^qcf") then
    return seq({ 1, { down = true } }, { 1, { down = true, fwd = true } }, { 1, { fwd = true, [b] = true } }, { 40, {} })
  elseif input:find("^dp") then
    return seq({ 1, { fwd = true } }, { 1, { down = true } }, { 1, { down = true, fwd = true, [b] = true } }, { 45, {} })
  elseif input:find("^hcb") then
    return seq({ 1, { fwd = true } }, { 1, { down = true, fwd = true } }, { 1, { down = true } },
               { 1, { down = true, back = true } }, { 1, { back = true, [b] = true } }, { 45, {} })
  elseif input:find("^360") then        -- ends on up + button: the grab comes out in the prejump frames
    return seq({ 1, { fwd = true } }, { 1, { down = true, fwd = true } }, { 1, { down = true } },
               { 1, { down = true, back = true } }, { 1, { back = true } }, { 1, { up = true, back = true } },
               { 1, { up = true, [b] = true } }, { 50, {} })
  end
  return nil
end
local COUNTERS, DEFAULTS            -- defined with the read below; a profile can add a grab to them
function H.set_profile(p)
  H.profile = p
  if not p then return end
  if p.poke then R.crmk = normal_routine(p.poke) end
  if p.sweep then R.sweep = normal_routine(p.sweep) end
  if p.aa then R.crhp = normal_routine(p.aa) end
  local fb = p.fireball and motion_routine(p.fireball, p.fireball:match("%+(%u%u)$") or "LP")
  R.hadoken = fb                                   -- nil when the lab found no ranged tool: the option drops out
  R.crmk_fb = fb and R.crmk_fb or R.crmk          -- the cancel stays qcf-shaped; no fireball, no cancel
  if p.fireball and not p.fireball:find("^qcf") then R.crmk_fb = R.crmk end
  local dpr = p.dp and motion_routine(p.dp, p.dp:match("%+(%u%u)$") or "LP")
  R.shoryu = dpr or R.crhp
  local unpack_ = table.unpack or unpack   -- not inside and/or: that truncates to one value
  R.bait_dp = seq({ 10, { back = true, down = true } }, unpack_(R.shoryu))
  -- a command grab (the lab's grab: 360 or half-circle): beats blocking, the way a throw does, from a little
  -- farther and for more. It joins the options where the read says they hold still.
  R.grab = p.grab and motion_routine(p.grab, p.grab:match("%+(%u%u)$") or "LP") or nil
  if R.grab then
    DEFAULTS.after_block.grab = 2
    DEFAULTS.wakeup.grab = 2
    COUNTERS.after_block.nothing = { grab = 0.6, throw = 0.2, chain_low = 0.2 }
    COUNTERS.wakeup.nothing = { grab = 0.7, throw = 0.3 }
  end
end

local cur, step, left = nil, 0, 0
local pending_opts = nil   -- the weighted list behind the next start(), for the overlay
local pending_tilts = nil  -- the plan's factor on each option of that pick, for the plan audit (declared before
                           -- start(), which reads it: declared later, start() would see a global nil)
-- ---- combos (lab-verified: knowledge/<game>/combos.lua via tools/combos.py) ------------------------------
-- A combo extends a single move. Which ones it may use is principle, not a list: in neutral only those ending in
-- a normal (blocked, about as safe as the poke alone); when the opponent is visibly stuck (a whiff punish) the ones
-- ending in a special too. No hit-confirm: 15 frames late, it can't see a hit in time to cancel on it.
H.combos_on = false
local COMBO = {}          -- routine name -> { neutral = routine, punish = routine, desc = ... }
local BRAIN_NAME = { ["cr.MK"] = "crmk", ["cr.MP"] = "crmp", ["st.MK"] = "stmk", ["cr.HK"] = "sweep",
                     ["cr.LK"] = "chain_low", ["cr.HP"] = "crhp" }
local function move_inputs(name)          -- name -> pre (list), press, hold
  local st, b = name:match("^(%a%a)%.(%u%u)$")
  if st then
    local d = st == "cr"
    return d and { { down = true } } or {}, { down = d, [string.lower(b)] = true }, d and { down = true } or {}
  end
  local nm, btn = name:match("^(.-)[%.%+](%u%u)$")
  local motion = ({ hadoken = "qcf", shoryu = "dp", tatsu = "qcb" })[nm] or nm
  local bb = btn and string.lower(btn)
  if motion == "qcf" then return { { down = true }, { down = true, fwd = true } }, { fwd = true, [bb] = true }, {} end
  if motion == "qcb" then return { { down = true }, { down = true, back = true } }, { back = true, [bb] = true }, {} end
  if motion == "dp" then return { { fwd = true }, { down = true } }, { down = true, fwd = true, [bb] = true }, {} end
  return nil
end
local function combo_routine(c)
  local apre, apress, ahold = move_inputs(c.a)
  local bpre, bpress = move_inputs(c.b)
  if not (apress and bpress) then return nil end
  local frames = {}
  for i = 1, c.k + 40 do frames[i] = ahold end
  frames[1] = apress
  for i, x in ipairs(bpre) do frames[c.k - #bpre + i - 1] = x end
  frames[c.k] = bpress
  for i = c.k + 1, c.k + 40 do frames[i] = {} end
  local out = {}
  for i, x in ipairs(apre) do out[#out + 1] = { 1, x } end
  for i = 1, #frames do out[#out + 1] = { 1, frames[i] } end
  return out
end
function H.set_combos(list)   -- list: { {a=, b=, k=, window=}, ... } verified for this character
  COMBO = {}
  for _, c in ipairs(list or {}) do
    local name = BRAIN_NAME[c.a]
    local r = name and combo_routine(c)
    if r then
      local e = COMBO[name] or {}
      local ends_normal = c.b:match("^%a%a%.%u%u$") ~= nil
      local slot = ends_normal and "neutral" or "punish"
      if not e[slot] or c.window > e[slot .. "_w"] then e[slot], e[slot .. "_w"], e[slot .. "_d"] = r, c.window, c.a .. " > " .. c.b end
      COMBO[name] = e
    end
  end
end

-- ---- the punish table (lab punish search, tools/punish.py): what lands after I block their unsafe move ----------
-- [their chara][their move] = { y = my move, k = the frame to press it, counted from their move's first frame, dmg }.
-- I see them REACTION frames late but know my own body now, so the press is scheduled, like a player who knows the
-- matchup: see the move start, hold the guard, press on the measured frame.
H.punish_on = true
H.REACTION = 15
local PUNISH = {}
function H.set_punish(t) PUNISH = t or {} end
local function routine_for(name)
  if name == "throw" then return R.throw end
  local st, b = name:match("^(%a%a)%.(%u%u)$")
  if st then return normal_routine({ btn = b, down = st == "cr", total = 24 }) end
  local nm, btn = name:match("^(.-)[%.%+](%u%u)$")
  if not nm then return nil end
  local input = ({ shoryu = "dp", tatsu = "qcb", hadoken = "qcf" })[nm] or nm
  if input:find("^qcb") then
    local bb = string.lower(btn)
    return seq({ 1, { down = true } }, { 1, { down = true, back = true } }, { 1, { back = true, [bb] = true } }, { 40, {} })
  end
  return motion_routine(input, btn)
end
local BTN_KEYS = { lp = true, mp = true, hp = true, lk = true, mk = true, hk = true }
local function lead_of(r)                 -- frames of lead-in before the routine's first button press
  local n = 0
  for _, e in ipairs(r) do
    for k, v in pairs(e[2]) do if v and BTN_KEYS[k] then return n end end
    n = n + e[1]
  end
  return 0
end
local pending_punish = nil

-- ---- wakeup timing: learn how long they stay down, act on their real wake frame, strikes timed as meaties ------
-- I see them REACTION frames late, so reacting to "they got up" hands them the first move. A player who knows the
-- knockdown presses before the wake so the attack is already out when they become hittable.
H.meaty_on = true
local down_durs, kd_at, meaty, kd_key = { all = {} }, nil, nil, nil   -- durations per knockdown cause (my move)
local STRIKE_S = { chain_low = 4, clmp = 4, crmp = 5 }  -- startup of the routine's first hit (Ken; crmk from the profile)
local function median_down(key)
  local l = down_durs[key or "all"]
  if not l or #l == 0 then l = down_durs.all end
  if #l == 0 then return nil end
  local t = {}
  for i, v in ipairs(l) do t[i] = v end
  table.sort(t)
  return t[math.floor((#t + 1) / 2)]
end

-- ---- spacing (lab reach and duration for every move): where their poke ends, and whether a whiff leaves time ----
H.spacing_on = true
local BODY = 25                           -- reach is measured from the attacker's x; the target's front is ~this further
-- measured reach (knowledge/<game>/reach.lua, tools/fastlab/reach.py): the farthest gap each move touches from,
-- per character, and how wide each character is as a target. Box reach + BODY is the fallback without it.
local REACH = {}
local their_reach_c = {}
local bands_c = {}
function H.set_reach(t) REACH = t or {}; their_reach_c = {}; bands_c = {} end
local function hit_gap(chara, move, target)    -- farthest |x1 - x2| this move touches a standing target from
  local r = chara and REACH[chara] and REACH[chara].moves[move]
  if not (r and r[1]) then return nil end
  return r[1] + ((target and REACH[target] and REACH[target].width) or 0)
end
H.hit_gap = hit_gap
local function eff_reach(chara, m, target)     -- in box-reach units, so every "reach + BODY" test below stays as it was
  local g = m and m.move and hit_gap(chara, m.move, target)
  return g and (g - BODY) or (m and m.reach)
end
local function their_reach(chara, target)      -- their longest fast ground poke (startup <= 9)
  local key = tostring(chara) .. ":" .. tostring(target)
  if their_reach_c[key] == nil then
    local r = 0
    for _, m in pairs((H.move_names or {})[chara] or {}) do
      local e = eff_reach(chara, m, target)
      if (m.kind == "normal" or m.kind == "command") and m.startup and m.startup <= 9 and e and e > r then r = e end
    end
    their_reach_c[key] = r > 0 and r or false
  end
  return their_reach_c[key] or nil
end
local function mine(which, me_c, them_c)  -- my poke/sweep: { startup, reach } from the profile (Ken: his own lab numbers)
  local p = H.profile and H.profile[which]
  local name = (p and p.name) or (which == "sweep" and "cr.HK" or "cr.MK")
  local g = hit_gap(me_c, name, them_c)
  if p and p.reach then
    return g and setmetatable({ reach = g - BODY }, { __index = p }) or p
  end
  local d = which == "sweep" and { startup = 6, reach = 115 } or { startup = 7, reach = 110 }
  if g then d.reach = g - BODY end
  return d
end

-- range bands from both kits (Kohl: "knowing ranges for their kit"), not hand-tuned numbers. Per matchup:
--   close    = inside my light buttons (LP/LK): throws, chains, frame traps
--   footsies = inside the longest fast poke (startup <= 9) of either kit, plus a step: the poke war
--   mid      = inside the longest ground normal of either kit, plus a walk (~30): one step from a threat
--   far      = past every ground normal either of us has
-- Without measured reach it falls back to the old Ken bands scaled by the profile (105/165/230 * S).
H.kit_bands = true
local function kit_max(chara, target, max_startup, lights)
  local r
  for _, m in pairs((H.move_names or {})[chara] or {}) do
    if (m.kind == "normal" or m.kind == "command") and m.move and (not max_startup or (m.startup and m.startup <= max_startup))
       and (not lights or m.move:match("^%a+%.L[PK]$")) then
      local g = hit_gap(chara, m.move, target)
      if g and (not r or g > r) then r = g end
    end
  end
  return r
end
local function bands(me_c, them_c, S)
  local fixed = { close = 105 * S, foot = 165 * S, mid = 230 * S }
  if not H.kit_bands then return fixed end
  local key = tostring(me_c) .. ":" .. tostring(them_c)
  if bands_c[key] == nil then
    local close = kit_max(me_c, them_c, nil, true)
    local mf, tf = kit_max(me_c, them_c, 9), kit_max(them_c, me_c, 9)
    local ml, tl = kit_max(me_c, them_c), kit_max(them_c, me_c)
    if close and mf and ml then
      local foot = math.max(mf, tf or 0) + 5
      local mid = math.max(ml, tl or 0) + 30
      foot = math.max(foot, close + 30)
      mid = math.min(math.max(mid, foot + 40), 280)   -- the stage only gets so wide
      bands_c[key] = { close = close, foot = foot, mid = mid }
    else
      bands_c[key] = false
    end
  end
  return bands_c[key] or fixed
end
H.bands = bands

local threw_at = -999      -- seen frame when I last started a throw (my own body: I know I threw)
local function start(name, why, punish)
  if name == "throw" then threw_at = H.seen_frame or -999 end
  local routine = R[name]
  H.current = name
  local e = H.combos_on and COMBO[name]
  if e then
    local r = (punish and e.punish) or e.neutral or (punish and nil)
    local d = (punish and e.punish and e.punish_d) or (e.neutral and e.neutral_d)
    if r then routine = r; H.current = name .. "+combo"; why = (why or "") .. " (combo: " .. d .. ")" end
  end
  cur, step, left = routine, 1, routine[1][1]
  local sn = H.seen_now
  if H.neutral_learn and NL_SITS[H.situation] and not NL_NOT[name] and sn and sn.me and sn.them then
    if ntrial then nl_settle(0) end
    ntrial = { sit = H.situation, key = nkey(name, sn.distance), ml = sn.me.life, tl = sn.them.life, t0 = sn.frame }
  end
  H.why = why or ""          -- in the bot's own words, for the overlay and the log
  H.options = pending_opts   -- nil when the choice wasn't a weighted pick (a reaction, a coin flip)
  H.tilts = pending_opts and pending_tilts or nil
  pending_opts, pending_tilts = nil, nil
  H.decisions = (H.decisions or 0) + 1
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
-- Options this character doesn't have (no routine: e.g. no ranged special) are dropped, never swapped for
-- another. A style multiplier above 1 lifts the option to at least STYLE_FLOOR first: the read bends a
-- regular's habits (fewer jumps against an anti-air) but doesn't erase them (Pip still jumps).
local STYLE_FLOOR = 0.3   -- base-0 options (in every situation) exist only for styles: the bot never picks them
-- the situation the next pick is for, so a plan can tilt per situation (after_block, wakeup, far, mid, footsies, close)
H.situation = "neutral"
H.PLAN_MIN, H.PLAN_MAX = 0.67, 1.5          -- v1 plans nudge the read; they can't overrule it

-- pokes only from where they land (measured reach): a poke whose hit gap is short of the distance I see is dropped.
-- Without the reach table (or for a move it lacks) nothing is dropped. Bet #287: cr.MK thrown from 140-160 whiffed
-- 84% (it reaches 141); cr.MP from 120+ over 90% (it reaches 102).
local POKE_MOVE = { crmk = "cr.MK", crmk_fb = "cr.MK", stmk = "st.MK", crmp = "cr.MP", sweep = "cr.HK" }
-- the close game too (the hits-taken audit, bet #291): throws went out from 60-160 and grabbed 1 time in ~1,900;
-- cr.LK chains from 120+ landed 78 of 1,654, mostly picked by the after-block read once pushback opened the gap.
-- Throw range is measured like the rest (tools/fastlab/reach.py, f + LP+LK on a standing target).
local CLOSE_MOVE = { chain_low = "cr.LK", clmp = "st.MP", crhp = "cr.HP", throw = "throw", shoryu = "dp+LP" }
local OPT_STARTUP = { throw = 2, chain_low = 4, clmp = 4, crmp = 5 }   -- else 7 (the pokes)
H.gate_close = true
H.REACH_SLACK = 4                          -- units past the hit gap still worth a press (they may step in)
-- jump-ins from where they land (knowledge/<game>/jumps.lua, tools/fastlab/jumps.py): the press frame that lands on
-- standing and crouching alike, and the gaps it lands from. The old jump_in pressed HK on frame 18, near the top of
-- the arc: in the fast lab it touched from no gap at all, and in sets it landed ~5% (bet #292).
local JUMPS, JUMP_OLD = {}, R.jump_in
local jump_r = {}
H.jump_fix = true
function H.set_jumps(t) JUMPS = t or {}; jump_r = {} end
local function jump_routine(chara)
  local J = H.jump_fix and JUMPS[chara]
  if not J then return JUMP_OLD, nil end
  if not jump_r[chara] then
    jump_r[chara] = seq({ 5, { up = true, fwd = true } }, { J.press - 6, {} }, { 1, { [J.btn:lower()] = true } }, { 30, {} })
  end
  return jump_r[chara], J
end
H.jump_routine = jump_routine
-- anti-airs from the fast lab (knowledge/<game>/antiair.lua, tools/fastlab/antiair.py): for a forward jump from
-- this gap, the frames (after their jump input) my anti-air can start on and still catch it. A jump I see has been
-- in the air REACTION frames already, plus its prejump: AA_K. Inside the window, now; before it, wait for it; past
-- it, block. Without the table: the old rule (anything inside 170, now). Bet #294.
local AA = {}
H.aa_measured = true
H.stand_vs_air = false                     -- spar.lua turns it on for the bot (the regulars keep crouching)
H.AA_PREJUMP = 4                           -- frames from a jump input to leaving the ground (the eyes see airborne)
function H.set_antiair(t) AA = t or {} end
H.aa_vs = true                             -- their own jump's arc when measured (AA.vs[me][them]), else Ken's
-- throw tech by anticipation: a throw can be broken by LP+LK on frames TECH[1]..TECH[2] after its input (fast lab:
-- Ken vs Ken, 4..8 from down-back). No reaction makes that, so it's what people do: expect it, and crouch-tech
-- while guarding. Two presses 5 frames apart cover a throw that starts on 10 of the routine's 17 frames. A press
-- with no throw coming is a crouching normal: the price. Only with a measured window (spar.lua sets it for the bot).
local TECH = nil
H.tech = true
function H.set_tech(t)
  TECH = t
  if not t then R.tech_guard = nil; return end
  local db, dbt = { back = true, down = true }, { back = true, down = true, lp = true, lk = true }
  R.tech_guard = seq({ 3, db }, { 1, dbt }, { 4, db }, { 1, dbt }, { 8, db })
end
local function tech_on() return H.tech and TECH ~= nil and R.tech_guard ~= nil end
local function aa_window(chara, move, gap, them)
  local v = H.aa_vs and AA.vs and AA.vs[chara] and AA.vs[chara][them]
  local t = (v and v[move]) or (AA[chara] and AA[chara][move])
  if not t then return nil end
  local best_g, w = -1, nil
  for g, kw in pairs(t) do if g <= gap and g > best_g then best_g, w = g, kw end end
  return w, best_g
end
H.aa_window = aa_window
-- ---- attacks from the kit map (knowledge/<game>/kit.lua, tools/fastlab/kit.py) --------------------------------
-- Every move this character has, measured: start, total, advantage, guard level, reach vs standing and crouching,
-- damage. Each becomes a routine ("k:<name>"), and an attack is picked by what it's for, not from a fixed list:
-- a poke reaches them where they stand and is safe enough, a close attack is fast. Without a kit: the old list.
local KIT, KIT_BY = nil, {}
H.kit_attacks = false                     -- bet #302: static weights over the whole kit lost 4 points to the fixed list; on again once picks learn
function H.set_kit(moves)
  KIT, KIT_BY = moves, {}
  for _, m in ipairs(moves or {}) do
    local r = {}
    for _, c in ipairs(m.pre or {}) do r[#r + 1] = { 1, c } end
    r[#r + 1] = { 1, m.press }
    r[#r + 1] = { math.max(8, (m.total or 30) - 1), m.hold or {} }
    R["k:" .. m.name] = r
    KIT_BY["k:" .. m.name] = m
  end
end
H.kit_roles = {}                          -- one role at a time (e.g. { overhead = true }): only that role draws from the kit
local function kit_on(role)
  if KIT == nil then return false end
  if role and H.kit_roles[role] then return true end
  return H.kit_attacks
end
H.kit_on = kit_on
local KIT_ROLE = {
  -- a poke: reaches from footsie range, comes out in time, and blocked it isn't a free punish at that range
  poke = function(m) return (m.kind == "normal" or m.kind == "command") and m.meter == 0 and m.start and m.start <= 12
           and (m.block or -99) >= -8 and m.rs and m.rs >= 100, 1 + (m.dmg or 0) / 15 + (m.guard == "low" and 0.3 or 0) end,
  -- close: fast, and not minus enough to lose the next exchange
  close = function(m) return (m.kind == "normal" or m.kind == "command") and m.meter == 0 and m.start and m.start <= 7
            and (m.block or -99) >= -3, 1 + 0.15 * math.max(0, m.block or 0) + (m.dmg or 0) / 20 end,
  -- an overhead, for someone crouching to block
  overhead = function(m) return m.guard == "overhead" and m.meter == 0 and (m.block or -99) >= -6, 1 end,
  -- a low, for someone standing to block (the overhead's partner: the high/low guess)
  low = function(m) return m.guard == "low" and m.meter == 0 and m.start and m.start <= 12 and (m.block or -99) >= -8,
          1 + (m.dmg or 0) / 15 end,
}
local function kit_options(role, total)            -- { {"k:name", w}, ... } summing to total (before the reach gate)
  local out, sum = {}, 0
  for _, m in ipairs(KIT or {}) do
    local ok, w = KIT_ROLE[role](m)
    if ok then out[#out + 1] = { "k:" .. m.name, w }; sum = sum + w end
  end
  if sum <= 0 then return out end
  for _, e in ipairs(out) do e[2] = e[2] * total / sum end
  return out
end
H.kit_options = kit_options
local function append(list, more) for _, e in ipairs(more) do list[#list + 1] = e end; return list end

local function out_of_reach(opt)
  local mv, s = POKE_MOVE[opt], H.seen_now   -- (now_seen is declared further down)
  local km = KIT_BY[opt]
  if km then                                  -- a kit move: its measured reach vs their stance and width
    if not (s and s.me and s.them and s.distance) then return false end
    local r = s.them.crouching and km.rc or km.rs
    if not r then return true end             -- misses this stance even up close
    local g = r + ((REACH[s.them.chara] and REACH[s.them.chara].width) or 0)
    local v = H.gap_speed or 0
    return s.distance + math.max(0, v) * ((H.REACTION or 15) + (km.start or 7)) > g + H.REACH_SLACK
  end
  if opt == "jump_in" then
    local _, J = jump_routine(s and s.me and s.me.chara)
    if not (J and s.distance) then return false end
    return s.distance < J.lo or s.distance > J.hi
  end
  if not mv and H.gate_close then mv = CLOSE_MOVE[opt] end
  if opt == "shoryu" and not H.aa_measured then return false end   -- ground shoryu's gate goes with the anti-air arm (bet #294)
  if not (mv and s and s.me and s.them and s.distance) then return false end
  local mv_p = H.profile and H.profile[opt == "sweep" and "sweep" or opt == "crhp" and "aa" or "poke"]
  if mv_p and mv_p.name and (opt == "crmk" or opt == "crmk_fb" or opt == "crhp") then mv = mv_p.name end
  if opt == "shoryu" and H.profile then                 -- their dp, or the anti-air normal standing in for one
    mv = H.profile.dp or (H.profile.aa and H.profile.aa.name) or mv
  end
  local g = hit_gap(s.me.chara, mv, s.them.chara)
  if g == nil then return false end
  -- where they'll be when it lands: the view is REACTION frames old and the poke takes its startup, so a
  -- player backing off is further away by then (bet #288: cr.MK from 140-180 still whiffed 85%). Anticipating a
  -- walk is what a person does too; only backing off counts (walking in only brings them into range).
  local v = H.gap_speed or 0
  local lead = (H.REACTION or 15) + (OPT_STARTUP[opt] or 7)
  return s.distance + math.max(0, v) * lead > g + (opt == "throw" and 0 or H.REACH_SLACK)
end
H.out_of_reach = out_of_reach

-- ---- neutral learning: what each attack did here, against this person ---------------------------------------
-- An attack picked in neutral (far/mid/footsies/close) is scored by what the life bars show within 60 frames:
-- +1 they lost life, -1 I did, 0 nothing. Kept per situation, move and 30-unit distance bucket, decaying, and
-- shrunk toward 0 (worth NL_PRIOR_N trials); the pick's weight x e^(NL_GAIN x mean). The read and the learner
-- already do this after a block and on wakeup; neutral had nothing. Bet #305.
H.neutral_learn = false                    -- spar.lua turns it on for the bot
local NL_SITS = { far = true, mid = true, footsies = true, close = true }
local NL_NOT = { guard = true, walk_in = true, walk_out = true, wait = true, block_low = true, block_high = true,
                 tech_guard = true }
local NL_GAIN, NL_PRIOR_N, NL_DECAY, NL_WINDOW = 2.0, 3, 0.995, 60
local nres, ntrial = {}, nil
local function nkey(opt, d) return opt .. ":" .. math.floor((d or 0) / 30) end
local function nl_mult(sit, opt, d)
  local r = nres[sit] and nres[sit][nkey(opt, d)]
  if not r then return 1 end
  return math.exp(NL_GAIN * r.s / (r.n + NL_PRIOR_N))
end
local function nl_settle(score)
  local t = nres[ntrial.sit] or {}
  nres[ntrial.sit] = t
  for _, r in pairs(t) do r.s, r.n = r.s * NL_DECAY, r.n * NL_DECAY end
  local r = t[ntrial.key] or { s = 0, n = 0 }
  r.s, r.n = r.s + score, r.n + 1
  t[ntrial.key] = r
  H.nl_settled = (H.nl_settled or 0) + 1
  ntrial = nil
end
H.nres = nres

local function pick(list)
  local kept, tilts = {}, {}
  for _, e in ipairs(list) do
    if R[e[1]] and not out_of_reach(e[1]) then
      local w = e[2]
      if H.style then
        local m = sty(e[1])
        if m > 1 then w = math.max(w, STYLE_FLOOR) end
        w = w * m
      end
      -- the reasoner's plan (between exchanges, never in the hot loop): a multiplier per option, clamped
      if H.plan_on and H.plan then
        local t = H.plan.sit and H.plan.sit[H.situation]
        if t and t[e[1]] then                   -- v1: per situation, bounded
          local f = math.max(H.PLAN_MIN, math.min(H.PLAN_MAX, t[e[1]]))
          w = w * f
          tilts[#tilts + 1] = { e[1], f }
        elseif H.plan.w and H.plan.w[e[1]] then -- v0: global (bet #262 showed it fights the read)
          w = w * math.max(0.25, math.min(3, H.plan.w[e[1]]))
        end
      end
      kept[#kept + 1] = { e[1], w }
    end
  end
  -- the neutral learner picks WHICH attack, not whether: the attacks' share of the weight stays as it was, and is
  -- redistributed by what's worked here (v1 scaled them all down against the CPU and the bot went passive, bet #305)
  if H.neutral_learn and NL_SITS[H.situation] and H.seen_now then
    local before, after = 0, 0
    for _, e in ipairs(kept) do
      if not NL_NOT[e[1]] then
        before = before + e[2]
        e[2] = e[2] * nl_mult(H.situation, e[1], H.seen_now.distance)
        after = after + e[2]
      end
    end
    if after > 0 then
      for _, e in ipairs(kept) do if not NL_NOT[e[1]] then e[2] = e[2] * before / after end end
    end
  end
  if #kept == 0 then kept = { { "guard", 1 } } end
  list = kept
  pending_opts = list
  pending_tilts = { sit = H.situation, list = tilts }
  local total = 0
  for _, e in ipairs(list) do total = total + e[2] end
  local r = rand(total)
  for _, e in ipairs(list) do
    if r < e[2] then return e[1] end
    r = r - e[2]
  end
  return list[#list][1]
end

-- ---- the read: what they do in situations I can see, tallied as the match goes ------------------------
-- after_block: their string ends while I'm guarding; what's their next move?
-- wakeup:      they get up; what's their first move?
-- jumps:       how often they jump at me from mid range.
-- The tally always runs; H.adaptive decides whether choices use it (the read-off arm uses the defaults only).
local reads = { after_block = { attack = 0, throw = 0, jump = 0, nothing = 0, back = 0 },
                wakeup = { attack = 0, throw = 0, jump = 0, nothing = 0 }, jumps = 0, neutral = 0 }
H.reads = reads
-- which moves they use, per situation: the eyes name a move from its animation id (what a person sees: which
-- move it is), using the lab's table (knowledge/<game>/moves-anim.lua). Unknown ids count as "?".
reads.moves = { after_block = {}, wakeup = {}, neutral = {}, air = {} }
local function their_throw_share()                     -- of the moves I've named them starting near me
  local th, tot = 0, 0
  for _, sit in ipairs({ "after_block", "neutral" }) do
    for name, c in pairs(reads.moves[sit] or {}) do
      if name ~= "?" then tot = tot + c; if name == "throw" then th = th + c end end
    end
  end
  return tot >= 3 and th / tot or 0
end
local MOVE_DECAY = 0.9
local move_names = {}                    -- [chara][anim] = { move, kind, startup, adv_block, reach }
function H.set_move_names(t) move_names = t or {}; H.move_names = move_names end
function H.name_move(chara, anim)
  local m = move_names[chara] and move_names[chara][anim]
  return m and m.move or "?", m
end
local function observe_move(sit, name)
  local t = reads.moves[sit]
  for k, v in pairs(t) do
    v = v * MOVE_DECAY
    t[k] = v >= 0.05 and v or nil
  end
  t[name] = (t[name] or 0) + 1
end
local DECAY = 0.85                       -- recent habits count most: ~6-7 observations of memory
local sensei_observe = nil               -- set below, once the lesson state exists
-- corners: the same person often plays differently with their back to the wall. The read keeps one tally per corner
-- state as well as the overall one: "them" (they're cornered, I'm between them and the middle), "me", or "mid".
-- The walls are where grounded positions pile up (x ~107 and ~924 in 3S); they widen if anyone goes past them.
local WALL_L, WALL_R, NEAR_WALL = 107, 924, 90
H.corner = "mid"
H.corner_read = true                     -- use the corner's own tally once it has 2+ observations (experiments toggle it)
local function corner_state(seen)
  local m, t = seen.me.x, seen.them.x
  if seen.me.y == 0 then WALL_L, WALL_R = math.min(WALL_L, m), math.max(WALL_R, m) end
  if seen.them.y == 0 then WALL_L, WALL_R = math.min(WALL_L, t), math.max(WALL_R, t) end
  if (t - WALL_L < NEAR_WALL and m > t) or (WALL_R - t < NEAR_WALL and m < t) then return "them" end
  if (m - WALL_L < NEAR_WALL and t > m) or (WALL_R - m < NEAR_WALL and t < m) then return "me" end
  return "mid"
end
local function blank_read()
  return { after_block = { attack = 0, throw = 0, jump = 0, nothing = 0, back = 0 },
           wakeup = { attack = 0, throw = 0, jump = 0, nothing = 0 } }
end
reads.corner = { them = blank_read(), me = blank_read(), mid = blank_read() }
local function tally(t, resp)
  for k in pairs(t) do t[k] = t[k] * DECAY end
  t[resp] = (t[resp] or 0) + 1
end
local label_trial = nil                  -- set below: gives the open trial (or the one just settled) its label
local function observe(kind, resp, corner)
  if label_trial then label_trial(kind, resp) end
  tally(reads[kind], resp)
  if corner and reads.corner[corner] then tally(reads.corner[corner][kind], resp) end
  if sensei_observe then sensei_observe(kind, resp) end
end
local function jump_rate()               -- jumps per 10 s of mid-range time
  return reads.jumps / (reads.neutral / 600 + 1)
end
function H.jump_rate() return jump_rate() end   -- for the overlay
-- "a lot": the gap in every spar log on file (167 sets, 2026-12-26): people and regulars who rarely jump sit at
-- 0.7-1.35 (Kohl 1.08: background jumps plus hops), jumpers at 2.6+ (Pip 2.68, Vex 3.55, Gamble 4.18). 1.0 was below
-- everyone, so it called everyone jumpy. 2.0 sits in the gap.
H.JUMPY = 2.0
-- Choose from defaults, or (read on) defaults shifted toward the counter of what they tend to do.
COUNTERS = {
  -- a throw after my blocked string: shoryu's startup can't be thrown, or step out of range and let it whiff;
  -- a throw on their wakeup: don't stand next to them (step back, and the whiff is mine to punish)
  after_block = { attack = { shoryu = 1 }, throw = { shoryu = 0.5, walk_out = 0.3, tech_guard = 0.4 }, jump = { guard = 1 },
                  nothing = { throw = 0.6, chain_low = 0.4 }, back = { crmk = 1 } },
  wakeup = { attack = { bait_dp = 1 }, throw = { walk_out = 0.5, bait_dp = 0.5 }, jump = { guard = 1 },
             nothing = { throw = 1 } },
}
DEFAULTS = {
  after_block = { guard = 4, throw = 2, chain_low = 2, shoryu = 1, walk_out = 1 },
  wakeup = { chain_low = 3, throw = 3, guard = 2, walk_out = 1 },
}
-- ---- sensei v0: one habit at a time --------------------------------------------------------------------
-- Picks the habit you show most (that it has a clean answer for), answers it with that answer every time, plays plain
-- everywhere else, and grades you by whether your number moves. A lesson ends when the habit stays under 30% for two
-- rounds; then the next one. Light on purpose: the point is to put it in front of people and hear what they think.
H.sensei = false
local LESSONS = {
  { kind = "after_block", resp = "attack", counter = "shoryu", name = "pressing after your blocked string",
    did = "pressed after %d of %d blocked strings", fix = "When your string ends, block." },
  { kind = "wakeup", resp = "attack", counter = "bait_dp", name = "pressing buttons on wakeup",
    did = "pressed a button on %d of %d wakeups", fix = "Getting up, block first." },
  { kind = "jumps", resp = "jump", counter = "antiair", name = "jumping in",
    did = "jumped %d times in %d seconds of footsies", fix = "Jump less. Walk and poke instead." },
}
local lesson, lessons_done = nil, {}
local sround = { n = 0, habit = 0, punished = 0, neutral = 0 }
H.sensei_log = {}                         -- per round: { lesson, n, habit, punished }
local function lesson_share(L)
  if L.kind == "jumps" then
    local secs = reads.neutral / 60
    return secs >= 10 and math.min(1, (reads.jumps / secs * 10) / 3) or 0, secs >= 10
  end
  local t, total = reads[L.kind], 0
  for _, v in pairs(t) do total = total + v end
  if total < 2 then return 0, false end
  return t[L.resp] / total, true
end
local function pick_lesson()
  local best, bs = nil, 0.4               -- nothing under 40% is a habit worth a lesson
  for _, L in ipairs(LESSONS) do
    if not lessons_done[L.name] then
      local sh, enough = lesson_share(L)
      if enough and sh > bs then best, bs = L, sh end
    end
  end
  lesson = best
  return best
end
function H.sensei_begin() if H.sensei then pick_lesson() end end
function H.sensei_status()
  if not lesson then return "SENSEI  watching for a habit" end
  if lesson.kind == "jumps" then
    return string.format("SENSEI  lesson: %s   this round %d jumps", lesson.name, sround.habit)
  end
  return string.format("SENSEI  lesson: %s   this round %d of %d", lesson.name, sround.habit, sround.n)
end
-- call at each round's end; returns the line to show between rounds
function H.sensei_round_end()
  local line
  if not lesson then
    pick_lesson()
    line = lesson and ("SENSEI  found one: " .. lesson.name .. ". Next round, that's the lesson.")
               or "SENSEI  nothing stands out yet. Keep playing; I'm watching."
  else
    local n = lesson.kind == "jumps" and math.floor(sround.neutral / 60 + 0.5) or sround.n
    local rec = { lesson = lesson.name, n = n, habit = sround.habit, punished = sround.punished }
    table.insert(H.sensei_log, rec)
    local did = string.format(lesson.did, sround.habit, n)
    if lesson.kind ~= "jumps" and sround.punished > 0 then
      did = did .. string.format(". I punished it %d time%s", sround.punished, sround.punished == 1 and "" or "s")
    end
    -- graduated? the last two rounds of this lesson both under 30% (jumps: under 1 per 10 s), with enough chances
    local ok, k = 0, #H.sensei_log
    for i = k, math.max(1, k - 1), -1 do
      local r = H.sensei_log[i]
      if r.lesson == lesson.name then
        local fine
        if lesson.kind == "jumps" then fine = r.n >= 15 and r.habit / r.n * 10 <= 1
        else fine = r.n >= 3 and r.habit / r.n <= 0.3 end
        if fine then ok = ok + 1 end
      end
    end
    if ok >= 2 then
      lessons_done[lesson.name] = true
      local was = lesson.name
      pick_lesson()
      line = string.format("SENSEI  %s. That one stuck. %s", did,
        lesson and ("Next: " .. lesson.name .. ".") or ("Done with " .. was .. "; watching for the next habit."))
    else
      line = string.format("SENSEI  You %s. %s", did, lesson.fix)
    end
  end
  sround = { n = 0, habit = 0, punished = 0, neutral = 0 }
  return line
end
sensei_observe = function(kind, resp)
  if H.sensei and lesson and lesson.kind == kind then
    sround.n = sround.n + 1
    if resp == lesson.resp then sround.habit = sround.habit + 1 end
  end
end

-- ---- what works: each option's results per situation, scored from what I can see -------------------------
-- A trial opens when a situational choice starts: your life dropping first is a win, mine a loss, neither within
-- 90 seen frames (or before the next choice) is a wash. Scores decay like the read, so a counter that stops
-- paying fades. The tally always runs; H.learn decides whether choices use it (the learn-off arm ignores it).
local results = { after_block = {}, wakeup = {} }      -- results[kind][opt] = { s = decayed wins-losses, n = decayed count }
H.results = results
local RDECAY = 0.95                                  -- ~20 trials of memory: a counter needs a track record (0.85 was too forgetful, bet #252)
local LEARN_GAIN = 3.0                                 -- weight x e^(3 x mean score): ~0.3x for a steady loser (1.5 barely moved choices, bet #252)
local trial, now_seen = nil, nil
local results_c = { them = { after_block = {}, wakeup = {} }, me = { after_block = {}, wakeup = {} },
                    mid = { after_block = {}, wakeup = {} } }   -- the same tally per corner state
local function bump(t, opt, score)
  local r = t[opt] or { s = 0, n = 0 }
  r.s, r.n = r.s * RDECAY + score, r.n * RDECAY + 1
  t[opt] = r
end
-- the measured counter table: what each option scored, given what they actually did in that exchange. The typed
-- COUNTERS are only a prior (bets #262-#264: in these hands several typed counters lose). [corner or "all"][kind][resp][opt]
H.counters = "measured"                              -- the measured table (bet #266: +1.9 rounds, higher exchanges); "typed" = COUNTERS
local measured = {}
local MPRIOR, MPRIOR_N, MGAIN = 0.3, 3, 4.0          -- prior score for a typed counter, worth 3 trials; weight x e^(4 x E)
local function mt(corner, kind, resp)
  measured[corner] = measured[corner] or {}
  measured[corner][kind] = measured[corner][kind] or {}
  measured[corner][kind][resp] = measured[corner][kind][resp] or {}
  return measured[corner][kind][resp]
end
local function record_measured(kind, resp, opt, score, corner, move)
  bump(mt("all", kind, resp), opt, score)
  if corner then bump(mt(corner, kind, resp), opt, score) end
  -- and against the move itself (Kohl: it showed which move it expected but never used it): what beats your cr.MK
  if move and move ~= "?" then bump(mt("all", kind, "move:" .. move), opt, score) end
end
-- the move they answered with in this exchange, if their answer was an attack seen this window
local function answer_move(kind, resp)
  local lm = H.last_move
  if (resp == "attack" or resp == "throw") and lm and lm.sit == kind and (H.seen_frame or 0) - lm.frame < 3 then return lm.move end
end
H.measured = measured
local unlabeled = nil                                -- a trial settled before their answer was seen
local function settle(score)
  bump(results[trial.kind], trial.opt, score)
  if trial.resp then record_measured(trial.kind, trial.resp, trial.opt, score, trial.corner, trial.move)
  else unlabeled = { kind = trial.kind, opt = trial.opt, score = score, corner = trial.corner } end
  if trial.corner then bump(results_c[trial.corner][trial.kind], trial.opt, score) end
  H.last_result = { kind = trial.kind, opt = trial.opt, score = score, corner = trial.corner, resp = trial.resp }
  if H.sensei and lesson and trial.kind == lesson.kind and trial.opt == lesson.counter and score > 0 then
    sround.punished = sround.punished + 1
  end
  H.results_n = (H.results_n or 0) + 1
  trial = nil
end
label_trial = function(kind, resp)
  if trial and trial.kind == kind and not trial.resp then trial.resp = resp; trial.move = answer_move(kind, resp)
  elseif unlabeled and unlabeled.kind == kind then
    record_measured(kind, resp, unlabeled.opt, unlabeled.score, unlabeled.corner, answer_move(kind, resp))
    H.last_label = { kind = kind, resp = resp, opt = unlabeled.opt, score = unlabeled.score }
    unlabeled = nil
  end
end
-- expected score of an option given what they did: measured, shrunk toward the typed prior
local move_mhat
local function mhat(kind, resp, opt, corner)
  local prior = (COUNTERS[kind][resp] and COUNTERS[kind][resp][opt]) and MPRIOR or 0
  local r = nil
  if corner then
    local t = measured[corner] and measured[corner][kind] and measured[corner][kind][resp]
    r = t and t[opt]
    if r and r.n < 3 then r = nil end
  end
  if not r then
    local t = measured.all and measured.all[kind] and measured.all[kind][resp]
    r = t and t[opt]
  end
  if not r then return prior end
  return (r.s + prior * MPRIOR_N) / (r.n + MPRIOR_N)
end
H.mhat = mhat
-- the move read: within "they attack", which move? Each expected move's own measured score for this option, shrunk
-- toward the category's score (worth MPRIOR_N trials), weighted by how often they throw it here (decayed tally).
H.move_read = true
move_mhat = function(kind, resp, opt, cat)
  local tally, tot, sum = reads.moves[kind] or {}, 0, 0
  for name, c in pairs(tally) do
    if name ~= "?" then
      local r = measured.all and measured.all[kind] and measured.all[kind]["move:" .. name]
      r = r and r[opt]
      local v = r and (r.s + cat * MPRIOR_N) / (r.n + MPRIOR_N) or cat
      sum, tot = sum + c * v, tot + c
    end
  end
  if tot < 2 then return cat end                       -- no move read on less than two named moves
  H.move_read_used = (H.move_read_used or 0) + 1
  return sum / tot
end
function H.learned(kind, opt, corner)                  -- shrunk mean score in [-1, 1], or nil if never tried
  local rc = corner and results_c[corner] and results_c[corner][kind] and results_c[corner][kind][opt]
  if rc and rc.n >= 3 then return rc.s / (rc.n + 1) end   -- this corner's own record, once it has one
  local r = results[kind] and results[kind][opt]
  return r and r.s / (r.n + 1) or nil
end
local function choose(kind)
  local w = {}
  for k, v in pairs(DEFAULTS[kind]) do w[k] = v end
  if H.sensei then
    -- the lesson's situation: the clean answer to the habit, every time. Anywhere else: plain defaults, no read.
    if lesson and lesson.kind == kind then w = { [lesson.counter] = 1 } end
  elseif H.adaptive and H.read_situations and H.counters == "measured" then
    local t = reads[kind]
    local c = H.corner_read and reads.corner[H.corner] and reads.corner[H.corner][kind]
    if c then
      local ct = 0
      for _, v in pairs(c) do ct = ct + v end
      if ct >= 2 then t = c end
    end
    local total = 0
    for _, v in pairs(t) do total = total + v end
    local opts = {}
    for k in pairs(DEFAULTS[kind]) do opts[k] = true end
    for _, cs in pairs(COUNTERS[kind]) do for k in pairs(cs) do opts[k] = true end end
    w = {}
    for k in pairs(opts) do
      local e = 0
      if total > 0 then
        for resp, n in pairs(t) do
          local v = mhat(kind, resp, k, H.corner_read and H.corner or nil)
          if H.move_read and (resp == "attack" or resp == "throw") then v = move_mhat(kind, resp, k, v) end
          e = e + (n / total) * v
        end
      end
      w[k] = (DEFAULTS[kind][k] or 1) * math.exp(MGAIN * e)
    end
  elseif H.adaptive and H.read_situations then
    local t, total = reads[kind], 0
    local c = H.corner_read and reads.corner[H.corner] and reads.corner[H.corner][kind]
    if c then
      local ct = 0
      for _, v in pairs(c) do ct = ct + v end
      if ct >= 2 then t = c end            -- the corner's own habit, once it has one
    end
    for _, v in pairs(t) do total = total + v end
    if total >= 2 then                   -- no read on less than two observations
      for k in pairs(w) do w[k] = w[k] * 0.3 end
      for resp, n in pairs(t) do
        for k, v in pairs(COUNTERS[kind][resp]) do w[k] = (w[k] or 0) + 10 * (n / total) * v end
      end
    end
  end
  if H.learn and not H.sensei and H.counters ~= "measured" then   -- the measured table already is the learning
    for k in pairs(w) do
      local m = H.learned(kind, k, H.corner_read and H.corner or nil)
      if m then w[k] = w[k] * math.exp(LEARN_GAIN * m) end
    end
  end
  if not tech_on() then w.tech_guard = nil end
  local list = {}
  for k, v in pairs(w) do list[#list + 1] = { k, v } end
  table.sort(list, function(a, b) return a[1] < b[1] end)   -- pairs order isn't stable; picks must be
  H.situation = kind
  local c = pick(list)
  H.last_choice = kind .. ":" .. c
  if trial then settle(0) end
  if now_seen then
    trial = { kind = kind, opt = c, ml = now_seen.me.life, tl = now_seen.them.life, t0 = now_seen.frame, corner = H.corner }
  end
  return c
end
local watch = nil                         -- { kind, t0, d0 } while I wait to see their answer

-- ---- memory of the last few seen frames (what a human remembers from a moment ago) -------------------
local prev = nil          -- previous seen
local last_attack = -999  -- frame (as seen) when they last were visibly attacking
local guarded = 0         -- frames spent guarding under the current pressure
local was_down = false
local their_jump_seen = false
local their_hurt_at = -999 -- frame (as seen) when their life bar last dropped
local liftoff = nil       -- { clean, d, counted } while they're off the ground
-- A jump, as a person sees one: they leave the ground on their own (the life bar hasn't just dropped, they
-- aren't down, they aren't already mid-attack) and climb to jump height. Launches, juggles and moves that hop
-- (Ken's specials top out near 18) are not jumps, and neither is my throw lifting them (life drops on landing); real jumps peak near 80. Kohl, 2026-12-26: the rate read ~4
-- per 10 s when they had jumped 6 times in 8 minutes.
local JUMP_HEIGHT = 40
local JUMP_WINDOW = 3600                    -- frames of neutral the jump read remembers (about a minute)
local JUMP_FADE = 1 - 1 / JUMP_WINDOW
local backing_x = nil     -- where I was when I last backed off for range (corner check)

-- seen -> intent. Called once per frame.
function H.step(seen)
  local me, them, d = seen.me, seen.them, seen.distance
  local L = H.level
  now_seen = seen
  H.seen_now = seen
  R.jump_in = (jump_routine(me.chara))
  -- how fast the gap is changing (units per frame, + = apart), smoothed over the last frames I saw
  if seen.distance and H.last_gap then
    H.gap_speed = 0.8 * (H.gap_speed or 0) + 0.2 * (seen.distance - H.last_gap)
  end
  H.last_gap = seen.distance
  H.seen_frame = seen.frame
  H.corner = corner_state(seen)
  if trial then                                        -- score the open trial from the life bars I can see
    if them.life > trial.tl then trial.tl = them.life end   -- refills between exchanges aren't results
    if me.life > trial.ml then trial.ml = me.life end
    if them.life < trial.tl then settle(1)
    elseif me.life < trial.ml then settle(-1)
    elseif seen.frame - trial.t0 > 90 then settle(0) end
  end
  if ntrial then                                       -- the neutral learner's open attack
    if them.life > ntrial.tl then ntrial.tl = them.life end
    if me.life > ntrial.ml then ntrial.ml = me.life end
    if them.life < ntrial.tl then nl_settle(1)
    elseif me.life < ntrial.ml then nl_settle(-1)
    elseif seen.frame - ntrial.t0 > NL_WINDOW then nl_settle(0) end
  end
  local S = H.profile and H.profile.scale or 1     -- range bands scale with this character's poke reach
  local guarding = cur == R.guard or cur == R.block_low or cur == R.block_high or guarded > 0

  -- liftoffs first: the read below needs to know whether a liftoff was a jump
  if prev and them.life < prev.them.life then their_hurt_at = seen.frame end
  if them.airborne and not (prev and prev.them.airborne) then
    -- a hop out of a ground move (Ibuki's f.MK and f.HK, a hopping special) leaves the ground too: a jump starts
    -- from no named move, or from one of their own air moves, never from a command normal or special
    local _, m_now = H.name_move(them.chara, them.anim)
    local m_before = nil
    if prev then _, m_before = H.name_move(prev.them.chara, prev.them.anim) end
    local hop = (m_now and m_now.kind ~= "air") or (m_before and m_before.kind ~= "air")
    liftoff = { clean = seen.frame - their_hurt_at > 30 and seen.frame - threw_at > 90 and not them.attacking
                         and not (prev and prev.them.down) and not hop, d = d }
  end
  if not them.airborne then liftoff = nil end
  -- the move they just started, named, tallied under the situation it answers (before the watch closes)
  if them.attacking and not (prev and prev.them.attacking) then
    local name = H.name_move(them.chara, them.anim)
    local sit = (watch and watch.kind) or (them.airborne and "air") or "neutral"
    observe_move(sit, name)
    H.last_move = { sit = sit, move = name, frame = seen.frame }
    local pt = H.punish_on and PUNISH[them.chara] and PUNISH[them.chara][name]
    if pt and not me.airborne and not me.down then
      local r = routine_for(pt.y)
      if r then
        pending_punish = { at = seen.frame + pt.k - 1 - lead_of(r) - H.REACTION, r = r, y = pt.y, x = name,
                           dmg = pt.dmg, guard = pt.guard, life = me.life, gap = pt.gap }
      end
    end
  end
  -- the read: open a watch when a situation starts, close it with their answer
  if watch then
    local t = seen.frame - watch.t0
    local resp
    if t > 0 and them.attacking then
      local _, mv = H.name_move(them.chara, them.anim)
      resp = (mv and mv.kind == "throw") and "throw" or "attack"   -- throws are beaten by different things than strikes
    elseif liftoff and liftoff.clean and them.y > JUMP_HEIGHT then resp = "jump"   -- a real jump, not a launch or a hop
    elseif watch.kind == "after_block" and d > watch.d0 + 60 then resp = "back"   -- pushback alone is ~30
    elseif t > (watch.kind == "wakeup" and 25 or 30) then resp = "nothing" end
    if resp then observe(watch.kind, resp, watch.corner); watch = nil end
  end
  local string_ended = prev and prev.them.attacking and not them.attacking and d < 140 and guarding
  local woke = prev and prev.them.down and not them.down
  if string_ended and not watch then watch = { kind = "after_block", t0 = seen.frame, d0 = d, corner = H.corner } end
  if woke then watch = { kind = "wakeup", t0 = seen.frame, d0 = d, corner = H.corner } end
  if them.down and not (prev and prev.them.down) then
    kd_at, meaty = seen.frame, nil
    kd_key = type(H.current) == "string" and H.current:gsub("^punish:", "") or "?"   -- what I did that put them down
  end
  if woke and kd_at then
    local dur = seen.frame - kd_at
    if dur > 10 and dur < 200 then
      for _, k in ipairs({ "all", kd_key }) do
        local l = down_durs[k] or {}
        down_durs[k] = l
        l[#l + 1] = dur
        if #l > 6 then table.remove(l, 1) end
      end
    end
    kd_at = nil
  end
  if liftoff and liftoff.clean and not liftoff.counted and them.y > JUMP_HEIGHT and liftoff.d < 230 then
    liftoff.counted = true
    reads.jumps = reads.jumps + 1
    if H.sensei and lesson and lesson.kind == "jumps" then sround.habit = sround.habit + 1 end
  end
  -- the time they could have jumped from: both grounded within jump range (close range too: those jumps count)
  if d < 230 and not them.airborne and not me.airborne then
    -- a rolling window, not all their history (Kohl): every neutral frame fades the old ones, so the read is about
    -- the last minute or so of neutral (JUMP_WINDOW frames), and a profile's old habits wash out as they change
    if reads.neutral > JUMP_WINDOW then                        -- a profile saved before the window: squash it once
      reads.jumps = reads.jumps * JUMP_WINDOW / reads.neutral; reads.neutral = JUMP_WINDOW
    end
    reads.jumps = reads.jumps * JUMP_FADE
    reads.neutral = reads.neutral * JUMP_FADE + 1
    reads.crouch = (reads.crouch or 0) * JUMP_FADE + (them.crouching and 1 or 0)   -- how much of neutral they sit low
    if H.sensei then sround.neutral = sround.neutral + 1 end
  end
  local jumpy = H.adaptive and H.read_jumps and jump_rate() > H.JUMPY

  -- an interrupt: a jump coming at me is answered even mid-walk (not mid-attack)
  local approaching = prev and math.abs(them.x - me.x) < math.abs(prev.them.x - prev.me.x)
  if them.airborne and not their_jump_seen and liftoff and liftoff.clean then
    their_jump_seen = true
    local walking = cur == R.walk_in or cur == R.walk_out or cur == R.wait or cur == R.guard or cur == nil
    local want = walking and not me.airborne and not me.down and approaching ~= false
       and (H.sensei and lesson and lesson.kind == "jumps" and chance(0.95)
            or chance((0.25 + 0.6 * L + (jumpy and 0.3 or 0)) * sty("_antiair")))
    local dp_name = (H.profile and (H.profile.dp or (H.profile.aa and H.profile.aa.name))) or "dp+LP"
    local aa_name = (H.profile and H.profile.aa and H.profile.aa.name) or "cr.HP"
    local measured = H.aa_measured and AA[me.chara]
    if want and measured then
      -- which of mine catches this jump from here, and when: shoryu first (it covers more), then the normal
      local k_now = (H.REACTION or 15) + H.AA_PREJUMP
      local choice, wait
      for _, c in ipairs(chance(0.55) and { { "shoryu", dp_name }, { "crhp", aa_name } } or { { "crhp", aa_name }, { "shoryu", dp_name } }) do
        local w = aa_window(me.chara, c[2], d, them.chara)
        if w and k_now <= w[2] then
          local dl = math.max(0, w[1] - k_now)
          if not choice or dl < wait then choice, wait = c[1], dl end
          if dl == 0 then break end
        end
      end
      if choice then
        local unpack_ = table.unpack or unpack
        R.__aa = wait > 0 and seq({ wait, { back = true } }, unpack_(R[choice])) or R[choice]
        start("__aa", wait > 0 and string.format("you jumped from %d. anti-air in %d frames", d, wait) or "you jumped. anti-air")
        H.current = choice
      else
        start("block_high", string.format("you jumped from %d: nothing of mine catches that. blocking", d))
      end
    elseif want and d < 170 then
      start(chance(0.55) and "shoryu" or "crhp", "you jumped. anti-air")
    end
  end
  -- in the air and coming: if I'm not anti-airing, I stand. A jump attack hits a crouching guard (bet #297: the stock
  -- CPU jumps ~16 times a round and landed 3.1 jump-ins per round, most on my down-back guard)
  -- (any liftoff not from my hit: hops like Ibuki's f.MK are overheads too; whether the gap shrinks doesn't matter,
  -- walking out keeps it level. v1 needed both and rarely fired: bet #297)
  if H.stand_vs_air and them.airborne and seen.frame - their_hurt_at > 30 and not me.airborne and not me.down
     and d < 240
     and (cur == R.guard or cur == R.block_low or cur == R.wait or cur == R.walk_in or cur == R.walk_out
          or (R.tech_guard and cur == R.tech_guard) or cur == nil) then
    start("block_high", "you're in the air, coming in. standing to block")
  end
  if not them.airborne then their_jump_seen = false end

  -- an attack seen coming while I'm idle or walking: block it (crouching: most of what's coming is low/mid)
  if them.attacking and not (prev and prev.them.attacking) and d < 150 and not me.airborne then
    local walking = cur == R.walk_in or cur == R.walk_out or cur == R.wait or cur == R.guard or cur == nil
    if walking and chance(0.35 + 0.55 * L) then start(them.airborne and "block_high" or "block_low", "saw your attack start. block") end
  end

  prev = seen
  if pending_punish then
    local pp = pending_punish
    if me.life < pp.life or me.airborne or me.down then
      pending_punish = nil                                -- it hit me, or I left the ground: no punish this time
    elseif seen.frame >= pp.at and pp.gap and pp.gap > 0 and d > pp.gap + 12 then
      pending_punish = nil                                -- further than the lab tested it: it would whiff
      H.punish_skipped = (H.punish_skipped or 0) + 1
    elseif seen.frame >= pp.at then
      pending_punish = nil
      R.__punish = pp.r
      start("__punish", string.format("you did %s, unsafe: blocked it, punishing with %s", pp.x, pp.y))
      H.current = "punish:" .. pp.y
      H.last_punish = { x = pp.x, y = pp.y, frame = seen.frame }
      return advance()
    else
      cur = nil
      H.current, H.why, H.options = "guard", "you did " .. pp.x .. ". blocking it, then punishing", nil
      return { back = true, down = pp.guard ~= "stand" }
    end
  end
  if them.attacking then last_attack = seen.frame end
  local pressured = seen.frame - last_attack < 40 and d < 130 and not them.airborne

  -- under pressure: a person doesn't react-block a 4-frame jab, they hold down-back because they're being
  -- pressed. Walking and waiting give way to guarding at once; after a few blocks, sometimes take a turn.
  if pressured and (cur == nil or cur == R.walk_in or cur == R.wait or cur == R.dash_in) and not me.airborne then
    cur = nil
  end
  -- their string just ended against my guard, or they just got up: my turn to choose, from the read
  if string_ended and not me.airborne and not me.down and (cur == nil or guarding) then
    guarded = 0
    start(choose("after_block"), H.adaptive and "your string ended. my read on that picks" or "your string ended. my habits pick")
    return advance()
  end
  local meaty_fired = meaty and meaty.fired
  if woke then meaty = nil end
  if woke and not meaty_fired and not me.airborne and not me.down and d < 160 and (cur == nil or guarding or cur == R.walk_in) then
    start(choose("wakeup"), H.adaptive and "you're getting up. my read on that picks" or "you're getting up. my habits pick")
    return advance()
  end
  if busy() then return advance() end
  if pressured and not me.airborne and not me.down then
    guarded = guarded + 1
    if guarded > 20 and chance(0.04 + 0.06 * L) then
      guarded = 0
      start(pick({ { "shoryu", 1 + L }, { "throw", 2 }, { "chain_low", 1.5 }, { "walk_out", 1 } }), "blocked long enough. taking a turn")
      return advance()
    end
    H.current, H.why, H.options = "guard", "you're pressing me. holding down-back", nil
    return { back = true, down = true }
  end
  guarded = 0
  if me.airborne then return {} end

  -- waking up: mostly block, sometimes the reversal
  if me.down then was_down = true; return {} end
  if was_down then
    was_down = false
    start(chance((0.25 * L + 0.05) * sty("_reversal")) and "shoryu" or "block_low", "I'm getting up. block, or gamble a reversal")
    return advance()
  end

  -- they're down, and I know how long for: pick the wakeup option now and time it to their real wake frame
  local D = H.meaty_on and them.down and kd_at and median_down(kd_key)
  if D and not me.airborne and not me.down and d < 120 then
    local wake = kd_at + D                     -- in their (seen) frames
    if not meaty and seen.frame >= wake - H.REACTION - 10 then
      local opt = choose("wakeup")
      local S = STRIKE_S[opt] or (opt == "crmk" and (mine("poke").startup or 7)) or nil
      meaty = { opt = opt, at = S and (wake - H.REACTION - S + 1) or (wake - H.REACTION), strike = S ~= nil }
    end
    if meaty and not meaty.fired then
      if seen.frame >= meaty.at then
        meaty.fired = true
        start(meaty.opt, meaty.strike and string.format("you get up in %d frames. meaty %s", D, meaty.opt)
              or string.format("you get up in %d frames. ready with %s", D, meaty.opt))
        return advance()
      end
      cur = nil
      H.current, H.why, H.options = "wait", "you're down. timing your wakeup", nil
      return {}
    end
  end
  -- they're down: close in for their wakeup
  if them.down and d > 80 then start("walk_in", "you're down. walking in for your wakeup"); return advance() end

  -- whiff punish, measured: their named move can't reach me from here, and what's left of it gives me time
  if H.spacing_on and them.attacking and H.last_move and not them.airborne then
    local _, wm = H.name_move(them.chara, them.anim)
    local wr = eff_reach(them.chara, wm, me.chara)
    if wm and wr and wm.total and (wm.kind == "normal" or wm.kind == "command") and d > wr + BODY then
      local left = wm.total - (seen.frame - H.last_move.frame + H.REACTION)
      local limb = wr * 0.6         -- their limb is out and hittable while the move lasts
      local sw, pk = mine("sweep", me.chara, them.chara), mine("poke", me.chara, them.chara)
      local opt = (left > (sw.startup or 6) + 1 and d - limb <= sw.reach + BODY) and "sweep"
               or (left > (pk.startup or 7) + 1 and d - limb <= pk.reach + BODY) and "crmk" or nil
      if opt and chance(0.35 + 0.5 * L) then
        start(opt, string.format("you whiffed %s (%d frames left). punishing it", wm.move, left), true)
        return advance()
      end
    end
  end
  -- whiff punish, rough (no spacing data): they're mid-attack and out of reach of their own button
  if not H.spacing_on and them.attacking and d > 110 * S and d < 175 * S and chance(0.15 + 0.35 * L) then
    start(chance(0.5) and "crmk" or "sweep", "you whiffed in my range. punish", true)
    return advance()
  end

  -- a regular's preferred range (style _range, in Ken's units; _pull = how hard they hold it). A zoner backs
  -- off to fireball range, a rushdown player walks in. Against the wall, backing off does nothing: stop trying.
  local pref = H.style and H.style._range
  if pref and not them.down then
    local P, pull = math.min(pref * S, 250), H.style._pull or 0.5   -- capped: the stage only gets so wide
    local cornered = backing_x and math.abs(me.x - backing_x) < 2
    if d < P - 30 * S and not cornered and chance(pull) then
      backing_x = me.x
      -- holding range: back off, or use the keep-away tool if I have one (a style lifts it from base 0)
      local c = pick({ { "walk_out", 1 }, { "hadoken", 0 } })
      start(c, c == "walk_out" and "I like it at range. backing off" or "I like it at range. keep-away"); return advance()
    elseif d > P + 40 * S and chance(pull) then
      backing_x = nil
      start(chance(0.3) and "dash_in" or "walk_in", "closing to where I like it"); return advance()
    end
    if d >= P - 30 * S then backing_x = nil end
  end

  -- spacing: inside the reach of their best fast poke, step out; just outside it, wait for the whiff
  local tr = H.spacing_on and not them.down and their_reach(them.chara, me.chara)
  if tr and d > 80 * S and chance(0.7) then
    local pk = mine("poke", me.chara, them.chara)
    local can_poke = d <= pk.reach + BODY
    if d < tr + BODY + 5 then
      H.situation = "footsies"
      start(pick({ { "walk_out", 4 }, { "guard", 3 }, { "crmk", can_poke and 2 or 0 } }),
            string.format("inside your poke's reach (%d). stepping out", tr))
      return advance()
    elseif d < tr + BODY + 35 then
      H.situation = "footsies"
      start(pick({ { "guard", 4 }, { "wait", 2 }, { "walk_in", 1 }, { "crmk", (can_poke and pk.reach > tr) and 2.5 or 0 } }),
            string.format("just outside your reach (%d). waiting for you to whiff", tr))
      return advance()
    end
  end
  local B = bands(me.chara, them.chara, S)
  H.band_now = B
  H.situation = d > B.mid and "far" or d > B.foot and "mid" or d > B.close and "footsies" or "close"
  if d > B.mid then
    start(pick({ { "walk_in", 6 }, { "dash_in", 2 }, { "hadoken", 3 }, { "jump_in", 0 }, { "guard", 0 } }),
          "far away. close in or fireball")
  elseif d > B.foot then
    start(pick({ { "walk_in", 6 }, { "dash_in", 1 }, { "hadoken", 2 }, { "guard", 3 + (jumpy and 6 or 0) },
                 { "jump_in", jumpy and 0 or 0.5 + 0.5 * L } }), jumpy and "mid range. you jump a lot, so I wait" or "mid range")
  elseif d > B.close then                              -- footsie range: the poke war
    local opts = { { "crmk_fb", 1.5 * L }, { "walk_in", 2.5 }, { "walk_out", 2 }, { "guard", 5 + (jumpy and 5 or 0) },
                   { "jump_in", jumpy and 0 or 0.4 + 0.6 * L }, { "neutral_jmk", 0.4 }, { "hadoken", 0 } }
    if kit_on("poke") then append(opts, kit_options("poke", 3.5 + 1.5 * L))      -- the whole kit's pokes, same share
    else append(opts, { { "crmk", 1.5 + 1.5 * L }, { "stmk", 1 }, { "crmp", 1 } }) end
    start(pick(opts), jumpy and "footsies. you jump a lot, so I guard more" or "footsies")
  else                                                  -- close: throws, chains, frame traps, or get out
    local tg = tech_on() and (4 - L) * math.min(0.6, 3 * their_throw_share()) or 0   -- they throw: some guard is a crouch tech
    local opts = { { "throw", 1 + L }, { "chain_low", 1.5 },
                   { "guard", 4 - L - tg }, { "tech_guard", tg }, { "walk_out", 2 }, { "shoryu", 0.3 * L },
                   { "jump_in", 0 }, { "neutral_jmk", 0 } }
    if kit_on("close") then append(opts, kit_options("close", 1.8))
    else append(opts, { { "clmp", 1 }, { "crmp", 0.8 } }) end
    -- the high/low guess, off how much of neutral they spend crouching: overheads for sitters, lows for standers
    local sit = reads.neutral > 60 and math.min(1, (reads.crouch or 0) / reads.neutral) or 0.5
    if kit_on("overhead") then append(opts, kit_options("overhead", 0.3 + 1.2 * sit)) end
    if kit_on("low") then append(opts, kit_options("low", 0.3 + 1.2 * (1 - sit))) end
    start(pick(opts), "close. throw, frame trap, or leave")
  end
  return advance()
end

return H
