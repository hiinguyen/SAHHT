-- Tests of skill_effect.skill_tree with a fake engine running in virtual frames.
local tree_runner = require("skill_effect.skill_tree")

local failures = 0
local function check(cond, message)
  if not cond then
    failures = failures + 1
    print("FAIL " .. message)
  end
end

local function fakeEngine(opts)
  opts = opts or {}
  local e = {now = 0, queue = {}, seq = 0, calls = {}, hits = {}, over = 0, removed = {}, undone = {}}
  local sections = opts.sections or {gongji2 = 64, qianjin = 1}
  local function record(...) e.calls[#e.calls + 1] = table.concat({...}, " ") end
  function e.delay(frames, cb)
    e.seq = e.seq + 1
    e.queue[#e.queue + 1] = {t = e.now + frames, seq = e.seq, cb = cb}
  end
  function e.runAll(limit)
    limit = limit or 100000
    while #e.queue > 0 do
      table.sort(e.queue, function(a, b) if a.t == b.t then return a.seq < b.seq end return a.t < b.t end)
      local item = e.queue[1]
      if item.t > limit then return end
      table.remove(e.queue, 1)
      e.now = item.t
      item.cb()
    end
  end
  local endCb
  function e.playSection(name, rhythm)
    record("anim", name, e.now)
    local token = {}
    e.sectionToken = token
    e.delay((sections[name] or 1) * (rhythm or 1), function()
      if e.sectionToken == token and endCb then local f = endCb; endCb = nil; f() end
    end)
  end
  function e.onSectionEnd(cb) endCb = cb end
  function e.onAnchor(cb) e.anchorCb = cb end
  function e.playAnchor(s) record("anchor", s) end
  function e.moveTo(to, ox, oy, frames, jump, done) record("move", to, ox, oy, e.now); e.delay(frames, done) end
  function e.hit(amounts, mode, isLast, index, count)
    e.hits[#e.hits + 1] = {amounts = amounts, mode = mode, last = isLast, index = index, count = count, t = e.now}
  end
  local handles = 0
  function e.effect(anim, at) handles = handles + 1; record("effect", anim, at, e.now); return "fx" .. handles end
  function e.particle(file, at) handles = handles + 1; record("particle", file, e.now); return "p" .. handles end
  function e.remove(h) e.removed[h] = (e.removed[h] or 0) + 1 end
  function e.shake(s) record("shake", s, e.now) end
  function e.resetShake() e.undone.shake = (e.undone.shake or 0) + 1 end
  function e.flash() record("flash", e.now) end
  function e.resetFlash() e.undone.flash = (e.undone.flash or 0) + 1 end
  function e.dim(alpha, frames, done) record("dim", alpha, e.now); e.delay(frames, done) end
  function e.resetDim() e.undone.dim = (e.undone.dim or 0) + 1 end
  function e.camera(zoom, focus, frames, done) record("camera", zoom, focus, e.now); e.delay(frames, done) end
  function e.resetCamera() e.undone.camera = (e.undone.camera or 0) + 1 end
  function e.watchSkip(cb) e.skipCb = cb end
  function e.unwatch() e.unwatched = (e.unwatched or 0) + 1 end
  function e.skillOver() e.over = e.over + 1; record("over", e.now) end
  function e.hurtValues() return opts.hurt or {100, 50} end
  function e.log(m) record("log", m) end
  return e
end

local function run(tree, opts)
  local e = fakeEngine(opts)
  local bs = {}
  local ctx = tree_runner.run({tree = tree}, bs, {}, e)
  return e, ctx, bs
end

-- Sequence order and timing
do
  local e = run({"Sequence", {"Anim", section = "qianjin", frames = 4},
    {"Move", to = "target", offset = {-350, 0}, frames = 4},
    {"Anim", section = "gongji2", untilEnd = true}})
  e.runAll()
  check(e.calls[1] == "anim qianjin 0", "first anim at 0: " .. tostring(e.calls[1]))
  check(e.calls[2] == "move target -350 0 4", "move at 4: " .. tostring(e.calls[2]))
  check(e.calls[3] == "anim gongji2 8", "gongji2 at 8: " .. tostring(e.calls[3]))
  check(e.over == 1, "skillOver once after the sequence")
  check(e.calls[#e.calls] == "over 72", "over after gongji2 ends: " .. tostring(e.calls[#e.calls]))
end

-- Parallel waits for the longest child
do
  local e = run({"Parallel", {"Wait", frames = 10}, {"Wait", frames = 3}})
  e.runAll()
  check(e.calls[#e.calls] == "over 10", "parallel ends with its longest child")
end

-- Hits split damage evenly, the last one carries the remainder and heals
do
  local e, ctx, bs = run({"Sequence", {"Hit", mode = 1}, {"Wait", frames = 2}, {"Hit"}, {"Hit"}},
    {hurt = {100, 50}})
  check(bs.m_anchor_num == 3, "anchor num is the hit count")
  e.runAll()
  check(#e.hits == 3, "three hits")
  check(e.hits[1].amounts[1] == 33 and e.hits[2].amounts[1] == 33 and e.hits[3].amounts[1] == 34, "split of 100")
  check(e.hits[1].amounts[2] == 16 and e.hits[3].amounts[2] == 18, "split of 50")
  check(e.hits[1].mode == 1 and e.hits[2].mode == 2, "mode given, default 2")
  check(not e.hits[1].last and e.hits[3].last, "only the last hit is last")
  check(bs.m_anchor_index == 3, "anchor index counts fired hits")
  for i = 1, 3 do
    check(e.hits[i].index == i - 1 and e.hits[i].count == 3,
      "hit " .. i .. " is index " .. (i - 1) .. " of 3: " .. tostring(e.hits[i].index) .. "/" .. tostring(e.hits[i].count))
  end
end

-- The client's anchorAllCall (game_battle_scene.lua): it adds 1 to the index, then deals floor(v / num)
-- before the last hit and v - (num - 1) * floor(v / num) on the last.
local function clientDeals(v, num, index)
  index = index + 1
  if index == num then return v - (num - 1) * math.floor(v / num) end
  if index < num then return math.floor(v / num) end
  return 0
end

-- Scaled amounts make anchorAllCall deal exactly the runner's amount on every hit
do
  for _, case in ipairs({{hurt = {372, 0}, hits = 7}, {hurt = {100, 50}, hits = 3}, {hurt = {10.5}, hits = 4},
                         {hurt = {-30}, hits = 2}, {hurt = {7}, hits = 1}}) do
    local tree = {"Sequence"}
    for _ = 1, case.hits do tree[#tree + 1] = {"Hit"} end
    local e = run(tree, {hurt = case.hurt})
    e.runAll()
    local dealt = {}
    for _, h in ipairs(e.hits) do
      local scaled = tree_runner.anchorAmounts(h.amounts, h.index, h.count)
      for k, a in ipairs(h.amounts) do
        local got = clientDeals(scaled[k], h.count, h.index)
        check(math.abs(got - a) < 1e-9, "client deals the runner's amount " .. a .. ", got " .. got)
        dealt[k] = (dealt[k] or 0) + got
      end
    end
    for k, total in ipairs(case.hurt) do
      check(math.abs(dealt[k] - total) < 1e-9, "client total " .. dealt[k] .. " equals " .. total)
    end
  end
  local w = run({"Sequence", {"Hit", share = 1}, {"Hit", share = 3}}, {hurt = {101}})
  w.runAll()
  for _, h in ipairs(w.hits) do
    local scaled = tree_runner.anchorAmounts(h.amounts, h.index, h.count)
    check(clientDeals(scaled[1], h.count, h.index) == h.amounts[1], "weighted hit dealt exactly")
  end
end

-- Shares weight the split
do
  local e = run({"Sequence", {"Hit", share = 1}, {"Hit", share = 3}}, {hurt = {100}})
  e.runAll()
  check(e.hits[1].amounts[1] == 25 and e.hits[2].amounts[1] == 75, "shares 1:3")
end

-- No hit: m_anchor_num stays 0 so skillOver applies the damage
do
  local e, ctx, bs = run({"Wait", frames = 2})
  e.runAll()
  check(bs.m_anchor_num == 0 and #e.hits == 0 and e.over == 1, "no hits, one skillOver")
end

-- Instant nodes do not wait; effects and particles are removed after their frames and at finish
do
  local e = run({"Sequence", {"Effect", anim = "shouji_1", at = "target", frames = 30},
    {"Particle", file = "particle_fly_up", frames = 5}, {"Shake", strength = 10, frames = 4},
    {"Flash"}, {"Wait", frames = 10}})
  e.runAll()
  check(e.calls[1] == "effect shouji_1 target 0" and e.calls[2] == "particle particle_fly_up 0",
    "effect and particle start at 0")
  check(e.calls[#e.calls] == "over 10", "instant nodes take no time")
  check(e.removed.fx1 == 1 and e.removed.p2 == 1, "each handle removed exactly once")
  check(e.undone.shake == 1 and e.undone.flash == 1, "shake and flash undone once")
end

-- Dim and camera take their frames and are undone at the end
do
  local e = run({"Sequence", {"Dim", alpha = 150, frames = 6}, {"Camera", zoom = 1.2, focus = "self", frames = 6}})
  e.runAll()
  check(e.calls[#e.calls] == "over 12", "dim and camera take their frames")
  check(e.undone.dim == 1 and e.undone.camera == 1, "dim and camera undone once")
  check(e.unwatched == 1, "skip watcher removed")
end

-- Safety timer finishes a stuck tree once, firing the missing hits
do
  local e = run({"Sequence", {"Hit"}, {"Anim", section = "never", untilEnd = true}, {"Hit"}},
    {sections = {never = 100000}, hurt = {10}})
  e.runAll(tree_runner.MAX_FRAMES)
  check(e.over == 1, "safety timer calls skillOver once")
  check(#e.hits == 2 and e.hits[2].last, "missing hit fired at finish")
  e.runAll()
  check(e.over == 1, "late callbacks do nothing after finish")
  check(#e.hits == 2, "no extra hit after finish")
end

-- Skip undoes the screen state and never calls skillOver
do
  local e = run({"Sequence", {"Dim", alpha = 100, frames = 4}, {"Wait", frames = 50}, {"Hit"}})
  e.runAll(10)
  e.skipCb()
  e.runAll()
  check(e.over == 0, "no skillOver after skip")
  check(e.undone.dim == 1, "dim undone at skip")
  check(#e.hits == 0, "no hit after skip")
end

-- Anchors: wav goes to the scene, bao and shock_screen are ignored
do
  local e = run({"Wait", frames = 1})
  e.anchorCb('{"type":"wav","res":"bao"}')
  e.anchorCb('{"type":"bao","mode":2,"number":7}')
  e.anchorCb('{"type":"shock_screen"}')
  local anchors = 0
  for _, c in ipairs(e.calls) do if c:find("^anchor ") then anchors = anchors + 1 end end
  check(anchors == 1, "only wav anchors reach the scene")
end

-- Only anchors whose type is wav pass; "wav" elsewhere in the JSON does not
do
  local e = run({"Wait", frames = 1})
  e.anchorCb('{"type":"bao","res":"wav"}')
  e.anchorCb('{"res":"wav","type":"beiji"}')
  e.anchorCb('{"type" : "wav", "res":"x"}')
  local anchors = 0
  for _, c in ipairs(e.calls) do if c:find("^anchor ") then anchors = anchors + 1 end end
  check(anchors == 1, "only type wav passes, got " .. anchors)
end

-- 300 instant nodes in a row run in a loop, not nested calls (the C stack holds about 200 pcalls)
do
  local tree = {"Sequence"}
  for _ = 1, 300 do tree[#tree + 1] = {"Hit"} end
  tree[#tree + 1] = {"Wait", frames = 2}
  for _ = 1, 300 do tree[#tree + 1] = {"Flash"} end
  local e = run(tree, {hurt = {600}})
  e.runAll()
  local logs = 0
  for _, c in ipairs(e.calls) do if c:find("^log ") then logs = logs + 1 end end
  check(#e.hits == 300 and e.hits[300].last, "300 hits fired: " .. #e.hits)
  check(e.hits[1].t == 0 and e.hits[300].t == 0, "the hits fire at frame 0")
  check(logs == 0, "no node failed: " .. logs)
  check(e.over == 1 and e.calls[#e.calls] == "over 2", "the sequence finishes after its wait: " .. e.calls[#e.calls])
end

-- A Sequence nested in a Sequence, both finishing at once, still advances exactly once per child
do
  local e = run({"Sequence", {"Sequence", {"Hit"}, {"Hit"}}, {"Sequence"}, {"Hit"}, {"Wait", frames = 1}},
    {hurt = {30}})
  e.runAll()
  check(#e.hits == 3 and e.hits[3].amounts[1] == 10 and e.over == 1, "nested instant sequences")
end

-- A setup that throws ends the skill at once with one skillOver and the clock stopped
do
  local e = fakeEngine({hurt = {10}})
  e.watchSkip = function() error("watchSkip broke") end
  local over = 0
  local bs = {skillOver = function() over = over + 1 end}
  tree_runner.run({tree = {"Sequence", {"Hit"}, {"Wait", frames = 5}}}, bs, {}, e)
  e.runAll()
  check(over == 1, "one skillOver after a failed setup: " .. over)
  check(e.over == 0 and #e.hits == 0, "no tree work after a failed setup")
  check(bs.m_anchor_num == 0, "skillOver applies the damage (m_anchor_num 0)")
  check(e.unwatched == 1, "clock stopped after a failed setup")
  local logged = false
  for _, c in ipairs(e.calls) do if c:find("setup failed", 1, true) then logged = true end end
  check(logged, "setup failure logged")
end

-- Without an engine the real one is built; outside the client it throws, and the skill still ends
do
  local over = 0
  local bs = {skillOver = function() over = over + 1 end}
  tree_runner.run({tree = {"Hit"}}, bs, {})
  check(over == 1, "engine construction failure gives one skillOver: " .. over)
end

-- An unknown kind is skipped, it does not stall the skill
do
  local e = run({"Sequence", {"Jump"}, {"Wait", frames = 1}})
  e.runAll()
  check(e.over == 1, "unknown kind skipped")
end

-- An effect removed by its own timer is not removed again by the finish undo
do
  local e = run({"Sequence", {"Effect", anim = "shouji_1", frames = 5}, {"Wait", frames = 20}})
  e.runAll(5)
  check(e.removed.fx1 == 1, "effect removed by its timer at frame 5")
  e.runAll()
  check(e.removed.fx1 == 1, "effect removed exactly once in a 20-frame sequence")
  check(e.over == 1, "sequence still finishes after the effect is removed")
end

-- Skip before the effect timer: the undo removes the effect once, the timer does nothing
do
  local e = run({"Sequence", {"Effect", anim = "shouji_1", frames = 30}, {"Wait", frames = 50}})
  e.runAll(10)
  e.skipCb()
  e.runAll()
  check(e.removed.fx1 == 1, "skip removes the effect once, by the undo")
  check(e.over == 0, "no skillOver after skip")
end

-- A skill without a tree table ends at once, exactly once
do
  local e = run(nil)
  e.runAll()
  check(e.over == 1 and e.calls[#e.calls] == "over 0", "nil tree finishes at frame 0")
end

-- A non-table child is skipped like an unknown kind, the sequence still finishes
do
  local e = run({"Sequence", 5, {"Wait", frames = 1}})
  e.runAll()
  check(e.over == 1 and e.calls[#e.calls] == "over 1", "non-table child skipped, sequence finishes")
end

-- An engine error inside a node start finishes the skill at once, not at the safety timer
do
  local e = fakeEngine()
  e.moveTo = function() error("moveTo broke") end
  tree_runner.run({tree = {"Move", to = "target", frames = 4}}, {}, {}, e)
  e.runAll()
  check(e.over == 1 and e.calls[#e.calls] == "over 0", "engine error in a node start ends the skill at frame 0")
end

-- A hit that throws during the finish replay still gets exactly one skillOver
do
  local e = fakeEngine({sections = {never = 100000}, hurt = {10}})
  e.hit = function() error("hit broke") end
  tree_runner.run({tree = {"Sequence", {"Anim", section = "never", untilEnd = true}, {"Hit"}}}, {}, {}, e)
  e.runAll(tree_runner.MAX_FRAMES)
  e.runAll()
  check(e.over == 1, "throwing finish replay still gives exactly one skillOver")
end

-- An engine that calls a child's done twice does not advance the Sequence twice
do
  local e = fakeEngine()
  e.moveTo = function(to, ox, oy, frames, jump, done)
    e.delay(frames, done)
    e.delay(frames, done)
  end
  tree_runner.run({tree = {"Sequence", {"Move", to = "target", frames = 4},
    {"Anim", section = "qianjin", frames = 4}, {"Wait", frames = 10}}}, {}, {}, e)
  e.runAll()
  local anims = 0
  for _, c in ipairs(e.calls) do if c:find("^anim ") then anims = anims + 1 end end
  check(anims == 1, "a child calling done twice starts the next sibling once")
  check(e.calls[#e.calls] == "over 18", "sequence still waits for its sibling")
end

-- A child calling done twice does not end a Parallel early
do
  local e = fakeEngine()
  e.moveTo = function(to, ox, oy, frames, jump, done)
    e.delay(frames, done)
    e.delay(frames, done)
  end
  tree_runner.run({tree = {"Parallel", {"Move", to = "target", frames = 2}, {"Wait", frames = 10}}}, {}, {}, e)
  e.runAll()
  check(e.calls[#e.calls] == "over 10", "a child calling done twice does not end a Parallel early")
end

-- Hits skipped before the safety timer keep their own share and mode in the finish replay
do
  local e, ctx, bs = run({"Sequence", {"Anim", section = "never", untilEnd = true},
    {"Hit", share = 3, mode = 1}, {"Hit", share = 1}},
    {sections = {never = 100000}, hurt = {100}})
  e.runAll(tree_runner.MAX_FRAMES)
  check(bs.m_anchor_num == 2, "two hit nodes counted")
  check(#e.hits == 2, "both skipped hits fired at finish")
  check(e.hits[1].amounts[1] == 75 and e.hits[2].amounts[1] == 25, "finish replay splits 75/25 by share")
  check(e.hits[1].mode == 1 and e.hits[2].mode == 2, "finish replay keeps each hit's mode")
  check(not e.hits[1].last and e.hits[2].last, "last replayed hit is the last one")
  check(e.hits[1].index == 0 and e.hits[2].index == 1 and e.hits[2].count == 2,
    "finish replay passes index 0 and 1 of 2")
  check(e.over == 1, "one skillOver")
end

-- A replay after some hits fired continues the indices
do
  local e = run({"Sequence", {"Hit"}, {"Anim", section = "never", untilEnd = true}, {"Hit"}, {"Hit"}},
    {sections = {never = 100000}, hurt = {90}})
  e.runAll(tree_runner.MAX_FRAMES)
  check(#e.hits == 3, "three hits after the replay")
  for i = 1, 3 do
    check(e.hits[i].index == i - 1 and e.hits[i].count == 3, "replayed hit " .. i .. " has index " .. (i - 1))
  end
end

-- Frame clock: like zcAnimNode::update, at most one frame per tick and the leftover time is dropped
do
  local fired = {}
  local clock = tree_runner.newClock(function() return 0.5 / 24 end)
  clock.after(1, function() fired[#fired + 1] = "a1" end)
  clock.after(3, function() fired[#fired + 1] = "a3" end)
  for _ = 1, 3 do clock.tick(1 / 60) end
  check(clock.frame == 1 and #fired == 1 and fired[1] == "a1",
    "60 fps at rhythm 0.5: a frame takes two ticks: frame " .. clock.frame)
  for _ = 1, 3 do clock.tick(1 / 60) end
  check(clock.frame == 3 and fired[2] == "a3", "frame 3 after six ticks")
  local slow = tree_runner.newClock(function() return 0.5 / 24 end)
  slow.after(50, function() fired[#fired + 1] = "slow" end)
  slow.tick(1.0)
  check(slow.frame == 1, "a long tick advances one frame only")
  for _ = 1, 48 do slow.tick(1 / 30) end
  check(fired[#fired] ~= "slow", "50 frames are not reached after 49 ticks")
  slow.tick(1 / 30)
  check(fired[#fired] == "slow", "50 frames at 30 fps take 50 ticks, as the section does")
end

-- Frame clock: a battle speed change applies on the next tick (frameSeconds is read every tick)
do
  local frameTime = 0.5 / 24
  local clock = tree_runner.newClock(function() return frameTime end)
  for _ = 1, 4 do clock.tick(1 / 60) end
  check(clock.frame == 2, "normal speed at 60 fps: two frames after four ticks: " .. clock.frame)
  clock.tick(1 / 60)
  frameTime = 0.1 / 24
  clock.tick(1 / 60)
  check(clock.frame == 3, "fast speed: the pending half frame completes at once: " .. clock.frame)
  for _ = 1, 5 do clock.tick(1 / 60) end
  check(clock.frame == 8, "fast speed: one frame per tick: " .. clock.frame)
  frameTime = 0.5 / 24
  for _ = 1, 4 do clock.tick(1 / 60) end
  check(clock.frame == 10, "back to normal speed: two ticks per frame: " .. clock.frame)
end

-- Frame clock: tween lengths follow the measured frame period (whole ticks per frame)
do
  local clock = tree_runner.newClock(function() return 0.5 / 24 end)
  check(math.abs(clock.seconds(6) - 6 * 0.5 / 24) < 1e-9, "before any tick, the nominal frame time")
  for _ = 1, 10 do clock.tick(1 / 60) end
  check(math.abs(clock.seconds(6) - 6 * 2 / 60) < 1e-6, "60 fps, rhythm 0.5: two ticks per frame: "
    .. clock.seconds(6))
  for _ = 1, 30 do clock.tick(1 / 30) end
  check(math.abs(clock.seconds(6) - 6 / 30) < 1e-3, "30 fps: one tick per frame: " .. clock.seconds(6))
end

-- Frame clock: callbacks run in order, may schedule more, and a zero delay runs at once
do
  local order = {}
  local clock = tree_runner.newClock(function() return 0.01 end)
  clock.after(2, function() order[#order + 1] = "b" end)
  clock.after(1, function()
    order[#order + 1] = "a"
    clock.after(1, function() order[#order + 1] = "c" end)
  end)
  clock.after(2, function() order[#order + 1] = "b2" end)
  clock.after(0, function() order[#order + 1] = "now" end)
  check(order[1] == "now", "zero delay runs at once")
  clock.tick(0.02)
  clock.tick(0.02)
  check(table.concat(order, ",") == "now,a,b,b2,c", "due callbacks in time then insertion order: "
    .. table.concat(order, ","))
end

if failures > 0 then
  print(failures .. " failure(s)")
  os.exit(1)
end
print("ok")
