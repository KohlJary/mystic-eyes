-- tests for games/sfiii3/players.lua (plain Lua 5.1 or later). Run from the repo root: lua tests/lua/test_players.lua
local P = dofile("games/sfiii3/players.lua")
local dir = os.getenv("TMPDIR") or "/tmp"
dir = dir .. "/mystic-players-test-" .. tostring(os.time())
os.execute("mkdir -p " .. dir)
local function check(c, msg) if not c then error("FAIL: " .. msg, 2) end end

-- ids are sanitized; nothing outside the directory can be named
check(P.safe_id("Kohl") == "kohl", "lowercase id")
check(P.safe_id("../../etc/passwd") == "______etc_passwd", "path pieces stripped")
check(P.safe_id("") == nil and P.safe_id(nil) == nil, "empty id refused")
check(P.path(dir, "a/b"):sub(-8) == "/a_b.lua", "slash can't make a subfolder")

-- new player: blank profile
local prof, why = P.load(dir, "Tester")
check(why == "new player" and prof.sets == 0, "new player is blank")

-- a brain with tables it references by identity
local brain = { reads = { after_block = { attack = 0, jump = 0, nothing = 0, back = 0 },
                          wakeup = { attack = 0, jump = 0, nothing = 0 }, jumps = 0, neutral = 0 },
                results = { after_block = {}, wakeup = {} } }
local ab_ref = brain.reads.after_block
brain.reads.after_block.attack = 10
brain.reads.jumps = 4
brain.results.after_block.throw = { s = -3, n = 5 }

P.absorb(prof, brain, { log = "spar-x.jsonl", won = 3, lost = 2 })
check(P.save(dir, prof), "save")
local again, why2 = P.load(dir, "tester")
check(why2 == "loaded", "reload: " .. tostring(why2))
check(again.sets == 1 and again.reads.after_block.attack == 10, "values survive the round trip")
check(again.results.after_block.throw.s == -3, "nested results survive")
check(again.history[1].log == "spar-x.jsonl", "history kept")

-- warm start: in place, faded by CARRY
local fresh = { reads = { after_block = { attack = 0, jump = 0, nothing = 0, back = 0 },
                          wakeup = { attack = 0, jump = 0, nothing = 0 }, jumps = 0, neutral = 0 },
                results = { after_block = {}, wakeup = {} } }
local ref = fresh.reads.after_block
P.warm(fresh, again)
check(fresh.reads.after_block == ref, "brain's own table kept (in place)")
check(math.abs(fresh.reads.after_block.attack - 10 * P.CARRY) < 1e-9, "faded by CARRY")
check(math.abs(fresh.results.after_block.throw.n - 5 * P.CARRY) < 1e-9, "results faded too")
check(ab_ref == brain.reads.after_block, "absorb didn't swap the brain's tables")

-- a file with code in it runs nothing: empty environment
local f = io.open(P.path(dir, "evil"), "w")
f:write("os.execute('touch " .. dir .. "/pwned'); return { version = 1 }")
f:close()
local ok = pcall(P.load, dir, "evil")
local pw = io.open(dir .. "/pwned", "r")
check(not pw, "profile file can't run code")
check(ok, "a bad file doesn't crash the load")

-- a corrupt file starts fresh rather than crashing
f = io.open(P.path(dir, "junk"), "w"); f:write("return {{{"); f:close()
local j, jwhy = P.load(dir, "junk")
check(j.sets == 0 and jwhy:find("unreadable"), "corrupt file -> fresh")

os.execute("rm -rf " .. dir)
print("players: all checks pass")
