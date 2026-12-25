-- One-off probe: what does P2 do around a jab pressed after blocking? Writes mystic-watch/probe-jab.json.
local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local DIR = script_dir()
local P1, P2 = 0x02068C6C, 0x02069104
local function box(base)
  local ptr = memory.readdword(base + 0x2C8)
  if ptr == 0 then return 0 end
  for i = 0, 3 do
    local p = ptr + i * 8
    if memory.readwordsigned(p + 2) ~= 0 and memory.readwordsigned(p + 6) ~= 0 then return 1 end
  end
  return 0
end
local function right(base) return memory.readbytesigned(base + 0x0A) == 1 end
local out = io.open(DIR .. "mystic-watch\\probe-jab.json", "w")
local state = savestate.create(DIR .. "mystic-watch\\lab-close.fs")
for _, case in ipairs({ { mode = "block", k = 60 }, { mode = "hit", k = 60 }, { mode = "neutral", k = 5 } }) do
  savestate.load(state)
  out:write('{"case":"' .. case.mode .. '","k":' .. case.k .. ',"frames":[\n')
  for f = 1, case.k + 12 do
    local inp = {}
    if case.mode ~= "neutral" and f == 1 then inp["P1 Medium Punch"] = true end
    if case.mode == "block" and f < case.k then
      inp[right(P2) and "P2 Left" or "P2 Right"] = true
      inp["P2 Down"] = true
    end
    if f == case.k then inp["P2 Weak Punch"] = true end
    joypad.set(inp)
    emu.frameadvance()
    if f >= case.k - 3 then
      out:write(string.format('  {"f":%d,"box2":%d,"posture2":%d,"anim2":%d,"freeze2":%d,"block2":%d,"atk2":%d,"incap2":%d},\n',
        f, box(P2), memory.readbyte(P2 + 0x20E), memory.readword(P2 + 0x202), memory.readbyte(P2 + 0x45),
        memory.readbyte(P2 + 0x3D3), memory.readbyte(P2 + 0x428), memory.readword(P2 + 0x46C)))
    end
  end
  out:write('  {}]}\n')
end
out:close()
savestate.load(state)
print("probe done")
