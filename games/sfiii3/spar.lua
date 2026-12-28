-- mystic-eyes sparring partner for Third Strike: Kohl is P1, Ken (hands/spar_ken.lua) is P2.
-- Offline only. Load it from the title screen (3s-spar does) or mid-match.
--
--   * The brain sees only perception's delayed, screen-only frame and returns intents; this runner turns them
--     into P2 inputs.
--   * Coach side (full memory, like a training mode): gets P2 into the match as Ken, holds the timer, refills
--     life after each exchange so the round never ends, logs every frame with the watcher, and keeps score.
--
-- Env: MYSTIC_REACTION frames of lag (default 15), MYSTIC_LEVEL 0..1 (default 0.6),
--      MYSTIC_SPAR_ROUNDS=1 to play real rounds (no refill, timer runs),
--      MYSTIC_SPAR_SELFTEST=1 to drive P1 with a scripted scrub (for testing with nobody at the controls),
--      MYSTIC_SPAR_DUMMY=masher|jumper|wakeup|turtle (self-test: a habit dummy from dummies.lua instead),
--      MYSTIC_SPAR_EXPERIMENT=1: real rounds, the read on in odd rounds and off in even ones (bet #249),
--      MYSTIC_SPAR_READ=1: the read on (default off; the experiment overrides it), MYSTIC_TURBO=1 (self-test only).

local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = script_dir()

local SELFTEST = os.getenv("MYSTIC_SPAR_SELFTEST") == "1"
-- vs the game's own CPU: only P2 (the bot) coins in and starts, so arcade mode puts the CPU on P1. Nobody of ours
-- drives P1, and rounds are real (arcade). A test opponent we didn't write.
local VS_CPU = SELFTEST and os.getenv("MYSTIC_SPAR_VS_CPU") == "1"
local function env(k) local v = os.getenv(k); if v == "" then return nil end; return v end
if not SELFTEST or env("MYSTIC_SPAR_WATCH") then dofile(DIR .. "watcher.lua") end   -- a person's play is logged; a self-test's only on request (demos)
local perception = dofile(DIR .. "hands\\perception.lua")
local brain = perception.load_hands(env("MYSTIC_SPAR_BRAIN") or (DIR .. "hands\\spar_ken.lua"))
local overlay = dofile(DIR .. "overlay.lua")
-- MYSTIC_SPAR_SEED: the bot's dice. Everything is deterministic, so repeat runs need different seeds to be
-- independent (bet #253's "replicates" replayed identically without this).
if env("MYSTIC_SPAR_SEED") and brain.seed then brain.seed(tonumber(env("MYSTIC_SPAR_SEED"))) end

-- self-test option: replay P1's directions and buttons from a watcher log (blind to what P2 does)
local REPLAY = nil
if SELFTEST and env("MYSTIC_SPAR_REPLAY") then
  REPLAY = {}
  for line in io.lines(env("MYSTIC_SPAR_REPLAY")) do
    local dir, btn = line:match('"p1":{.-"dir":(%d+),"btn":(%d+)')
    if dir then REPLAY[#REPLAY + 1] = { tonumber(dir), tonumber(btn) } end
  end
  print("spar: replaying " .. #REPLAY .. " frames of P1 input")
end
local replay_i = 0

local REACTION = tonumber(os.getenv("MYSTIC_REACTION") or "") or 15
brain.level = tonumber(os.getenv("MYSTIC_LEVEL") or "") or 0.6
local EXP = os.getenv("MYSTIC_SPAR_EXPERIMENT") or ""
local EXPERIMENT = EXP == "meaty" or EXP == "spacing" or EXP == "punish" or EXP == "1" or EXP == "learn" or EXP == "combos" or EXP == "plan" or EXP == "corner" or EXP == "counters" or EXP == "reach" or EXP == "bands" or EXP == "gate" or EXP == "jump" or EXP == "aa" or EXP == "aavs" or EXP == "tech" or EXP == "stand" or EXP == "kitatk" or EXP == "kitmix" or EXP == "kitpoke" or EXP == "kitclose" or EXP == "nlearn"  -- "1": read on/off by round (bet #249); "learn": read always on,
local FACTOR = (EXP == "meaty" or EXP == "spacing" or EXP == "punish" or EXP == "learn" or EXP == "combos" or EXP == "plan" or EXP == "corner" or EXP == "counters" or EXP == "reach" or EXP == "bands" or EXP == "gate" or EXP == "jump" or EXP == "aa" or EXP == "aavs" or EXP == "tech" or EXP == "stand" or EXP == "kitatk" or EXP == "kitmix" or EXP == "kitpoke" or EXP == "kitclose" or EXP == "nlearn") and EXP or "read" -- what works on/off by round (bet #252); "combos": combos on/off
local ROUNDS = os.getenv("MYSTIC_SPAR_ROUNDS") == "1" or EXPERIMENT or VS_CPU or os.getenv("MYSTIC_SENSEI") == "1"
brain.adaptive = os.getenv("MYSTIC_SPAR_READ") == "1" or EXP == "learn"
brain.learn = os.getenv("MYSTIC_SPAR_LEARN") == "1"
brain.combos_on = os.getenv("MYSTIC_SPAR_COMBOS") == "1"
brain.sensei = os.getenv("MYSTIC_SENSEI") == "1"     -- sensei v0: one habit at a time (rounds on)
if brain.sensei then brain.learn = false end
local PARTS = env("MYSTIC_SPAR_READ_PARTS")          -- "jumps" or "situations": use only that part of the read
brain.REACTION = REACTION
if env("MYSTIC_SPAR_PUNISH") == "0" then brain.punish_on = false end
if env("MYSTIC_SPAR_SPACING") == "0" then brain.spacing_on = false end
if env("MYSTIC_SPAR_MEATY") == "0" then brain.meaty_on = false end
if env("MYSTIC_SPAR_MOVE_READ") == "0" then brain.move_read = false end   -- ablation: category read only
if PARTS == "jumps" then brain.read_situations = false elseif PARTS == "situations" then brain.read_jumps = false end
local DUMMY_NAME = SELFTEST and env("MYSTIC_SPAR_DUMMY")
local DUMMIES = DUMMY_NAME and dofile(DIR .. "dummies.lua") or nil
local dummy = DUMMIES and DUMMIES.new(DUMMY_NAME) or nil
local last_switches = 0
if SELFTEST and os.getenv("MYSTIC_TURBO") == "1" then emu.speedmode("turbo") end
PROFILE_STATUS = "ken"
local KEN = tonumber(os.getenv("MYSTIC_SPAR_P2") or "") or 11   -- P2's character (the name stuck from Ken-only days)
-- character profiles generated from the lab's knowledge (tools/profiles.py); Ken plays his hand-tuned brain
do
  local ok, profiles = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\profiles.lua")
  if KEN ~= 11 then
    if env("MYSTIC_SPAR_NOPROFILE") then PROFILE_STATUS = "off_by_request"
    elseif ok and profiles and profiles[KEN] then brain.set_profile(profiles[KEN]); PROFILE_STATUS = "loaded"
    else PROFILE_STATUS = "missing"; print("spar: no profile for chara " .. KEN .. "; the brain will press Ken's inputs") end
  end
  -- lab-verified combos for the bot's character (tools/combos.py)
  -- the eyes' move names (tools/moveids.py): which move the other player is doing, from its animation id
  local okm, names = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\moves-anim.lua")
  if okm and names and brain.set_move_names then brain.set_move_names(names) end
  local okp, pun = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\punish.lua")   -- tools/punish.py
  if okp and pun and pun[KEN] and brain.set_punish then brain.set_punish(pun[KEN]) end
  local okr, reach = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\reach.lua")   -- tools/fastlab/reach.py
  if okr and reach and brain.set_reach and not env("MYSTIC_SPAR_BOXREACH") then brain.set_reach(reach) end
  REACH_TABLE = okr and reach or nil
  local okj, jumps = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\jumps.lua")   -- tools/fastlab/jumps.py
  if okj and jumps and brain.set_jumps then brain.set_jumps(jumps) end
  local oka, aa = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\antiair.lua")   -- tools/fastlab/antiair.py
  if oka and aa and brain.set_antiair then brain.set_antiair(aa) end
  -- the throw tech window (fast lab, Ken vs Ken: LP+LK from down-back breaks a throw on frames 4..8 after its input)
  if brain.set_tech then brain.set_tech({ 4, 8 }) end
  brain.stand_vs_air = true                       -- stand-block a jump I'm not anti-airing (bet #297)
  local okk, kit = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\kit.lua")   -- tools/fastlab/kit.py: every move, measured
  if okk and kit and kit[KEN] and brain.set_kit then brain.set_kit(kit[KEN]) end
  brain.neutral_learn = false                     -- bets #305, #309: both versions lost to the CPU (-4.5, -11.4); off until rethought
  local okc, combos = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\combos.lua")
  if okc and combos and combos[KEN] and brain.set_combos then brain.set_combos(combos[KEN]) end
end
-- an arcade regular as your opponent (the launcher's lobby): P2 wears their style, dice and level, the same way a
-- watched regular wears them as P1. Set by the launcher: MYSTIC_P2_REGULAR, MYSTIC_P2_STYLE, MYSTIC_P2_SEED,
-- MYSTIC_P2_LEVEL (MYSTIC_SPAR_P2 is the character they brought).
P2_REGULAR = env("MYSTIC_P2_REGULAR")
if P2_REGULAR and env("MYSTIC_P2_STYLE") then
  local st = {}
  for k, v in env("MYSTIC_P2_STYLE"):gmatch("([%w_]+)=([%d%.]+)") do st[k] = tonumber(v) end
  brain.style = st
  brain.seed(tonumber(env("MYSTIC_P2_SEED") or "") or 777)
  brain.level = tonumber(env("MYSTIC_P2_LEVEL") or "") or 0.6
end

local P1, P2 = 0x02068C6C, 0x02069104
local rb, rw, rws = memory.readbyte, memory.readword, memory.readwordsigned
local read = { rb = rb, rbs = memory.readbytesigned, rw = rw, rws = rws }
local eyes = perception.new(REACTION)

local function in_match()
  return (rb(0x020154C6) == 0xFF or rb(0x020154C8) == 0xFF) and rb(0x020154A7) == 0x02
end

-- character select (addresses from the community training scripts): per-player select state
-- (2 = choosing a character, 4 = choosing a super art) and the id the game will load for that player
local SEL_STATE = { 0x0201553D, 0x02015545 }
local SEL_ID = { 0x02011387, 0x02011388 }

local BUTTON = { lp = "Weak Punch", mp = "Medium Punch", hp = "Strong Punch",
                 lk = "Weak Kick", mk = "Medium Kick", hk = "Strong Kick" }
local SA_PICK = nil          -- the super-art cursor steps taken (MYSTIC_P1_SA)
local KEYS = { "Up", "Down", "Left", "Right", "Coin", "Start", "Weak Punch", "Medium Punch", "Strong Punch",
               "Weak Kick", "Medium Kick", "Strong Kick" }

-- ---- score (coach side) ---------------------------------------------------------------------------------
local score = { you_hit = 0, it_hit = 0, anti_airs = 0, your_jumps = 0, matches = 0, ken = nil }
local last_h1, last_h2, last_y1 = nil, nil, 0
local jump_open = false
local jump = nil            -- { start, bot } for P1's jump in progress
local last_blk = 0
local LOG_NAME = "spar-" .. os.date("%Y%m%d-%H%M%S") .. ((env("MYSTIC_RUN_TAG") and "-" .. env("MYSTIC_RUN_TAG")) or "") .. ".jsonl"
local log = io.open(DIR .. "mystic-watch\\" .. LOG_NAME, "w")
local function event(frame, what)
  if log then log:write(string.format('{"t":%d,"event":"%s","reaction":%d,"level":%.2f,"selftest":%s}\n',
    frame, what, REACTION, brain.level, tostring(SELFTEST))); log:flush() end
end
local last_event = ""

-- One line per decision: what it picked, why, the odds it rolled, and the read it had at that moment.
-- The play-by-play (tools/playbyplay.py) is written from these lines plus the watcher log.
-- ---- a regular on P1 (self-test only): a second, separately loaded brain with its own eyes (P1's side, the
-- same 15-frame delay), its own style and dice, playing its own character from the roster profiles.
-- Set by tools/regulars.py: MYSTIC_P1_REGULAR (name), MYSTIC_P1_STYLE ("throw=2,jump_in=0.3,_reversal=1.5"),
-- MYSTIC_P1_SEED, MYSTIC_P1_LEVEL, MYSTIC_P1_LEARN, MYSTIC_P1_CHARA.
local regular, reg_eyes, reg_intent, reg_decisions = nil, nil, nil, nil
if SELFTEST and env("MYSTIC_P1_STYLE") then
  regular = perception.load_hands(DIR .. "hands\\spar_ken.lua")
  local st = {}
  for k, v in env("MYSTIC_P1_STYLE"):gmatch("([%w_]+)=([%d%.]+)") do st[k] = tonumber(v) end
  regular.style = st
  regular.seed(tonumber(env("MYSTIC_P1_SEED") or "") or 777)
  regular.level = tonumber(env("MYSTIC_P1_LEVEL") or "") or 0.6
  regular.adaptive = true                         -- regulars read the bot too
  regular.learn = env("MYSTIC_P1_LEARN") == "1"
  local p1c = tonumber(env("MYSTIC_P1_CHARA") or "")
  local ok, profiles = pcall(dofile, DIR .. "..\\..\\knowledge\\sfiii3\\profiles.lua")
  if p1c and p1c ~= 11 and ok and profiles and profiles[p1c] then regular.set_profile(profiles[p1c]) end
  reg_eyes = perception.new(REACTION)
  event(0, "p1_regular_" .. tostring(env("MYSTIC_P1_REGULAR")) .. "_chara_" .. tostring(p1c) .. "_style_" ..
    env("MYSTIC_P1_STYLE"):gsub("[^%w_=.,]", ""):gsub("[=,]", "-"))
end
-- ---- the player's profile (consenting players only): MYSTIC_PLAYER names them; no name, no profile, and this
-- set's read is forgotten at the end. Files live in local/players (git-ignored). MYSTIC_PLAYER_COLD=1 skips the
-- warm start (the cold arm of the profile bet) but still records the set.
local PLAYERS = dofile(DIR .. "players.lua")
local PLAYERS_DIR = DIR .. "..\\..\\local\\players"
local prof, prof_entry = nil, nil
if env("MYSTIC_PLAYER") then
  local why
  prof, why = PLAYERS.load(PLAYERS_DIR, env("MYSTIC_PLAYER"))
  if prof then
    local cold = env("MYSTIC_PLAYER_COLD") == "1"
    if not cold then PLAYERS.warm(brain, prof) end
    prof.sets = (prof.sets or 0) + 1
    prof_entry = { log = LOG_NAME, date = os.date("%Y-%m-%d %H:%M"), bot_won = 0, bot_lost = 0, warm = not cold }
    prof.history = prof.history or {}
    table.insert(prof.history, prof_entry)
    while #prof.history > 50 do table.remove(prof.history, 1) end
    event(0, "player_profile_" .. PLAYERS.safe_id(env("MYSTIC_PLAYER")) .. "_" .. why:gsub("%W", "_") ..
      (cold and "_cold" or "_warm") .. "_sets_" .. prof.sets)
  end
end
brain.sensei_begin()                     -- with a warm profile, sensei can name the lesson from the first round
local sensei_msg, sensei_until = "", 0
local function save_profile(res)
  if not prof then return end
  if res == "won" then prof_entry.bot_won = prof_entry.bot_won + 1 elseif res == "lost" then prof_entry.bot_lost = prof_entry.bot_lost + 1 end
  PLAYERS.capture(prof, brain)
  PLAYERS.save(PLAYERS_DIR, prof)
end
local function regular_inputs(inp, intent, facing_right)
  if intent.fwd then inp[facing_right and "P1 Right" or "P1 Left"] = true end
  if intent.back then inp[facing_right and "P1 Left" or "P1 Right"] = true end
  if intent.up then inp["P1 Up"] = true end
  if intent.down then inp["P1 Down"] = true end
  for b, name in pairs(BUTTON) do if intent[b] then inp["P1 " .. name] = true end end
end

local last_decisions = nil
local last_move_logged = nil
local last_read_sig = ""
local last_results_n = nil
local function q(s) return '"' .. tostring(s):gsub('[%c"\\]', '') .. '"' end
local function tl(t, order)
  local parts = {}
  for _, k in ipairs(order) do parts[#parts + 1] = string.format('%s:%.2f', q(k), (t or {})[k] or 0) end
  return "{" .. table.concat(parts, ",") .. "}"
end
local function log_decision(frame, seen)
  last_decisions = brain.decisions
  if not log then return end
  local opts = {}
  for _, e in ipairs(brain.options or {}) do opts[#opts + 1] = string.format('[%s,%.2f]', q(e[1]), e[2]) end
  local r = brain.reads or {}
  local tilts = {}                                    -- the plan's factor on each option, and where (the plan audit)
  for _, e in ipairs((brain.tilts and brain.tilts.list) or {}) do tilts[#tilts + 1] = string.format('[%s,%.3f]', q(e[1]), e[2]) end
  local sit = brain.tilts and brain.tilts.sit or brain.situation or ""
  log:write(string.format('{"t":%d,"decision":{"seen_frame":%d,"routine":%s,"why":%s,"options":[%s],"sit":%s,"tilts":[%s],"read_on":%s,"learn_on":%s,' ..
    '"after_block":%s,"wakeup":%s,"jump_rate":%.2f,"distance":%d,"plan":%d,"corner":%s}}\n', frame, seen.frame, q(brain.current), q(brain.why),
    table.concat(opts, ","), q(sit), table.concat(tilts, ","), tostring(brain.adaptive == true), tostring(brain.learn == true),
    tl(r.after_block, { "attack", "throw", "jump", "nothing", "back" }), tl(r.wakeup, { "attack", "throw", "jump", "nothing" }),
    brain.jump_rate and brain.jump_rate() or 0, seen.distance, (brain.plan_on and brain.plan and brain.plan.id) or 0, q(brain.corner or "mid")))
  log:flush()
end
event(0, "p2_chara_" .. KEN .. "_profile_" .. PROFILE_STATUS)

local swings = {}     -- [1|2] = the swing in progress (keep_score)
local p1_named = nil  -- { move, frame }: the last move start P1's animation named (for taken_by_)
local function keep_score(frame)
  local h1, h2, y1 = rw(P1 + 0x33E), rw(P2 + 0x33E), rws(P1 + 0x68)
  if brain.name_move then
    local n1 = brain.name_move(rw(P1 + 0x3C0), rw(P1 + 0x202))
    if n1 and n1 ~= "?" then p1_named = { n1, frame } end
  end
  if last_h1 then
    if h2 > last_h2 then score.you_hit = score.you_hit + 1; last_event = "you hit it"; event(frame, "p1_hit")
      -- what hit it, live (not the eyes' delayed view): the audit's "what hits me while I guard" (unknown ids as ?_<id>)
      local a1 = rw(P1 + 0x202)
      local nm = brain.name_move and brain.name_move(rw(P1 + 0x3C0), a1)
      if (not nm or nm == "?") and p1_named and frame - p1_named[2] <= 45 then nm = p1_named[1] end   -- mid-move id: the move it started
      event(frame, "taken_by_" .. tostring(nm or "?"):gsub("[^%w%.%+]", "_") .. "_" .. a1)
    end
    if h1 > last_h1 then
      score.it_hit = score.it_hit + 1
      last_event = "it hit you" .. (jump_open and " (anti-air)" or "")
      if jump_open then score.anti_airs = score.anti_airs + 1; jump_open = false; event(frame, "p2_antiair")
      else event(frame, "p2_hit") end
    end
  end
  if h1 > (last_h1 or h1) then score.p1_hit_at = frame end
  if y1 > 0 and last_y1 <= 0 and frame - (score.p1_hit_at or -999) > 30 then   -- a jump, not a launch
    score.your_jumps = score.your_jumps + 1; jump_open = true
    jump = { start = frame, h1 = h1, h2 = h2, d = math.abs(rws(P1 + 0x64) - rws(P2 + 0x64)) }
  end
  if jump and not jump.bot and frame - jump.start >= REACTION then jump.bot = brain.current or "idle" end
  if jump and (h1 > jump.h1 or h2 > jump.h2 or y1 <= 0) then
    local out = h1 > jump.h1 and "anti_aired" or (h2 > jump.h2 and "jumper_hit" or "landed")
    event(frame, string.format('jump_%s_d%d_bot_%s_air%d', out, jump.d, jump.bot or "?", frame - jump.start))
    jump = nil
  end
  if y1 <= 0 then jump_open = false end
  if y1 > 0 and not jump then jump_open = false end
  local blk = rb(P2 + 0x3D3)
  if blk ~= 0 and last_blk == 0 then event(frame, "p2_block") end
  -- swings: every attack either connects (the other side is hit or blocks) or whiffs. A whiff by P1 that the bot
  -- hits within 40 frames of it ending (or stuffs mid-swing) is a whiff punished. P1+0x428 is set from the press
  -- until contact or the end of the active frames (fast lab trace, 2026-12-26). A projectile's clears when it
  -- leaves the hand, so projectiles and throws read as whiffs here: the analysis leaves those routines out.
  local d = math.abs(rws(P1 + 0x64) - rws(P2 + 0x64))
  local blk1 = rb(P1 + 0x3D3)
  for side = 1, 2 do
    local base = side == 1 and P1 or P2
    local their_h, their_blk = side == 1 and h2 or h1, side == 1 and blk or blk1
    local sw = swings[side]
    local atk = rb(base + 0x428) ~= 0
    if atk and sw and sw.done and not sw.connect and frame - sw.done > 0 then
      swings[side], sw = nil, nil                 -- a new swing before the punish window closed: the old one went unpunished
    end
    if atk and not sw then
      local who = side == 2 and brain or regular
      sw = { t = frame, d = d, h = their_h, my_h = side == 1 and h1 or h2, life = rb((side == 1 and P2 or P1) + 0x9F),
             r = (who and who.current) or "?" }
      swings[side] = sw
    end
    if sw and not sw.done then
      if their_h > sw.h or their_blk ~= 0 or rb((side == 1 and P2 or P1) + 0x9F) ~= sw.life then sw.connect = true end
      if not atk and not sw.off then sw.off = frame end
      if atk and sw.off then sw.off = nil end         -- a chained or cancelled move: the same swing goes on
      -- the flag clears at contact and blockstun shows a frame later, so the verdict waits 4 frames
      if sw.off and frame - sw.off >= 4 then
        sw.done = frame
        event(frame, string.format("p%d_%s_d%d_%s", side, sw.connect and "connect" or "whiff", sw.d, sw.r))
      end
    end
    if sw and sw.done then
      local punished = (side == 1 and h1 or h2) > sw.my_h
      if sw.connect or (not punished and frame - sw.done > 40) then swings[side] = nil
      elseif punished then
        event(frame, string.format("p%d_whiff_punished_d%d", side, sw.d)); swings[side] = nil
      end
    end
  end
  last_blk = blk
  last_h1, last_h2, last_y1 = h1, h2, y1
end

-- life refill: once both have been out of hitstun/attacks for a moment, top both bars back up
local quiet = 0
local function refill()
  local calm = rb(P1 + 0x428) == 0 and rb(P2 + 0x428) == 0 and rb(P1 + 0x45) == 0 and rb(P2 + 0x45) == 0
               and rb(P1 + 0x20E) ~= 0x26 and rb(P2 + 0x20E) ~= 0x26
  quiet = calm and quiet + 1 or 0
  if quiet == 45 then
    memory.writebyte(P1 + 0x9F, 160)
    memory.writebyte(P2 + 0x9F, 160)
  end
  memory.writebyte(0x02011377, 100)   -- round timer held
end

-- ---- self-test P1: a scripted scrub (walks, jumps in, pokes, sometimes blocks) --------------------------
local s_rng, s_left, s_cur = 99, 0, {}
local function s_rand(n) s_rng = (s_rng * 1103515245 + 12345) % 2147483648; return s_rng % n end
local function scrub(inp)
  if s_left <= 0 then
    local r = s_rand(100)
    if r < 25 then s_cur, s_left = { fwd = true }, 20
    elseif r < 35 then s_cur, s_left = { back = true }, 15
    elseif r < 50 then s_cur, s_left = { up = true, fwd = true, late = "Strong Kick" }, 45
    elseif r < 65 then s_cur, s_left = { down = true, btn = "Medium Kick" }, 25
    elseif r < 75 then s_cur, s_left = { btn = "Medium Punch" }, 20
    elseif r < 90 then s_cur, s_left = { back = true, down = true }, 25
    else s_cur, s_left = {}, 15 end
    s_cur.age = 0
  end
  s_left = s_left - 1
  s_cur.age = s_cur.age + 1
  local right = memory.readbytesigned(P1 + 0x0A) == 1
  if s_cur.fwd and s_cur.age < 3 or (s_cur.fwd and not s_cur.up) then inp[right and "P1 Right" or "P1 Left"] = true end
  if s_cur.back then inp[right and "P1 Left" or "P1 Right"] = true end
  if s_cur.up and s_cur.age < 3 then inp["P1 Up"] = true end
  if s_cur.down then inp["P1 Down"] = true end
  if s_cur.btn and s_cur.age == 1 then inp["P1 " .. s_cur.btn] = true end
  if s_cur.late and s_cur.age == 18 then inp["P1 " .. s_cur.late] = true end
end

-- ---- each frame -------------------------------------------------------------------------------------------
local clock = 0
-- rounds (coach side): the round ends when the match state drops; the winner has more life left
local was_in, round_no, l1, l2 = false, 0, 0, 0
local tally = { on = { won = 0, lost = 0, draw = 0 }, off = { won = 0, lost = 0, draw = 0 },
                fixed = { won = 0, lost = 0, draw = 0 }, adaptive = { won = 0, lost = 0, draw = 0 },
                plan = { won = 0, lost = 0, draw = 0 }, typed = { won = 0, lost = 0, draw = 0 },
                measured = { won = 0, lost = 0, draw = 0 }, box = { won = 0, lost = 0, draw = 0 },
                kit = { won = 0, lost = 0, draw = 0 } }
local function arm()
  if FACTOR == "learn" then return brain.learn and "on" or "off" end
  if FACTOR == "punish" then return brain.punish_on and "on" or "off" end
  if FACTOR == "spacing" then return brain.spacing_on and "on" or "off" end
  if FACTOR == "meaty" then return brain.meaty_on and "on" or "off" end
  if FACTOR == "combos" then return brain.combos_on and "on" or "off" end
  if FACTOR == "corner" then return brain.corner_read and "on" or "off" end
  if FACTOR == "counters" then return brain.counters end
  if FACTOR == "reach" then return brain.reach_arm or "box" end
  if FACTOR == "bands" then return brain.kit_bands and "kit" or "fixed" end
  if FACTOR == "gate" then return brain.gate_close and "on" or "off" end
  if FACTOR == "jump" then return brain.jump_fix and "on" or "off" end
  if FACTOR == "aa" then return brain.aa_measured and "on" or "off" end
  if FACTOR == "aavs" then return brain.aa_vs and "on" or "off" end
  if FACTOR == "tech" then return brain.tech and "on" or "off" end
  if FACTOR == "stand" then return brain.stand_vs_air and "on" or "off" end
  if FACTOR == "kitatk" then return brain.kit_attacks and "on" or "off" end
  if FACTOR == "kitmix" or FACTOR == "kitpoke" or FACTOR == "kitclose" then
    local r = brain.kit_roles or {}
    return (r.overhead or r.poke or r.close) and "on" or "off"
  end
  if FACTOR == "nlearn" then return brain.neutral_learn and "on" or "off" end
  if FACTOR == "plan" then return brain.plan_on and "plan" or (brain.adaptive and "adaptive" or "fixed") end
  return brain.adaptive and "on" or "off"
end
-- Replays: at each round start, a savestate next to the logs (local/replays, git-ignored, never shipped). The
-- watcher's round log starts on this same frame, so the state plus its inputs reproduce the round exactly
-- (games/sfiii3/replay.lua, tools/replay.py). On for people's sets; self-tests only with MYSTIC_REPLAYS=1.
local REPLAYS = env("MYSTIC_REPLAYS") == "1" or (not SELFTEST and env("MYSTIC_REPLAYS") ~= "0")
local REPLAY_DIR = DIR .. "..\\..\\local\\replays\\"
if REPLAYS then os.execute('mkdir "' .. REPLAY_DIR:gsub("\\$", "") .. '" 2>nul') end
local function save_replay_state(frame, n)
  if not REPLAYS then return end
  local name = LOG_NAME:gsub("%.jsonl$", "") .. "-m" .. n .. ".fs"
  local ok, err = pcall(function() savestate.save(savestate.create(REPLAY_DIR .. name)) end)
  if log then
    log:write(string.format('{"t":%d,"replay_state":"%s","ok":%s}\n', frame, name, tostring(ok))); log:flush()
  end
  if not ok then print("spar: replay savestate failed: " .. tostring(err)) end
end
local function round_start(frame)
  round_no = round_no + 1
  save_replay_state(frame, round_no)
  if EXPERIMENT then
    if FACTOR == "meaty" then brain.meaty_on = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "spacing" then brain.spacing_on = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "punish" then brain.punish_on = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "learn" then brain.learn = (round_no % 2 == 1)
    elseif FACTOR == "combos" then brain.combos_on = (round_no % 2 == 1); brain.adaptive = true
    elseif FACTOR == "counters" then                -- the typed counter table vs the measured one, same read
      brain.counters = (round_no % 2 == 1) and "measured" or "typed"; brain.adaptive = true; brain.learn = true
    elseif FACTOR == "reach" then                   -- measured reach (tools/fastlab/reach.py) vs box reach + BODY
      brain.reach_arm = (round_no % 2 == 1) and "measured" or "box"
      brain.set_reach(brain.reach_arm == "measured" and REACH_TABLE or {}); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "nlearn" then                  -- neutral learning on/off, with the whole kit's attacks in both arms
      brain.neutral_learn = (round_no % 2 == 1); brain.kit_attacks = true; brain.adaptive = true; brain.learn = true
    elseif FACTOR == "kitmix" or FACTOR == "kitpoke" or FACTOR == "kitclose" then   -- one role from the kit, on/off
      local on = (round_no % 2 == 1)
      brain.kit_roles = FACTOR == "kitmix" and { overhead = on, low = on } or { [FACTOR:sub(4)] = on }
      brain.adaptive = true; brain.learn = true
    elseif FACTOR == "kitatk" then                  -- attacks picked from the whole measured kit vs the fixed list
      brain.kit_attacks = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "stand" then                   -- stand-block jumps I'm not anti-airing vs keep crouching
      brain.stand_vs_air = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "tech" then                    -- crouch tech by anticipation vs plain guard
      brain.tech = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "aavs" then                    -- anti-air windows for their own jump's arc vs Ken's arc for all
      brain.aa_vs = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "aa" then                      -- measured anti-airs and the ground shoryu gate vs the old rule
      brain.aa_measured = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "jump" then                    -- measured jump-ins (press frame, gap window) vs the old frame-18 HK
      brain.jump_fix = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "gate" then                    -- the reach gate on the close game (throw, cr.LK, st.MP, cr.HP) vs pokes only
      brain.gate_close = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "bands" then                   -- range bands from both kits' measured reach vs the fixed 105/165/230
      brain.kit_bands = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "corner" then brain.corner_read = (round_no % 2 == 1); brain.adaptive = true; brain.learn = true
    elseif FACTOR == "plan" then                      -- bet #244 and #262: three arms in rotation
      local m = round_no % 3
      brain.adaptive, brain.learn, brain.plan_on = m ~= 1, m ~= 1, m == 0
    else brain.adaptive = (round_no % 2 == 1) end
  end
  event(frame, string.format("round_start_%d_%s_%s", round_no, FACTOR, arm()))
end
-- a set: first to SET_FT games (a game is first to 2 rounds; draws don't count). 0 = endless. When it ends, the set
-- screen shows for 5 s and the emulator closes itself, so the launcher comes back with the set report.
local SET_FT = tonumber(env("MYSTIC_SPAR_FT") or "") or 0
local games, game_rounds = { you = 0, bot = 0 }, { you = 0, bot = 0 }
local set_over = nil                     -- { winner, at } once the set is decided
-- the between-games card (Kohl: one habit, what it did about it): what it saw and picked this game
local game_picks, game_punish, card = { after_block = {}, wakeup = {} }, 0, nil
local RESP = { attack = "press a button", throw = "throw", jump = "jump", nothing = "wait", back = "back off" }
local SIT = { after_block = "after your blocked strings", wakeup = "when you get up" }
local function make_card(w)
  local lines = { w == "bot" and "GAME TO THE BOT" or "GAME TO YOU" }
  local best, bshare, bsit, btot = nil, 0, nil, 0
  for _, sit in ipairs({ "after_block", "wakeup" }) do
    local t, tot = (brain.reads or {})[sit] or {}, 0
    for _, v in pairs(t) do tot = tot + v end
    if tot >= 3 then
      for resp, v in pairs(t) do
        if RESP[resp] and v / tot > bshare then best, bshare, bsit, btot = resp, v / tot, sit, tot end
      end
    end
  end
  if best then
    lines[#lines + 1] = string.format("It noticed: %s you %s (%d%%).", SIT[bsit], RESP[best], math.floor(bshare * 100 + 0.5))
    local mv, mvn, mvt = nil, 0, 0
    for k, v in pairs(((brain.reads or {}).moves or {})[bsit] or {}) do
      if k ~= "?" then mvt = mvt + v; if v > mvn then mv, mvn = k, v end end
    end
    local pick, pn = nil, 0
    for k, v in pairs(game_picks[bsit]) do if v > pn then pick, pn = k, v end end
    if pick then
      if best == "attack" and mv and mvn / math.max(mvt, 1) >= 0.4 then
        lines[#lines] = lines[#lines]:gsub("%%%)%.$", "%%, mostly " .. mv .. ").")
      end
      lines[#lines + 1] = string.format("It answered with %s, %d time%s this game.", overlay.name(pick, brain), pn, pn == 1 and "" or "s")
    end
  end
  if game_punish > 0 then
    lines[#lines + 1] = string.format("It punished your unsafe moves %d time%s.", game_punish, game_punish == 1 and "" or "s")
  end
  if #lines == 1 then lines[2] = "Still reading you." end
  return lines
end
local function count_game(frame, res)
  if res == "draw" then return end
  local w = (res == "won") and "bot" or "you"
  game_rounds[w] = game_rounds[w] + 1
  if game_rounds[w] < 2 then return end
  games[w] = games[w] + 1
  game_rounds = { you = 0, bot = 0 }
  event(frame, string.format("game_end_%s_won_games_you_%d_bot_%d", w, games.you, games.bot))
  card = { lines = make_card(w), at = clock }
  if log then
    local qs = {}
    for _, l in ipairs(card.lines) do qs[#qs + 1] = q(l) end
    log:write(string.format('{"t":%d,"card":[%s]}\n', frame, table.concat(qs, ","))); log:flush()
  end
  game_picks, game_punish = { after_block = {}, wakeup = {} }, 0
  if prof_entry then prof_entry.games_you, prof_entry.games_bot = games.you, games.bot end
  if SET_FT > 0 and games[w] >= SET_FT and not set_over then
    set_over = { winner = w, at = clock }
    event(frame, string.format("set_end_%s_won_you_%d_bot_%d", w, games.you, games.bot))
    local mv = 0
    for k in pairs((brain.measured.all or {}).after_block or {}) do if k:find("^move:") then mv = mv + 1 end end
    event(frame, string.format("move_read_used_%d_moves_scored_after_block_%d", brain.move_read_used or 0, mv))
  end
end
local function round_end(frame)
  local res = (l2 > l1) and "won" or ((l1 > l2) and "lost" or "draw")   -- from the bot's side (P2)
  tally[arm()][res] = tally[arm()][res] + 1
  local r = brain.reads
  local ab, wk = r.after_block, r.wakeup
  event(frame, string.format("round_end_%d_" .. FACTOR .. "_%s_bot_%s_life_%d_%d_dummy_%s_ab_a%.1f_j%.1f_n%.1f_b%.1f_wk_a%.1f_j%.1f_n%.1f_jr%.2f",
    round_no, arm(), res, l1, l2, tostring(DUMMY_NAME), ab.attack, ab.jump, ab.nothing, ab.back,
    wk.attack, wk.jump, wk.nothing, r.jumps / (r.neutral / 600 + 1)))
  count_game(frame, res)
  save_profile(res)                                  -- every round: the emulator can be closed at any moment
  if brain.sensei then
    sensei_msg, sensei_until = brain.sensei_round_end(), clock + 300
    event(frame, "sensei_" .. sensei_msg:gsub("[^%w%.%,%:%-]", "_"))
  end
end
local last_seen = nil          -- the delayed frame the brain last decided on (the overlay's ghost)
-- the reasoner's plan (tools/reasoner.py): a separate process reads this log and, at round breaks, writes a plan
-- that reweights options the hands already have. Read here once a second; the brain applies it in pick().
brain.plan_on = brain.plan_on or env("MYSTIC_REASONER") == "1"
local PLAN_PATH = DIR .. "..\\..\\local\\plans\\" .. LOG_NAME:gsub("%.jsonl$", "") .. ".lua"
local plan_clock = 0
local function poll_plan(frame)
  plan_clock = plan_clock + 1
  if plan_clock % 15 ~= 0 then return end
  local ok, p = pcall(dofile, PLAN_PATH)
  if ok and type(p) == "table" and p.id and (not brain.plan or brain.plan.id ~= p.id) then
    brain.plan = p
    if log then
      local ws = {}
      for k, v in pairs(p.w or {}) do ws[#ws + 1] = string.format('"%s":%.2f', k, v) end
      for sit, t in pairs(p.sit or {}) do
        for k, v in pairs(t) do ws[#ws + 1] = string.format('"%s/%s":%.2f', sit, k, v) end
      end
      log:write(string.format('{"t":%d,"plan":{"id":%d,"line":%s,"w":{%s}}}\n', frame, p.id, q(p.line or ""), table.concat(ws, ",")))
      log:flush()
    end
  end
end

local last_label_logged = nil
local function before()
  local inp = {}   -- only P2's keys (and P1's in a self-test): Kohl's own inputs pass through untouched
  for _, k in ipairs(KEYS) do
    inp["P2 " .. k] = false
    if SELFTEST then inp["P1 " .. k] = false end
  end
  clock = clock + 1
  if set_over then                                   -- the set is decided: hands off, then close after the set screen
    joypad.set(inp)
    if clock - set_over.at >= 300 then
      save_profile(nil)
      if log then log:flush(); log:close(); log = nil end
      print("mystic-eyes: set over, closing")
      os.exit(0)
    end
    return
  end

  local inm = in_match()
  if inm and not was_in then round_start(memory.readdword(0x02007F00)) end
  if was_in and not inm then round_end(memory.readdword(0x02007F00)) end
  was_in = inm
  if inm then l1, l2 = memory.readbyte(P1 + 0x9F), memory.readbyte(P2 + 0x9F) end   -- unsigned: a full bar is 160

  if not inm then
    -- get to a versus round: coin, start, pick (P2 always Ken, by id), pick a super art
    -- vs the CPU: the arcade picks its fighter from the game's RNG, and a headless boot is identical every time, so
    -- MYSTIC_SPAR_CPU_DELAY (frames) holds the coin back to land the dice somewhere else: a different CPU opponent
    local delay = VS_CPU and tonumber(os.getenv("MYSTIC_SPAR_CPU_DELAY") or "") or 0
    if clock < delay then joypad.set(inp); return end
    local t = (clock - delay) % 90
    for i, pfx in ipairs({ "P1", "P2" }) do
      if pfx == "P2" or (SELFTEST and not VS_CPU) then
        local st = rb(SEL_STATE[i])
        if st == 2 or st == 4 then
          -- MYSTIC_P1_SA=2/3 (self-test): step the super-art cursor down before confirming
          local sa = (i == 1 and st == 4) and tonumber(os.getenv("MYSTIC_P1_SA") or "") or 1
          local ready = true
          if sa > 1 then
            SA_PICK = SA_PICK or { downs = 0, last = clock }      -- the menu ignores a press made as it opens
            ready = false
            if SA_PICK.downs < sa - 1 then
              if clock - SA_PICK.last >= 20 then inp[pfx .. " Down"] = true; SA_PICK.downs = SA_PICK.downs + 1; SA_PICK.last = clock end
            elseif clock - SA_PICK.last >= 20 then ready = true end
          end
          if ready and t == 30 + i * 10 then inp[pfx .. " Weak Punch"] = true end
        elseif t == 5 + i * 5 then inp[pfx .. " Coin"] = true
        elseif t == 50 + i * 5 then inp[pfx .. " Start"] = true end
      end
    end
    if rb(SEL_STATE[2]) >= 3 and rb(SEL_STATE[2]) <= 5 and rb(SEL_ID[2]) ~= KEN then
      memory.writebyte(SEL_ID[2], KEN)
    end
    local p1c = SELFTEST and tonumber(os.getenv("MYSTIC_P1_CHARA") or "")   -- self-test only: e.g. 11 for a Ken mirror
    if p1c and rb(SEL_STATE[1]) >= 3 and rb(SEL_STATE[1]) <= 5 and rb(SEL_ID[1]) ~= p1c then
      memory.writebyte(SEL_ID[1], p1c)
    end
    joypad.set(inp)
    return
  end

  local frame = memory.readdword(0x02007F00)
  poll_plan(frame)
  if score.ken == nil then
    score.ken = rw(P2 + 0x3C0)
    score.matches = score.matches + 1
    event(frame, "match_start_p2_chara_" .. score.ken .. "_p1_chara_" .. rw(P1 + 0x3C0))
  end
  if not ROUNDS then refill() end
  keep_score(frame)
  if prof and frame % 600 == 0 then save_profile(nil) end   -- endless mode has no round ends: save every 10 s

  eyes.push(frame, perception.read_player(read, P2), perception.read_player(read, P1))
  local seen = eyes.get()
  if regular then                                   -- the regular sees from P1's side, just as late
    reg_eyes.push(frame, perception.read_player(read, P1), perception.read_player(read, P2))
    local rs = reg_eyes.get()
    reg_intent = nil
    if rs then
      local ok, it = pcall(regular.step, rs)
      if ok then reg_intent = { it or {}, rs.me.facing == 1 } else print("regular brain error: " .. tostring(it)) end
      if ok and log and regular.decisions ~= reg_decisions then      -- the regular's choices, to audit its style
        reg_decisions = regular.decisions
        log:write(string.format('{"t":%d,"p1_decision":{"routine":%s,"why":%s}}\n', frame, q(regular.current), q(regular.why)))
      end
    end
  end
  last_seen = seen
  if seen then
    brain.last_choice = nil
    local ok, intent = pcall(brain.step, seen)
    if brain.last_choice then
      event(frame, "choice_" .. brain.last_choice .. "_read_" .. arm())
      local kind, opt = tostring(brain.last_choice):match("^([%w_]+):?(.*)$")
      local gp = game_picks[kind]
      opt = (opt ~= "" and opt) or brain.current
      if gp and opt then gp[opt] = (gp[opt] or 0) + 1 end
    end
    if ok and brain.decisions ~= last_decisions and type(brain.current) == "string" and brain.current:find("^punish:") then
      game_punish = game_punish + 1
    end
    if ok and brain.decisions ~= last_decisions then log_decision(frame, seen) end
  if ok and log and brain.results_n and brain.results_n ~= last_results_n then   -- a trial was scored
    last_results_n = brain.results_n
    local lr = brain.last_result
    log:write(string.format('{"t":%d,"outcome":{"kind":%s,"option":%s,"score":%d,"learned":%.2f,"learn_on":%s,"plan":%d,"corner":%s,"resp":%s}}\n',
      frame, q(lr.kind), q(lr.opt), lr.score, brain.learned(lr.kind, lr.opt) or 0, tostring(brain.learn == true),
      (brain.plan_on and brain.plan and brain.plan.id) or 0, q(lr.corner or "mid"), q(lr.resp or "")))
  end
  if ok and log and brain.last_label and brain.last_label ~= last_label_logged then   -- an answer seen after its trial settled
    last_label_logged = brain.last_label
    local lb = brain.last_label
    log:write(string.format('{"t":%d,"label":{"kind":%s,"resp":%s,"option":%s,"score":%d}}\n', frame, q(lb.kind), q(lb.resp), q(lb.opt), lb.score))
  end
  if ok and log and type(brain.reads) == "table" then                -- every change to the read, so footage and log agree exactly
    local r = brain.reads
    local sig = tl(r.after_block, { "attack", "throw", "jump", "nothing", "back" }) .. tl(r.wakeup, { "attack", "throw", "jump", "nothing" })
    if sig ~= last_read_sig then
      last_read_sig = sig
      log:write(string.format('{"t":%d,"read":{"after_block":%s,"wakeup":%s}}\n', frame,
        tl(r.after_block, { "attack", "throw", "jump", "nothing", "back" }), tl(r.wakeup, { "attack", "throw", "jump", "nothing" })))
    end
  end
  if ok and log and brain.last_move and brain.last_move ~= last_move_logged then  -- each move the eyes named
    last_move_logged = brain.last_move
    log:write(string.format('{"t":%d,"seen_move":{"sit":%s,"move":%s,"seen_frame":%d}}\n', frame,
      q(brain.last_move.sit), q(brain.last_move.move), brain.last_move.frame))
  end
    if not ok then print("spar brain error: " .. tostring(intent)); event(frame, "brain_error"); intent = {} end
    intent = intent or {}
    local right = seen.me.facing == 1
    if intent.fwd then inp[right and "P2 Right" or "P2 Left"] = true end
    if intent.back then inp[right and "P2 Left" or "P2 Right"] = true end
    if intent.up then inp["P2 Up"] = true end
    if intent.down then inp["P2 Down"] = true end
    for b, name in pairs(BUTTON) do if intent[b] then inp["P2 " .. name] = true end end
  end
  if REPLAY then
    replay_i = replay_i % #REPLAY + 1
    local dir, btn = REPLAY[replay_i][1], REPLAY[replay_i][2]
    if dir == 1 or dir == 4 or dir == 7 then inp["P1 Left"] = true end
    if dir == 3 or dir == 6 or dir == 9 then inp["P1 Right"] = true end
    if dir >= 7 then inp["P1 Up"] = true end
    if dir <= 3 then inp["P1 Down"] = true end
    local names = { "Weak Punch", "Medium Punch", "Strong Punch", "Weak Kick", "Medium Kick", "Strong Kick" }
    for i, n in ipairs(names) do if math.floor(btn / 2 ^ (i - 1)) % 2 == 1 then inp["P1 " .. n] = true end end
  elseif regular then
    if reg_intent then regular_inputs(inp, reg_intent[1], reg_intent[2]) end
  elseif dummy then
    dummy(inp)
    if DUMMIES.switches ~= last_switches then        -- the switcher changed habits: mark it for the analysis
      last_switches = DUMMIES.switches
      event(frame, "dummy_switch_" .. last_switches .. "_to_" .. tostring(DUMMIES.phase))
    end
  elseif SELFTEST and not VS_CPU then scrub(inp) end
  joypad.set(inp)
end

local function draw()
  gui.text(8, 30, string.format("SPAR  you hit it %d   it hit you %d (%d anti-airs on %d jumps)   reaction %df  level %.1f",
    score.you_hit, score.it_hit, score.anti_airs, score.your_jumps, REACTION, brain.level))
  if brain.sensei then
    gui.text(8, 206, clock < sensei_until and sensei_msg or brain.sensei_status(), clock < sensei_until and 0xFFFF40FF or 0xFFFFFFFF)
  end
  if os.getenv("MYSTIC_OVERLAY") ~= "off" then
    overlay.draw(brain, last_seen, rws, REACTION, games, SET_FT)   -- play (default), full or light
  elseif last_event ~= "" then gui.text(8, 40, last_event) end
  if os.getenv("MYSTIC_REC") == "1" then
    -- recording sync: the game frame number as 16 black/white 4x4 blocks along the top-left edge. tools/reel.py reads
    -- it back from each video frame, so every frame of footage maps to an exact log line; the cut crops it away.
    local f = memory.readdword(0x02007F00)
    for i = 0, 15 do
      local on = math.floor(f / 2 ^ i) % 2 == 1
      gui.box(i * 4, 0, i * 4 + 3, 3, on and 0xFFFFFFFF or 0x000000FF, on and 0xFFFFFFFF or 0x000000FF)
    end
  end
  if score.ken and score.ken ~= KEN then gui.text(8, 50, "P2 isn't Ken (chara " .. score.ken .. "): the brain plays Ken's moves") end
  -- the play overlay shows the plan in its strip; the bottom line is for the others
  if brain.plan_on and brain.plan and brain.plan.line and overlay.MODE ~= "play" then
    gui.text(8, 210, "plan: " .. brain.plan.line, 0x80FFFFFF)
  end
  if card and not set_over and clock - card.at < 360 then        -- the between-games card, 6 s
    local n = #card.lines
    gui.box(40, 70, 344, 78 + n * 11, 0x000000D8, 0xFF5A44FF)
    gui.text(48, 74, card.lines[1], 0xFF5A44FF)
    for i = 2, n do gui.text(48, 74 + (i - 1) * 11, card.lines[i], 0xEFEAE0FF) end
  end
  if set_over then
    gui.box(70, 80, 314, 150, 0x000000D0, 0xFFFFFFFF)
    gui.text(150, 92, "SET OVER", 0xFFFF40FF)
    gui.text(100, 108, string.format("%s  -  you %d, bot %d", set_over.winner == "you" and "you win the set" or "the bot takes the set",
      games.you, games.bot))
    gui.text(100, 126, string.format("back to the launcher in %d s", math.max(0, math.ceil((300 - (clock - set_over.at)) / 60))))
  end
end

emu.registerbefore(before)

-- Lab handoff (parallel roster runs): once a round has been live for 2 s, stop driving the game and run the lab in
-- this same instance. No external loader, so any number of instances can do this at once.
if env("MYSTIC_SPAR_THEN_LAB") then
  local live = 0
  while live < 120 do
    emu.frameadvance()
    if in_match() then live = live + 1 else live = 0 end
  end
  emu.registerbefore(function() end)
  event(emu.framecount and emu.framecount() or 0, "handoff_to_lab")
  -- not dofile: it is a C function, and the lab's emu.frameadvance cannot yield through it
  local lab = assert(loadfile(DIR .. "lab.lua"))
  lab()
end
gui.register(draw)
print(string.format("mystic-eyes spar loaded: Ken on P2, reaction %d, level %.1f%s", REACTION, brain.level,
  SELFTEST and ", SELF-TEST (P1 scripted)" or ""))
