-- Run: lua tests/lua/test_perception.lua  (from the repo root)
package.path = "games/sfiii3/hands/?.lua;" .. package.path
local P = dofile("games/sfiii3/hands/perception.lua")
local fails = 0
local function ok(c, msg) if not c then fails = fails + 1; print("FAIL " .. msg) end end

-- fake memory: every read returns a fixed value
local read = { rb = function() return 0 end, rbs = function() return 1 end,
               rw = function() return 7 end, rws = function(a) return 40 end }
local me, them = P.read_player(read, 0x100), P.read_player(read, 0x200)

-- 1. seen carries only the visible list
local eyes = P.new(3)
for f = 1, 5 do eyes.push(f, me, them) end
local seen = eyes.get()
ok(seen ~= nil, "seen exists after delay")
ok(P.check(seen), "seen has only visible fields")
-- 2. the delay holds: after 5 pushes with delay 3, seen is frame 2
ok(seen.frame == 2, "seen is `delay` frames old (got " .. tostring(seen and seen.frame) .. ")")
-- 2b. you see yourself now, the opponent `delay` frames late
local eyes2 = P.new(3)
for f = 1, 5 do eyes2.push(f, { x = f * 10 }, { x = 100 + f }) end
local s2 = eyes2.get()
ok(s2.me.x == 50, "me is current (got " .. tostring(s2.me.x) .. ")")
ok(s2.them.x == 102, "them is 3 frames late (got " .. tostring(s2.them.x) .. ")")
ok(s2.distance == 52, "distance: me now vs them as seen (got " .. tostring(s2.distance) .. ")")
-- 3. a smuggled field is caught
local bad = { me = { x = 1, inputs = 5 }, them = {}, distance = 0, frame = 1 }
ok(not P.check(bad), "check rejects a non-visible field")
-- 4. the hands can't reach memory, the controller, files or the clock
local probe = os.tmpname()
local f = io.open(probe, "w")
f:write("return { memory = memory, joypad = joypad, emu = emu, gui = gui, io = io, os = os, dofile = dofile, " ..
        "loadfile = loadfile, require = require, debug = debug }\n")
f:close()
local env = P.load_hands(probe)
os.remove(probe)
for k, v in pairs({ "memory", "joypad", "emu", "gui", "io", "os", "dofile", "loadfile", "require", "debug" }) do
  ok(env[v] == nil, "hands can't see " .. v)
end
-- 5. the real drill dummy loads in that box and answers a seen frame
local dummy = P.load_hands("games/sfiii3/hands/drill_antiair.lua")
local intent = dummy.step({ me = { x = 0, airborne = false, down = false, facing = 1 }, them = { x = 120 },
                           distance = 120, frame = 1 })
ok(type(intent) == "table", "dummy returns an intent table")

-- the sparring brain: with a profile it still only sees `seen`, and it swaps in the profile's routines
do
  local b = P.load_hands("games/sfiii3/hands/spar_ken.lua")
  b.set_profile({ poke = { btn = "MP", down = true, total = 22 }, aa = { btn = "MP", down = false, total = 19 },
                  sweep = { btn = "HK", down = true, total = 42 }, scale = 1.31 })
  local pressed = {}
  for f = 1, 4000 do
    local i = b.step({ frame = f, distance = 140, me = { x = 400, y = 0, facing = -1, anim = 0, airborne = false,
      down = false, crouching = false, life = 160, chara = 1, attacking = false }, them = { x = 260, y = 0, facing = 1,
      anim = 0, airborne = false, down = false, crouching = false, life = 160, chara = 1, attacking = false } }) or {}
    for k in pairs(i) do pressed[k] = true end
  end
  ok(pressed.mp, "profile poke (cr.MP) never pressed")
  print("spar brain with a profile: ok")
end

print(fails == 0 and "perception: all checks pass" or (fails .. " failures"))
os.exit(fails == 0 and 0 or 1)
