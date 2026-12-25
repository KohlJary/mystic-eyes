-- Counterfactual audit: does the sparring brain really only know what happened REACTION frames ago?
-- usage (repo root): lua tools/audit_delay.lua <watcher.jsonl> [reaction=15] [stride=97] [brain=games/sfiii3/hands/spar_ken.lua] [actual]
-- `actual` (default = reaction) is the delay the eyes really get: set it lower to simulate a bot that claims
-- `reaction` frames of delay but cheats. The audit must FAIL then, or it isn't testing anything.
--
-- It replays a recorded match (open loop: the recording's P2 is the bot's seat, the brain's outputs don't feed back)
-- through the real perception delay line and the real brain, once as recorded. Then, for many decision frames T:
--   test:    scramble everything about the opponent in frames T-(reaction-1) .. T (what a human couldn't have seen
--            yet), rerun from frame 1 with a fresh brain, and require every output on frames 1..T to be identical.
--   control: scramble frames T-2*reaction .. T-reaction instead (old enough to be seen) and count how often an output
--            changes. If the control never changes anything, the test proves nothing.
package.path = "games/sfiii3/hands/?.lua;" .. package.path
local P = dofile("games/sfiii3/hands/perception.lua")
local path = assert(arg[1], "usage: lua tools/audit_delay.lua <watcher.jsonl> [reaction] [stride] [brain]")
local REACTION = tonumber(arg[2] or "15")
local STRIDE = tonumber(arg[3] or "97")
local BRAIN = (arg[4] and arg[4] ~= "") and arg[4] or "games/sfiii3/hands/spar_ken.lua"
local ACTUAL = tonumber(arg[5] or "") or REACTION

local function num(obj, k) return tonumber(obj:match('"' .. k .. '":(%-?%d+)')) end
local function player(obj)
  local y, posture = num(obj, "y"), num(obj, "posture")
  return { x = num(obj, "x"), y = y, facing = num(obj, "flip") == 1 and 1 or -1, anim = num(obj, "anim"),
           airborne = y > 0, down = posture == 0x26, crouching = posture == 0x20, life = num(obj, "life"),
           chara = num(obj, "chara"), attacking = num(obj, "atk") ~= 0 }
end
local frames = {}
for line in io.lines(path) do
  local t, p1, p2 = line:match('"t":(%d+)'), line:match('"p1":(%b{})'), line:match('"p2":(%b{})')
  if t and p1 and p2 then frames[#frames + 1] = { t = tonumber(t), me = player(p2), them = player(p1) } end
end
assert(#frames > 3 * REACTION, "too few frames")

local function key(intent)
  if not intent then return "-" end
  local ks = {}
  for k, v in pairs(intent) do if v then ks[#ks + 1] = k end end
  table.sort(ks)
  return table.concat(ks, "+")
end
local function copy(t) local c = {}; for k, v in pairs(t) do c[k] = v end; return c end
local seed = 12345
local function rnd(n) seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n end
local function scramble(p)        -- a different, still plausible, opponent
  local q = copy(p)
  q.x = p.x + (rnd(2) == 0 and -1 or 1) * (40 + rnd(120))
  q.y = rnd(3) == 0 and (20 + rnd(80)) or 0
  q.airborne = q.y > 0
  q.anim = rnd(60000)
  q.attacking = rnd(2) == 0
  q.crouching = rnd(3) == 0
  q.down = rnd(8) == 0
  q.life = math.max(0, p.life - rnd(40))
  return q
end

-- run frames 1..upto with opponent frames lo..hi replaced; returns the per-frame output keys
local function run(upto, lo, hi)
  local brain = P.load_hands(BRAIN)
  local eyes = P.new(ACTUAL)
  local out, leaks = {}, nil
  for i = 1, upto do
    local f = frames[i]
    local them = (lo and i >= lo and i <= hi) and scramble(f.them) or f.them
    eyes.push(f.t, f.me, them)
    local seen = eyes.get()
    if seen then
      local ok, why = P.check(seen)
      if not ok then leaks = why end
      out[i] = key(brain.step(seen))
    else
      out[i] = "-"
    end
  end
  return out, leaks
end

local base, leak = run(#frames)
assert(not leak, "seen carries a non-visible field: " .. tostring(leak))
local tests, test_fail, controls, control_changed = 0, 0, 0, 0
for T = 3 * REACTION, #frames, STRIDE do
  local o = run(T, T - (REACTION - 1), T)
  tests = tests + 1
  for i = 1, T do if o[i] ~= base[i] then test_fail = test_fail + 1; print("LEAK at T=" .. T .. " frame " .. i); break end end
  local c = run(math.min(#frames, T + REACTION), T - 2 * REACTION, T - REACTION)
  controls = controls + 1
  for i = 1, math.min(#frames, T + REACTION) do if c[i] ~= base[i] then control_changed = control_changed + 1; break end end
end
print(string.format("frames %d  claimed delay %d  actual delay %d  brain %s", #frames, REACTION, ACTUAL, BRAIN))
print(string.format("test:    %d decision points, the last %d frames scrambled each time: %d changed an output",
  tests, REACTION, test_fail))
print(string.format("control: %d decision points, older (visible) frames scrambled: %d changed an output (%.0f%%)",
  controls, control_changed, 100 * control_changed / controls))
local pass = test_fail == 0 and control_changed > 0
print(pass and "PASS: the brain's decisions never depend on the last " .. REACTION .. " frames, and do depend on older ones"
  or "FAIL")
os.exit(pass and 0 or 1)
