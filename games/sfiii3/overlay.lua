-- The readout: what the bot is picking, and what it has read on you, drawn over the game.
-- overlay.draw(brain, seen, rb_word) each frame from gui.register. Density from MYSTIC_OVERLAY: full (default), light, off.
-- Everything shown comes from the brain's own state (its options, its reason, its tallies) and from `seen`, the
-- delayed frame it actually decided on. Nothing here feeds back into the brain.
local M = {}
local MODE = os.getenv("MYSTIC_OVERLAY") or "full"
if MODE == "" then MODE = "full" end

local NAME = { crmk = "cr.MK", crmk_fb = "cr.MK > fireball", stmk = "st.MK", crmp = "cr.MP", clmp = "cl.MP",
  sweep = "sweep", chain_low = "low chain", throw = "throw", shoryu = "Dragon Punch", bait_dp = "bait, then DP",
  crhp = "cr.HP anti-air", guard = "guard", block_low = "block low", block_high = "block high", walk_in = "walk in",
  walk_out = "back off", dash_in = "dash in", hadoken = "fireball", jump_in = "jump in", neutral_jmk = "neutral j.MK",
  wait = "wait" }
-- the bot's character's own moves (Kohl: Alex showed "cr.MK > fireball", a Ken combo): a profile renames the options
local prof = nil
local function nm(k)
  local p = prof
  if p then
    local poke = p.poke and p.poke.name
    if k == "crmk" and poke then return poke end
    if k == "crmk_fb" and poke then return p.fireball and (poke .. " > " .. p.fireball) or poke end
    if k == "sweep" and p.sweep then return p.sweep.name end
    if k == "crhp" and p.aa then return p.aa.name end
    if k == "hadoken" and p.fireball then return p.fireball end
    if k == "shoryu" then return p.dp or (p.aa and p.aa.name) or NAME[k] end
    if k == "bait_dp" then return "bait, then " .. (p.dp or (p.aa and p.aa.name) or "reversal") end
    if k == "grab" and p.grab then return "grab " .. p.grab end
  end
  return NAME[k] or tostring(k)
end

local RED, BLUE, WHITE, DIM = 0xFF5A44FF, 0x6F9BE0FF, 0xEFEAE0FF, 0x9AA0B8FF
local PANEL, EDGE = 0x0B0F22A8, 0x2B3358FF

