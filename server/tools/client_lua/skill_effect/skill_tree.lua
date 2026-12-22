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

local function addUndo(ctx, key, f)
  if ctx.undo[key] == nil then
    ctx.undoOrder[#ctx.undoOrder + 1] = key
    ctx.undo[key] = f
  end
end

local function hitWeights(node, acc)
  acc = acc or {count = 0, sumW = 0}
  if type(node) ~= "table" then return acc end
  if node[1] == "Hit" then
    acc.count = acc.count + 1
    acc.sumW = acc.sumW + (node.share or 1)
  end
  for i = 2, #node do hitWeights(node[i], acc) end
  return acc
end

function M.start(node, ctx, done)
  if ctx.finished then return end
  local f = START[node[1]]
  if f == nil then
    ctx.engine.log("skill_tree: unknown node kind " .. tostring(node[1]))
    return done()
  end
  f(node, ctx, guard(ctx, done))
end

START.Sequence = function(node, ctx, done)
  local i = 1
  local function step()
    i = i + 1
    local child = node[i]
    if child == nil then return done() end
    M.start(child, ctx, guard(ctx, step))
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

function M.fireHit(ctx, weight, mode)
  local h = ctx.hits
  if h.fired >= h.count then return end
  h.fired = h.fired + 1
  local last = h.fired == h.count
  local amounts = {}
  for k, total in ipairs(ctx.hurt) do
    local given = h.delivered[k] or 0
    local amount
    if last then
      amount = total - given
    else
      amount = math.floor(total * weight / h.sumW)
    end
    h.delivered[k] = given + amount
    amounts[k] = amount
  end
  ctx.bs.m_anchor_index = h.fired
  ctx.engine.hit(amounts, mode or M.DEFAULT_HIT_MODE, last)
end

START.Hit = function(node, ctx, done)
  M.fireHit(ctx, node.share or 1, node.mode)
  done()
end

local function spawn(ctx, handle, frames)
  if handle == nil then return end
  local engine = ctx.engine
  addUndo(ctx, handle, function() engine.remove(handle) end)
  engine.delay(frames or 0, function() engine.remove(handle) end)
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
    local ok, err = pcall(ctx.undo[key])
    if not ok then ctx.engine.log("skill_tree: undo failed: " .. tostring(err)) end
  end
  ctx.undo, ctx.undoOrder = {}, {}
  ctx.engine.unwatch()
end

function M.finish(ctx)
  if ctx.finished then return end
  ctx.finished = true
  while ctx.hits.fired < ctx.hits.count do M.fireHit(ctx, 1, nil) end
  cleanup(ctx)
  ctx.engine.skillOver()
end

function M.abort(ctx)
  if ctx.finished then return end
  ctx.finished = true
  cleanup(ctx)
end

function M.run(skill, bs, scene, engine)
  engine = engine or require("skill_effect.skill_tree_engine").new(scene, bs)
  local weights = hitWeights(skill.tree)
  local ctx = {
    engine = engine, bs = bs, scene = scene, finished = false,
    undo = {}, undoOrder = {},
    hurt = engine.hurtValues() or {},
    hits = {count = weights.count, fired = 0, sumW = weights.sumW, delivered = {}},
  }
  bs.m_anchor_index = 0
  bs.m_anchor_num = weights.count
  engine.onAnchor(function(strValue)
    if not ctx.finished and type(strValue) == "string" and string.find(strValue, '"wav"', 1, true) then
      engine.playAnchor(strValue)
    end
  end)
  engine.watchSkip(function() M.abort(ctx) end)
  engine.delay(M.MAX_FRAMES, function() M.finish(ctx) end)
  M.start(skill.tree, ctx, function() M.finish(ctx) end)
  return ctx
end

return M
