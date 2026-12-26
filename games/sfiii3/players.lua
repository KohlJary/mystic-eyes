-- Player profiles: what the bot has learned about one consenting person, carried between sets.
--
-- One file per player, outside the repo (MYSTIC_PLAYERS_DIR; the launcher points it at
-- ~/.local/share/mystic-eyes/players). Only players who said yes get a file: no MYSTIC_PLAYER, no profile, and the
-- set's read is thrown away at the end. `mystic forget <name>` deletes the file.
--
-- What it holds: the read (habit tallies per situation), the what-works scores against this person, and a short
-- history of sets with their log names. Between sets everything fades by CARRY, so an old habit has to keep
-- showing up to stay believed, and a habit the player fixed stops steering the bot.
--
-- Stored as a Lua table literal, loaded with an empty environment (data only: no functions run).

local M = {}
M.VERSION = 1
M.CARRY = 0.7          -- between sets: a habit seen 10 times last set counts as 7 at the start of this one

local function ser(v, ind)
  ind = ind or ""
  local t = type(v)
  if t == "number" then
    if v == math.floor(v) and math.abs(v) < 1e15 then return string.format("%d", v) end
    return string.format("%.4f", v)
  elseif t == "string" then return string.format("%q", v)
  elseif t == "boolean" then return tostring(v)
  elseif t == "table" then
    local keys = {}
    for k in pairs(v) do keys[#keys + 1] = k end
    table.sort(keys, function(a, b)
      if type(a) == type(b) then return a < b end
      return type(a) == "number"
    end)
    local parts, nxt = {}, ind .. "  "
    for _, k in ipairs(keys) do
      local key = type(k) == "number" and ("[" .. k .. "]") or
                  (k:match("^[%a_][%w_]*$") and k or ("[" .. string.format("%q", k) .. "]"))
      parts[#parts + 1] = nxt .. key .. " = " .. ser(v[k], nxt)
    end
    if #parts == 0 then return "{}" end
    return "{\n" .. table.concat(parts, ",\n") .. "\n" .. ind .. "}"
  end
  error("can't store a " .. t)
end
M.serialize = ser

-- a player id becomes a file name: letters, digits, dash and underscore only
function M.safe_id(id)
  if type(id) ~= "string" then return nil end
  local s = id:lower():gsub("[^%w%-_]", "_")
  if s == "" or #s > 64 then return nil end
  return s
end

function M.path(dir, id)
  local sid = M.safe_id(id)
  if not (dir and sid) then return nil end
  local sep = dir:find("\\", 1, true) and "\\" or "/"
  return dir .. (dir:sub(-1) == sep and "" or sep) .. sid .. ".lua"
end

function M.blank(id)
  return { version = M.VERSION, player = id, sets = 0,
           reads = { after_block = { attack = 0, throw = 0, jump = 0, nothing = 0, back = 0 },
                     wakeup = { attack = 0, throw = 0, jump = 0, nothing = 0 }, jumps = 0, neutral = 0 },
           results = { after_block = {}, wakeup = {} },
           history = {} }
end

-- read a profile file; a missing or unreadable file gives a blank profile (and says why)
function M.load(dir, id)
  local p = M.path(dir, id)
  if not p then return nil, "no player id or directory" end
  local f = io.open(p, "r")
  if not f then return M.blank(id), "new player" end
  local src = f:read("*a")
  f:close()
  local chunk
  if setfenv then                                    -- Lua 5.1 (FBNeo): compile, then empty the environment
    chunk = loadstring(src, "profile")
    if chunk then setfenv(chunk, {}) end
  else                                               -- 5.2+: the environment is given at load time
    chunk = load(src, "profile", "t", {})
  end
  if not chunk then return M.blank(id), "unreadable profile; starting fresh" end
  local ok, t = pcall(chunk)
  if not ok or type(t) ~= "table" or t.version ~= M.VERSION then return M.blank(id), "unreadable profile; starting fresh" end
  return t, "loaded"
end

function M.save(dir, prof)
  local p = M.path(dir, prof.player)
  if not p then return false end
  local f = io.open(p .. ".tmp", "w")
  if not f then return false end
  f:write("-- mystic-eyes player profile (data only). Delete this file, or run `mystic forget`, to be forgotten.\n")
  f:write("return " .. ser(prof) .. "\n")
  f:close()
  os.remove(p)
  return os.rename(p .. ".tmp", p)
end

-- copy values in place: the brain holds references to its own tables
local function copy_into(dst, src, scale)
  for k, v in pairs(src or {}) do
    if type(v) == "number" then dst[k] = v * scale
    elseif type(v) == "table" then
      dst[k] = dst[k] or {}
      copy_into(dst[k], v, scale)
    end
  end
end

-- start of a set: the brain starts warm from what it knew, faded by CARRY
function M.warm(brain, prof)
  if brain.reads then copy_into(brain.reads, prof.reads, M.CARRY) end
  if brain.results then copy_into(brain.results, prof.results, M.CARRY) end
  if brain.measured then copy_into(brain.measured, prof.measured, M.CARRY) end   -- what beats this person, measured
end

-- keep what the brain knows now (safe to call after every round: the emulator can be closed at any moment)
function M.capture(prof, brain)
  prof.reads = M.blank(prof.player).reads
  copy_into(prof.reads, brain.reads, 1)
  prof.results = { after_block = {}, wakeup = {} }
  copy_into(prof.results, brain.results, 1)
  prof.measured = {}
  copy_into(prof.measured, brain.measured, 1)
end

-- end of a set: keep what the brain knows now, and a line of history
function M.absorb(prof, brain, entry)
  M.capture(prof, brain)
  prof.sets = (prof.sets or 0) + 1
  prof.history = prof.history or {}
  if entry then
    table.insert(prof.history, entry)
    while #prof.history > 50 do table.remove(prof.history, 1) end
  end
  return prof
end

return M
