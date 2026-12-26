-- Scripted P1 dummies for testing the sparring partner (bet #249). Test fixtures, not players: they read game
-- memory directly and react instantly. All share one neutral game; each adds one strong habit.
--   masher  : attacks again right after its string is blocked
--   jumper  : jumps in often from mid range
--   wakeup  : mashes buttons when it gets up
--   turtle  : (held out) blocks a lot, does nothing after its blocked strings, holds block on wakeup
--   cornered: plays two people. Midscreen it sits in block after its blocked strings and on wakeup (a turtle);
--             with its back to the wall it panics: mashes after its blocked strings and on wakeup. A read that
--             pools the two sees a muddle; one split by corner sees two clean habits.
--   switcher: changes its after-block habit when it gets punished for it. Starts by mashing after its blocked
--             strings; after being hit 3 times in that window it switches to sitting in block there; after 3
--             punishes for that (thrown, opened up) it switches back. M.phase / M.switches expose it for the log.
-- Usage: local D = dofile(".../dummies.lua"); local dummy = D.new("masher"); dummy(inp) each frame.

local M = {}
local P1, P2 = 0x02068C6C, 0x02069104
local rb, rw, rws, rbs = memory.readbyte, memory.readword, memory.readwordsigned, memory.readbytesigned

M.phase, M.switches = nil, 0
local PUNISHES_TO_SWITCH = 3

function M.new(habit, seed)
  if habit == "switcher" then M.phase, M.switches = "mash", 0 end
  local punished, last_hits1, since_block = 0, nil, 999
  local rng = seed or tonumber(os.getenv("MYSTIC_SPAR_SEED") or "") or 4242   -- the dummy rolls from the same seed
  local function rand(n)   -- high bits: the low bits of an LCG are correlated roll to roll
    rng = (rng * 1103515245 + 12345) % 2147483648
    return math.floor(rng / 2147483648 * n)
  end
  local plan, left, age = {}, 0, 0
  local last_blk2, after_block, was_down, wake_t, last_y = 0, 0, false, 0, 0

  local function set(p, n) plan, left, age = p, n, 0 end

  return function(inp)
    local right = rbs(P1 + 0x0A) == 1
    local d = math.abs(rws(P1 + 0x64) - rws(P2 + 0x64))
    local down = rb(P1 + 0x20E) == 0x26
    local p2_attacking = rb(P2 + 0x428) ~= 0
    local blk2 = rb(P2 + 0x3D3)

    -- habit triggers
    if blk2 ~= 0 and last_blk2 == 0 then after_block = 30; since_block = 0 end   -- my attack just got blocked
    since_block = since_block + 1
    last_blk2 = blk2
    if after_block > 0 then after_block = after_block - 1 end
    if down then was_down = true end
    if was_down and not down then was_down = false; wake_t = 25 end   -- I just got up
    if wake_t > 0 then wake_t = wake_t - 1 end

    -- switcher: count punishes inside the after-block window; enough of them and the habit flips
    local hits1 = rw(P1 + 0x33E)
    -- the punish lands late: the bot sees the block 15 frames after it happens, then its answer needs startup
    if habit == "switcher" and last_hits1 and hits1 > last_hits1 and since_block < 90 then
      punished = punished + 1
      if punished >= PUNISHES_TO_SWITCH then
        punished = 0
        M.phase = (M.phase == "mash") and "sit" or "mash"
        M.switches = M.switches + 1
      end
    end
    last_hits1 = hits1

    local x1, x2 = rws(P1 + 0x64), rws(P2 + 0x64)
    local my_back_to_wall = (x1 < 107 + 90 and x2 > x1) or (x1 > 924 - 90 and x2 < x1)
    local habit_plan = nil
    if habit == "masher" and after_block > 0 and after_block < 26 then
      habit_plan = { btn = (after_block % 6 < 3) and "Weak Punch" or "Medium Punch", mash = true }
    elseif habit == "wakeup" and wake_t > 0 then
      habit_plan = { down = true, btn = "Weak Punch", mash = true }
    elseif habit == "switcher" and after_block > 0 and after_block < 26 then
      habit_plan = (M.phase == "mash") and { btn = (after_block % 6 < 3) and "Weak Punch" or "Medium Punch", mash = true }
                   or { back = true, down = true }
    elseif habit == "cornered" and my_back_to_wall and after_block > 0 and after_block < 26 then
      habit_plan = { btn = (after_block % 6 < 3) and "Weak Punch" or "Medium Punch", mash = true }
    elseif habit == "cornered" and my_back_to_wall and wake_t > 0 then
      habit_plan = { down = true, btn = "Weak Punch", mash = true }
    elseif habit == "cornered" and (wake_t > 0 or after_block > 0) then
      habit_plan = { back = true, down = true }
    elseif habit == "turtle" and (wake_t > 0 or after_block > 0) then
      habit_plan = { back = true, down = true }
    end

    if habit_plan then
      plan, left, age = habit_plan, 1, (age + 1)
    elseif left <= 0 then
      local r = rand(100)
      local jump_bias = (habit == "jumper" and d > 110 and d < 210) and 40 or 0
      local block_bias = habit == "turtle" and 30 or 0
      if r < jump_bias then set({ up = true, fwd = true, late = "Strong Kick" }, 45)
      elseif p2_attacking and d < 150 and rand(100) < 40 + block_bias then set({ back = true, down = true }, 18)
      elseif d > 170 then set({ fwd = true }, 16)
      elseif d > 105 then
        local q = rand(100)
        if q < 30 then set({ down = true, btn = "Medium Kick" }, 26)
        elseif q < 45 + block_bias then set({ back = true, down = true }, 20)
        elseif q < 70 then set({ fwd = true }, 12)
        elseif q < 85 then set({ back = true }, 12)
        else set({ up = true, fwd = true, late = "Strong Kick" }, 45) end
      else
        local q = rand(100)
        if q < 25 then set({ btn = "Medium Punch" }, 18)
        elseif q < 45 then set({ down = true, btn = "Weak Kick" }, 14)
        elseif q < 55 then set({ fwd = true, throw = true }, 24)
        elseif q < 80 + block_bias then set({ back = true, down = true }, 20)
        else set({ back = true }, 14) end
      end
    end
    left = left - 1
    age = age + 1

    local p = plan
    if p.fwd and (not p.up or age < 3) then inp[right and "P1 Right" or "P1 Left"] = true end
    if p.back then inp[right and "P1 Left" or "P1 Right"] = true end
    if p.up and age < 3 then inp["P1 Up"] = true end
    if p.down then inp["P1 Down"] = true end
    if p.btn and (age == 1 or (p.mash and age % 3 == 1)) then inp["P1 " .. p.btn] = true end
    if p.throw and age == 1 then inp["P1 Weak Punch"] = true; inp["P1 Weak Kick"] = true end
    if p.late and age == 18 then inp["P1 " .. p.late] = true end
    last_y = rws(P1 + 0x68)
  end
end

return M
