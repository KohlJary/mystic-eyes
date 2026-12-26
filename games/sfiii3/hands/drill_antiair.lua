-- Anti-air drill dummy (loaded by perception.load_hands: no memory, no controller, only `seen`).
--
-- It walks to jump range and jumps in at random moments, sometimes feinting (walks in, or jumps straight
-- up) so the jump can't be timed off a rhythm. Same-looking routines each time: the point is to learn to
-- see the jump and answer it. Intents are relative to facing: fwd/back, up/down, and button names.

local H = {}

local RANGE_MIN, RANGE_MAX = 90, 170    -- distance (game units) where a forward jump reaches
local routine, step, left = nil, 0, 0
local rng = 12345

local function rand(n)                   -- small LCG so no os/math.random seeding is needed
  rng = (rng * 1103515245 + 12345) % 2147483648
  return rng % n
end

local ROUTINES = {
  jump_in    = { { 5, { up = true, fwd = true } }, { 36, {} } },   -- held through the prejump: the game reads the direction as it leaves the ground
  jump_up    = { { 5, { up = true } }, { 36, {} } },
  walk_in    = { { 18, { fwd = true } }, { 10, { back = true } } },
  walk_back  = { { 12, { back = true } } },
  walk_up    = { { 8, { fwd = true } } },
  wait       = { { 10, {} } },
}

local function start(name)
  routine, step, left = ROUTINES[name], 1, ROUTINES[name][1][1]
  H.current = name
end

-- seen -> intent (table of relative inputs). Called once per frame.
function H.step(seen)
  if routine then
    local intent = routine[step][2]
    left = left - 1
    if left <= 0 then
      step = step + 1
      if routine[step] then left = routine[step][1] else routine = nil end
    end
    return intent
  end
  local me = seen.me
  if me.airborne or me.down then return {} end
  local d = seen.distance
  if d > RANGE_MAX then start("walk_up")
  elseif d < RANGE_MIN then start("walk_back")
  else
    local r = rand(100)
    if r < 45 then start("jump_in")
    elseif r < 60 then start("jump_up")
    elseif r < 75 then start("walk_in")
    else start("wait") end
  end
  return {}
end

return H