local function wrap(s, n)
  local out, line = {}, ""
  for w in tostring(s):gmatch("%S+") do
    if #line + #w + 1 > n and line ~= "" then out[#out + 1] = line; line = w
    else line = (line == "" and w) or (line .. " " .. w) end
  end
  if line ~= "" then out[#out + 1] = line end
  return out
end

local function bar(x, y, w, frac, color)
  gui.box(x, y, x + w, y + 3, 0x232A48FF, 0x232A48FF)
  if frac > 0 then gui.box(x, y, x + math.max(1, math.floor(w * frac)), y + 3, color, color) end
end

-- tally rows: label, share bar, percent
-- state: "active" (the brain just used this tally: red title, outline), "idle" (dimmed), or nil (normal)
local function tally(x, y, title, t, order, state)
  local total = 0
  for _, k in ipairs(order) do total = total + (t[k] or 0) end
  local y0 = y
  local ink = state == "idle" and DIM or WHITE
  gui.text(x, y, (state == "active" and "> " or "") .. title, state == "active" and RED or ink)
  y = y + 8
  for _, k in ipairs(order) do
    local f = total > 0 and (t[k] or 0) / total or 0
    gui.text(x + 2, y, k, DIM)
    bar(x + 38, y + 2, 60, f, state == "idle" and 0x8A3A30FF or RED)
    gui.text(x + 102, y, total > 0 and string.format("%d%%", math.floor(f * 100 + 0.5)) or "-", ink)
    y = y + 8
  end
  if state == "active" then gui.box(x - 2, y0 - 2, x + 126, y - 1, 0x00000000, RED) end
  return y
end

-- which tally the brain is using: set when a read-driven decision starts, held ~1 s so a viewer can catch it
local USING_HOLD = 60
local using, using_left, seen_decisions = nil, 0, nil

-- game coordinates -> screen pixels (3S camera; checked on screenshots)
local CAM_X, CAM_Y, GROUND = 0x02026CB0, 0x02026CB4, 23
function M.ghost(seen, rws)
  if not seen or not rws then return end
  local sw, sh = emu.screenwidth and emu.screenwidth() or 384, emu.screenheight and emu.screenheight() or 224
  local cx, cy = rws(CAM_X), rws(CAM_Y)
  local px = seen.them.x - cx + sw / 2
  local py = sh - (seen.them.y - cy) - GROUND
  gui.box(px - 18, py - 92, px + 18, py, 0x6F9BE030, BLUE)
  gui.text(px - 26, py - 101, "you, 15f ago", BLUE)
end

function M.draw(brain, seen, rws, reaction)
  prof = brain.profile
  if MODE == "off" then return end
  local why = brain.why or ""
  if MODE == "light" then
    gui.box(4, 206, 380, 218, PANEL, EDGE)
    gui.text(8, 209, nm(brain.current) .. ": " .. why, WHITE)
    return
  end
  M.ghost(seen, rws)
  -- right: what I'm picking
  local x, y = 238, 44
  local lines = wrap(why, 34)
  local nopt = 0
  if brain.options then for _, e in ipairs(brain.options) do if e[2] > 0 then nopt = nopt + 1 end end end
  gui.box(x - 4, y - 4, 380, y + 19 + 8 * #lines + (nopt > 0 and 2 + 8 * math.min(5, nopt) or 0) + 2, PANEL, EDGE)
  gui.text(x, y, "WHAT I'M PICKING", RED)
  if brain.learn then gui.text(x + 84, y, "+ what works", BLUE) end
  y = y + 10
  gui.text(x, y, nm(brain.current), WHITE)
  y = y + 9
  for _, l in ipairs(lines) do gui.text(x, y, l, DIM); y = y + 8 end
  local opts = brain.options
  if opts then
    local list, total = {}, 0
    for _, e in ipairs(opts) do if e[2] > 0 then list[#list + 1] = e; total = total + e[2] end end
    table.sort(list, function(a, b) return a[2] > b[2] end)
    y = y + 2
    -- which situation these odds are for, so each option can show what it has learned there (+ pays, - loses)
    local kind = brain.last_choice and brain.last_choice:match("^(%w+_?%w*):")
    for i = 1, math.min(5, #list) do
      local e, chosen = list[i], list[i][1] == brain.current
      gui.text(x + 2, y, nm(e[1]), chosen and WHITE or DIM)
      bar(x + 64, y + 2, 38, e[2] / total, chosen and RED or BLUE)
      gui.text(x + 105, y, string.format("%d%%", math.floor(100 * e[2] / total + 0.5)), chosen and WHITE or DIM)
      local m = kind and brain.learned and brain.learned(kind, e[1])
      if m then
        local txt = string.format("%+.1f", m):gsub("0%.", ".")
        gui.text(x + 124, y, txt, brain.learn and WHITE or DIM)
      end
      y = y + 8
    end
  end
  -- left: my read on you
  x, y = 8, 44
  gui.box(x - 4, y - 4, 140, y + (brain.adaptive and 126 or 22), PANEL, EDGE)
  gui.text(x, y, "MY READ ON YOU", RED)
  y = y + 10
  if not brain.adaptive then
    gui.text(x, y, "read is off:", WHITE)
    gui.text(x, y + 8, "playing fixed habits", DIM)
    return
  end
  if brain.decisions ~= seen_decisions then
    seen_decisions = brain.decisions
    local why = brain.why or ""
    local now = (why:find("^your string ended") and "after_block") or (why:find("^you're getting up") and "wakeup") or nil
    if now then using, using_left = now, USING_HOLD end
  end
  if using_left > 0 then using_left = using_left - 1 else using = nil end
  local function st(k) return using and (using == k and "active" or "idle") or nil end
  local r = brain.reads or {}
  -- which move it expects you to throw there (the named moves it has seen, recent ones counting most)
  local function expect(sit)
    local t, best, bv, tot = (r.moves or {})[sit] or {}, nil, 0, 0
    for k, v in pairs(t) do
      if k ~= "?" then tot = tot + v; if v > bv then best, bv = k, v end end
    end
    if best and tot > 0 then
      gui.text(x + 2, y, string.format("expect %s (%d%%)", best, math.floor(100 * bv / tot + 0.5)), BLUE)
    else gui.text(x + 2, y, "expect: still learning", DIM) end
    y = y + 8
  end
  y = tally(x, y, "after your blocked string", r.after_block or {}, { "attack", "throw", "jump", "nothing", "back" }, st("after_block"))
  expect("after_block")
  y = tally(x, y + 1, "when you get up", r.wakeup or {}, { "attack", "throw", "jump", "nothing" }, st("wakeup"))
  expect("wakeup")
  gui.text(x, y + 1, "in neutral:", DIM); y = y + 9; expect("neutral")
  local jr = brain.jump_rate and brain.jump_rate() or 0
  gui.text(x, y + 1, string.format("jumps per 10s: %.1f%s", jr, jr > (brain.JUMPY or 2.0) and "  (a lot)" or ""), WHITE)
end

return M
