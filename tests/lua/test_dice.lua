-- the brain's dice: a weighted pick right after a chance() check must follow its weights (bet 257's bug)
package.path = package.path
local H = dofile("games/sfiii3/hands/spar_ken.lua")
H.set_profile(dofile("knowledge/sfiii3/profiles.lua")[13])      -- Urien: has a ranged tool
H.style = { hadoken = 4.0, walk_out = 2.0, _range = 230, _pull = 1.0 }
H.seed(3303)
local out, keep, x, last = 0, 0, 100, 0
for f = 1, 40000 do
  x = x - 1; if x < 0 then x = 300 end                            -- keep moving: never cornered
  local seen = { frame = f, distance = 120, me = { x = x, y = 0, life = 160 }, them = { x = x + 120, y = 0, life = 160 } }
  H.step(seen)
  if (H.decisions or 0) == last then goto continue end           -- count decisions, not frames a routine runs
  last = H.decisions
  if H.why == "I like it at range. backing off" then out = out + 1 elseif H.why == "I like it at range. keep-away" then keep = keep + 1 end
  ::continue::
end
local share = keep / (out + keep)
print(string.format("range holding: %d back off, %d keep-away (%.1f%%; weights say 37.5%%)", out, keep, 100 * share))
assert(out + keep > 200, "range holding never triggered")
assert(share > 0.25 and share < 0.50, "keep-away share off its weights: the dice are correlated again")
print("ok")
