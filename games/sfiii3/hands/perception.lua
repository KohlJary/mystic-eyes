-- mystic-eyes perception: what the AI player is allowed to know, and when.
--
-- The hands (routines and brains) never touch game memory or the controller. They get a `seen` frame built
-- here from screen-visible facts only, delayed by a reaction time, and they return intents that the runner
-- turns into inputs. See PLAN.md, "What the AI player can see".

local M = {}

-- The only fields a `seen` player may carry. Everything here is on screen: where they are, which way they
-- face, what animation they're in, whether they're in the air, down or crouching, the life bar, and whether
-- they're visibly mid-attack (the attack animation, windup included: a human sees the windup).
-- Not here on purpose: inputs, frames until actionable, busy/recovery counters, hitboxes, input buffers.
M.VISIBLE = { x = true, y = true, facing = true, anim = true, airborne = true, down = true,
              crouching = true, life = true, chara = true, attacking = true }
M.VISIBLE_TOP = { me = true, them = true, distance = true, frame = true }

-- Read one player's visible facts from memory (`read` = { rb, rbs, rw, rws }) at struct `base`.
function M.read_player(read, base)
  local y = read.rws(base + 0x68)
  local posture = read.rb(base + 0x20E)
  return {
    x = read.rws(base + 0x64),
    y = y,
    facing = (read.rbs(base + 0x0A) == 1) and 1 or -1,  -- 1 faces right
    anim = read.rw(base + 0x202),
    airborne = y > 0,
    down = posture == 0x26,
    crouching = posture == 0x20,
    life = read.rb(base + 0x9F),
    chara = read.rw(base + 0x3C0),
    attacking = read.rb(base + 0x428) ~= 0,
  }
end

-- A delay line for the opponent: push the true visible frame each frame; get back the opponent as they were
-- `delay` frames ago, and yourself as you are now. A player knows their own body (where they stand, their life,
-- that they're getting up) without reacting to it; only what the other player does arrives late. Kohl,
-- 2026-12-25: reversals were 15 frames late when the brain watched itself on the same delay.
-- seen.frame is the opponent's (delayed) frame; distance is between you now and them as last seen.
function M.new(delay)
  local buf, n, me_now = {}, 0, nil
  local self = { delay = delay }
  function self.push(frame, me, them)
    n = n + 1
    buf[n] = { frame = frame, them = them }
    buf[n - delay - 2] = nil
    me_now = me
  end
  function self.get()
    local b = buf[n - delay]  -- nil until `delay` frames have passed
    if not b then return nil end
    return { frame = b.frame, me = me_now, them = b.them, distance = math.abs(me_now.x - b.them.x) }
  end
  return self
end

-- For tests: true if `seen` carries only allowed fields.
function M.check(seen)
  for k, v in pairs(seen) do
    if not M.VISIBLE_TOP[k] then return false, "top-level field " .. k end
    if type(v) == "table" then
      for f in pairs(v) do
        if not M.VISIBLE[f] then return false, k .. "." .. f end
      end
    end
  end
  return true
end

-- Load a hands module in an environment with no memory, joypad, emu, gui, io or os: it can only think.
function M.load_hands(path)
  local env = { math = math, string = string, table = table, pairs = pairs, ipairs = ipairs,
                type = type, tostring = tostring, tonumber = tonumber, print = print, select = select,
                unpack = unpack or table.unpack, error = error, assert = assert, pcall = pcall }
  local chunk, err
  if setfenv then                       -- Lua 5.1 (FBNeo)
    chunk, err = loadfile(path)
    if chunk then setfenv(chunk, env) end
  else                                  -- Lua 5.2+ (tests)
    chunk, err = loadfile(path, "t", env)
  end
  if not chunk then error(err) end
  return chunk()
end

return M
