-- Skill behavior trees (SAHHT). A skill file with a `tree` field runs it through here:
--   skillCallFunc = function(self, battleSkill, battleTable)
--     require("skill_effect.skill_tree").run(self, battleSkill, battleTable)
--   end
-- A node is {kind, child..., key = value}; times are game frames (1/24 s at rhythm 1).
-- The runner talks to the game only through `engine` (skill_tree_engine.lua), so it runs
-- under plain Lua 5.1 in tests. Design: docs/superpowers/specs/2026-12-21-skill-behavior-tree-design.md
local M = {}

M.MAX_FRAMES = 480
M.DEFAULT_HIT_MODE = 2

local START = {}

local function guard(ctx, f)
  return function(...)
    if not ctx.finished then return f(...) end
  end
end

-- Lets f run at most once: an engine that calls a callback twice must not advance a Sequence twice
-- or end a Parallel early.
local function once(f)
  local called = false
  return function(...)
    if called then return end
    called = true
    return f(...)
  end
end

-- Runs f and logs its error instead of letting it stop the skill.
local function attempt(ctx, what, f, ...)
  local ok, err = pcall(f, ...)
  if not ok then ctx.engine.log("skill_tree: " .. what .. " failed: " .. tostring(err)) end
end

local function addUndo(ctx, key, f)
  if ctx.undo[key] == nil then
    ctx.undoOrder[#ctx.undoOrder + 1] = key
    ctx.undo[key] = f
  end
end

local function dropUndo(ctx, key)
  if ctx.undo[key] == nil then return end
  ctx.undo[key] = nil
  for i, k in ipairs(ctx.undoOrder) do
    if k == key then
      table.remove(ctx.undoOrder, i)
      return
    end
  end
end

-- Hit nodes of the tree in tree order, with the sum of their shares.
local function collectHits(node, acc)
  if type(node) ~= "table" then return acc end
  if node[1] == "Hit" then
    acc.list[#acc.list + 1] = node
    acc.sumW = acc.sumW + (node.share or 1)
  end
  for i = 2, #node do collectHits(node[i], acc) end
  return acc
end

function M.start(node, ctx, done)
  if ctx.finished then return end
  done = once(done)
  if type(node) ~= "table" then
    ctx.engine.log("skill_tree: node is not a table: " .. tostring(node))
    return done()
  end
  local f = START[node[1]]
  if f == nil then
    ctx.engine.log("skill_tree: unknown node kind " .. tostring(node[1]))
    return done()
  end
  local ok, err = pcall(f, node, ctx, guard(ctx, done))
  if not ok then
    ctx.engine.log("skill_tree: node " .. tostring(node[1]) .. " failed: " .. tostring(err))
    M.finish(ctx)
  end
end

-- Children that finish at once (Hit, Flash, Shake, ...) are started by the loop, not by a nested
-- call from their done: a long run of instant nodes would otherwise nest one pcall per node and
-- overflow the C stack (about 200 levels on the client).
START.Sequence = function(node, ctx, done)
  local i = 1
  local looping, advanced = false, false
  local function step()
    if looping then
      advanced = true
      return
    end
    looping = true
    repeat
      advanced = false
      i = i + 1
      local child = node[i]
      if child == nil then
        looping = false
        return done()
      end
      M.start(child, ctx, guard(ctx, step))
    until not advanced or ctx.finished
    looping = false
  end
  step()
end

START.Parallel = function(node, ctx, done)
  local pending = #node - 1
  if pending <= 0 then return done() end
  local function one()
    pending = pending - 1
    if pending == 0 then done() end
  end
  for i = 2, #node do M.start(node[i], ctx, one) end
end

START.Wait = function(node, ctx, done)
  ctx.engine.delay(node.frames or 0, done)
end

START.Anim = function(node, ctx, done)
  ctx.engine.playSection(node.section, node.rhythm or 1)
  if node.untilEnd then
    ctx.engine.onSectionEnd(done)
  else
    ctx.engine.delay(node.frames or 0, done)
  end
end

START.Move = function(node, ctx, done)
  local off = node.offset or {0, 0}
  ctx.engine.moveTo(node.to or "self", off[1], off[2], node.frames or 0, node.jump or 0, done)
end

-- Fires one Hit node once; the last hit fired carries the remainder so the total is exact.
function M.fireHit(ctx, node)
  local h = ctx.hits
  if h.firedNodes[node] then return end
  h.firedNodes[node] = true
  h.fired = h.fired + 1
  local last = h.fired == h.count
  local share = node.share or 1
  local mode = node.mode or M.DEFAULT_HIT_MODE
  local amounts = {}
  for k, total in ipairs(ctx.hurt) do
    local given = h.delivered[k] or 0
    local amount
    if last then
      amount = total - given
    else
      amount = math.floor(total * share / h.sumW)
    end
    h.delivered[k] = given + amount
    amounts[k] = amount
  end
  ctx.bs.m_anchor_index = h.fired
  ctx.engine.hit(amounts, mode, last, h.fired - 1, h.count)
end

-- The values to give the client's anchorAllCall(..., num = count, index = index, ...) so that it deals
-- exactly `amounts` on this hit. anchorAllCall first adds 1 to the index, then deals floor(v / num)
-- on a hit before the last and v - (num - 1) * floor(v / num) on the last. Passing the real count
-- and index (not num = 1) keeps its running-total label, its death check and its MISS sprites on the
-- skill's last hit, as for a bao anchor track.
-- Before the last hit the runner's amounts are whole numbers, so v = a * num gives floor(v / num) = a.
-- On the last hit v = a + (num - 1) * floor(a) gives a for any a, whole or not.
function M.anchorAmounts(amounts, index, count)
  local out = {}
  local last = index + 1 >= count
  for k, a in pairs(amounts) do
    if last then
      out[k] = a + (count - 1) * math.floor(a)
    else
      out[k] = a * count
    end
  end
  return out
end

START.Hit = function(node, ctx, done)
  M.fireHit(ctx, node)
  done()
end

-- Removes the handle once: by its timer, or by the finish/skip undo, whichever runs first.
local function removeHandle(ctx, handle)
  if ctx.undo[handle] == nil then return end
  dropUndo(ctx, handle)
  ctx.engine.remove(handle)
end

local function spawn(ctx, handle, frames)
  if handle == nil then return end
  addUndo(ctx, handle, function() ctx.engine.remove(handle) end)
  ctx.engine.delay(frames or 0, guard(ctx, function() removeHandle(ctx, handle) end))
end

START.Effect = function(node, ctx, done)
  local off = node.offset or {0, 0}
  spawn(ctx, ctx.engine.effect(node.anim, node.at or "target", off[1], off[2], node.layer or "up",
    node.rhythm or 1), node.frames)
  done()
end

START.Particle = function(node, ctx, done)
  local off = node.offset or {0, 0}
  spawn(ctx, ctx.engine.particle(node.file, node.at or "self", off[1], off[2], node.layer or "up"),
    node.frames)
  done()
end

START.Shake = function(node, ctx, done)
  addUndo(ctx, "shake", ctx.engine.resetShake)
  ctx.engine.shake(node.strength or 10, node.frames or 4, node.times or 2)
  done()
end

START.Flash = function(node, ctx, done)
  addUndo(ctx, "flash", ctx.engine.resetFlash)
  ctx.engine.flash()
  done()
end

START.Dim = function(node, ctx, done)
  addUndo(ctx, "dim", ctx.engine.resetDim)
  ctx.engine.dim(node.alpha, node.frames or 0, done)
end

START.Camera = function(node, ctx, done)
  addUndo(ctx, "camera", ctx.engine.resetCamera)
  ctx.engine.camera(node.zoom, node.focus or "self", node.frames or 0, done)
end

local function cleanup(ctx)
  for _, key in ipairs(ctx.undoOrder) do
    attempt(ctx, "undo", ctx.undo[key])
  end
  ctx.undo, ctx.undoOrder = {}, {}
  attempt(ctx, "unwatch", ctx.engine.unwatch)
end

-- Ends the skill once. Hits not yet fired are replayed in tree order with their own share and mode,
-- and skillOver is always reached even if an engine call throws.
function M.finish(ctx)
  if ctx.finished then return end
  ctx.finished = true
  for _, node in ipairs(ctx.hits.list) do
    attempt(ctx, "hit", M.fireHit, ctx, node)
  end
  cleanup(ctx)
  attempt(ctx, "skillOver", ctx.engine.skillOver)
end

-- Skip: undo the screen state, no damage and no skillOver.
function M.abort(ctx)
  if ctx.finished then return end
  ctx.finished = true
  cleanup(ctx)
end

-- Frame clock with the rule of zcAnimNode::update (libjinqu.so): each tick adds dt and, once the sum
-- reaches the frame time, advances ONE frame and drops the leftover. A section therefore advances at
-- most one frame per render tick, and a frame lasts a whole number of ticks (two at 60 fps and normal
-- speed). Counting tree frames this way keeps Wait and Hit on the same clock as the art; wall-time
-- delays ran ahead of the section (3830's hits landed before its missiles on the emulator).
-- frameSeconds() is read on every tick, so a speed change applies at once.
function M.newClock(frameSeconds)
  local c = {frame = 0, acc = 0}
  local timers, seq = {}, 0

  function c.after(frames, cb)
    if frames <= 0 then return cb() end
    seq = seq + 1
    timers[#timers + 1] = {at = c.frame + frames, seq = seq, cb = cb}
  end

  local function nextDue()
    local best, bestIndex
    for i, t in ipairs(timers) do
      if t.at <= c.frame and (best == nil or t.at < best.at or (t.at == best.at and t.seq < best.seq)) then
        best, bestIndex = t, i
      end
    end
    if bestIndex then table.remove(timers, bestIndex) end
    return best
  end

  -- Wall time of `frames` clock frames at the recent tick length, for tweens that must last as long
  -- as the frames a node waits for.
  local tickDt
  function c.seconds(frames)
    local fs = frameSeconds()
    if not tickDt or tickDt <= 0 then return frames * fs end
    local ticks = math.max(1, math.ceil(fs / tickDt - 1e-6))
    return frames * ticks * tickDt
  end

  function c.tick(dt)
    tickDt = tickDt and (tickDt * 0.8 + dt * 0.2) or dt
    c.acc = c.acc + dt
    if c.acc < frameSeconds() then return end
    c.acc = 0
    c.frame = c.frame + 1
    local t = nextDue()
    while t do
      t.cb()
      t = nextDue()
    end
  end

  return c
end

local function setup(ctx, skill, bs, scene, engine)
  ctx.engine = engine or require("skill_effect.skill_tree_engine").new(scene, bs)
  engine = ctx.engine
  local hits = collectHits(ctx.tree, {list = {}, sumW = 0})
  ctx.hurt = engine.hurtValues() or {}
  ctx.hits = {
    list = hits.list, count = #hits.list, fired = 0, sumW = hits.sumW,
    delivered = {}, firedNodes = {},
  }
  bs.m_anchor_index = 0
  bs.m_anchor_num = #hits.list
  engine.onAnchor(function(strValue)
    if not ctx.finished and type(strValue) == "string" and string.find(strValue, '"type"%s*:%s*"wav"') then
      engine.playAnchor(strValue)
    end
  end)
  engine.watchSkip(function() M.abort(ctx) end)
  engine.delay(M.MAX_FRAMES, function() M.finish(ctx) end)
end

-- A setup that throws would leave the battle waiting for a skillOver that never comes: the skill ends
-- at once instead, with the damage applied by skillOver (m_anchor_num 0) and the clock stopped.
local function setupFailed(ctx, bs, err)
  ctx.finished = true
  local msg = "skill_tree: setup failed: " .. tostring(err)
  local engine = ctx.engine
  if engine and engine.log then
    pcall(engine.log, msg)
  elseif cclog then
    pcall(cclog, msg)
  end
  if engine and engine.unwatch then pcall(engine.unwatch) end
  bs.m_anchor_num = 0
  local ok, overErr = pcall(function() bs:skillOver() end)
  if not ok and cclog then pcall(cclog, "skill_tree: skillOver failed: " .. tostring(overErr)) end
end

function M.run(skill, bs, scene, engine)
  local tree = type(skill) == "table" and skill.tree or nil
  local ctx = {bs = bs, scene = scene, tree = tree, finished = false, undo = {}, undoOrder = {}}
  local ok, err = pcall(setup, ctx, skill, bs, scene, engine)
  if not ok then
    setupFailed(ctx, bs, err)
    return ctx
  end
  engine = ctx.engine
  if type(tree) ~= "table" then
    engine.log("skill_tree: skill has no tree table")
    M.finish(ctx)
    return ctx
  end
  M.start(tree, ctx, function() M.finish(ctx) end)
  return ctx
end

return M
