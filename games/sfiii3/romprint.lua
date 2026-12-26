-- One-off: write a fingerprint of the game ROM as the emulator's CPU sees it (memory.readbyte), so the fast lab can
-- find the same bytes in the native core's memory and read hitbox tables from it. Writes mystic-watch/romprint<tag>.txt.
local function script_dir()
  local src = debug.getinfo(1, "S").source:gsub("^@", "")
  return src:match("^(.*[/\\])") or ""
end
local TAG = os.getenv("MYSTIC_RUN_TAG") or ""
for _ = 1, 120 do emu.frameadvance() end
local f = io.open(script_dir() .. "mystic-watch\\romprint" .. (TAG ~= "" and "-" .. TAG or "") .. ".txt", "w")
for _, base in ipairs({ 0x06000000, 0x06400000, 0x0644B000, 0x0644B200 }) do
  local t = {}
  for i = 0, 255 do t[#t + 1] = string.format("%02x", memory.readbyte(base + i)) end
  f:write(string.format("%08x %s\n", base, table.concat(t)))
end
f:write("done\n")
f:close()
