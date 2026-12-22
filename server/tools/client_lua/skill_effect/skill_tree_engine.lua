-- Engine of skill_tree.lua: the cocos2d-x and battle-scene calls a tree node needs.
-- Tree time is counted on a frame clock (skill_tree.newClock) that advances like the attacker's
-- section, one scheduler entry ticks it and polls Skip; the battle speed applies through
-- public_config.action_rythm, read on every tick.
local E = {}

local CAMERA_LAYERS = {"m_battle_down_layer", "m_battle_layer", "m_battle_up_layer"}
local BATTLE_LAYER = "m_battle_layer"
local TOP_Z = 100000
local DIM_Z = -100000

function E.new(scene, bs)
  local e = {}
  local attacker = bs.m_attack_object
  local node = attacker.animNode
  local camp = attacker.camp or bs.m_camp or 1
  local layer = scene.m_battle_layer
  local win = CCDirector:sharedDirector():getWinSize()
  local scheduler = CCDirector:sharedDirector():getScheduler()
  local clock = require("skill_effect.skill_tree").newClock(function()
    return public_config.anim_durition * public_config.action_rythm
  end)

  -- Wall time of `frames` tree frames, the length of a tween that a node waits for on the clock.
  local function seconds(frames) return clock.seconds(frames) end
  local function design(x, y)
    return x / 960 * win.width * public_config.anim_scale, y / 640 * win.height * public_config.anim_scale
  end

  function e.log(msg) cclog(msg) end

  function e.delay(frames, cb) clock.after(frames, cb) end

  local tickId, skipCb

  function e.hurtValues() return bs.m_hurtValueTable or {} end

  -- sections ---------------------------------------------------------------
  local pendingEnd
  node:registerScriptTapHandler(function(animNode, theId, label)
    if pendingEnd then
      local f = pendingEnd
      pendingEnd = nil
      f()
    else
      animNode:playSection(label)
    end
  end)

  -- A displaced section-end callback would never run, so it is called once after the new state is in
  -- place; otherwise a Parallel branch waiting on it would stall until the safety timer.
  function e.playSection(name, rhythm)
    local stale = pendingEnd
    pendingEnd = nil
    game_util:playSection(node, name, attacker.aniState)
    node:setRhythm(rhythm * public_config.action_rythm)
    if stale then stale() end
  end

  function e.onSectionEnd(cb)
    local stale = pendingEnd
    pendingEnd = cb
    if stale then stale() end
  end

  -- anchors and hits ---------------------------------------------------------
  local function anchorAll(strValue, hurts, num, index, adds, addValues)
    return scene:anchorAllCall(strValue, bs.m_enemy_object_table, hurts, bs.m_attack_effect, num, index,
      adds, addValues, false, bs.params.currentFrameData)
  end

  function e.onAnchor(cb)
    node:registerScriptAnchor(function(animNode, theId, strValue) cb(strValue) end)
  end

  function e.playAnchor(strValue)
    anchorAll(strValue, bs.m_hurtValueTable, bs.m_anchor_num, bs.m_anchor_index, {}, {})
  end

  -- Hit `index` (0-based) of `count`: anchorAllCall gets the real count and index so its running
  -- total, death check and MISS sprites behave as on a bao track; the amounts are scaled so that it
  -- deals exactly the runner's amounts (skill_tree.anchorAmounts). Heals go with the last hit only.
  function e.hit(amounts, mode, isLast, index, count)
    local runner = require("skill_effect.skill_tree")
    local adds, addValues = {}, {}
    if isLast then
      adds = bs.m_add_object_table or {}
      addValues = runner.anchorAmounts(bs.m_addValueTable or {}, index, count)
    end
    anchorAll('{"type":"bao","mode":' .. tostring(mode) .. '}', runner.anchorAmounts(amounts, index, count),
      count, index, adds, addValues)
  end

  function e.skillOver() bs:skillOver() end

  -- positions ----------------------------------------------------------------
  local function points(at)
    local out = {}
    if at == "target" then
      for _, enemy in ipairs(bs.m_enemy_object_table or {}) do
        if enemy.animNode then
          local x, y = enemy.animNode:getPosition()
          out[#out + 1] = {x = x, y = y}
        end
      end
    elseif at == "center" then
      local c = (bs.m_attackCenterPosTable or {})[3]
      out[1] = c and {x = c.x, y = c.y} or {x = win.width / 2, y = win.height / 2}
    end
    if #out == 0 then
      local x, y = node:getPosition()
      out[1] = {x = x, y = y}
    end
    return out
  end

  function e.moveTo(to, ox, oy, frames, jump, done)
    local x, y
    if to == "screen" then
      x, y = ox / 960 * win.width, oy / 640 * win.height
      if camp == -1 then x = win.width - x end
    else
      local base
      if to == "home" then
        base = bs.m_realPos
      elseif to == "target" then
        base = (bs.m_attackPosTable or {})[1] or bs.m_realPos
      end
      local bx, by
      if base then bx, by = base.x, base.y else bx, by = node:getPosition() end
      local dx, dy = design(ox, oy)
      x, y = bx + dx * camp, by + dy
    end
    if frames <= 0 then
      node:setPosition(ccp(x, y))
      return done()
    end
    if jump and jump > 0 then
      node:runAction(CCJumpTo:create(seconds(frames), ccp(x, y), jump, 1))
    else
      node:runAction(CCMoveTo:create(seconds(frames), ccp(x, y)))
    end
    e.delay(frames, done)
  end

  -- effects and particles -------------------------------------------------------
  local function parentOf(name)
    if name == "battle" then return layer end
    if name == "down" then return scene.m_battle_down_layer end
    return scene.m_battle_up_layer
  end

  local function place(n, p, ox, oy, parentName)
    local dx, dy = design(ox, oy)
    n:setPosition(ccp(p.x + dx * camp, p.y + dy))
    parentOf(parentName):addChild(n, TOP_Z)
  end

  function e.effect(anim, at, ox, oy, parentName, rhythm)
    local handle = {nodes = {}, alive = true}
    for _, p in ipairs(points(at)) do
      -- loop = true: the client removes the parent when a non-looping effect ends, which would
      -- remove the battle layer; the runner removes the node through e.remove instead.
      local n = game_util:createEffectAnim(anim, rhythm, true)
      if n then
        n:setAnchorPoint(ccp(0.5, 0))
        if camp == -1 then n:setFlipX(true) end
        place(n, p, ox, oy, parentName)
        handle.nodes[#handle.nodes + 1] = n
      end
    end
    return handle
  end

  function e.particle(file, at, ox, oy, parentName)
    local handle = {nodes = {}, alive = true}
    local n = game_util:createParticleSystemQuad({fileName = file})
    if n then
      place(n, points(at)[1], ox, oy, parentName)
      handle.nodes[1] = n
    end
    return handle
  end

  function e.remove(handle)
    if not handle.alive then return end
    handle.alive = false
    for _, n in ipairs(handle.nodes) do n:removeFromParentAndCleanup(true) end
  end

  -- screen ----------------------------------------------------------------------
  function e.shake(strength, frames, times)
    local s = game_scene:getGameScene()
    if not s then return end
    s:stopAllActions()
    local step = seconds(frames) / (times * 2)
    local arr = CCArray:create()
    for i = 1, times do
      arr:addObject(CCMoveTo:create(step, ccp(0, -strength)))
      arr:addObject(CCMoveTo:create(step, ccp(0, 0)))
    end
    s:runAction(CCSequence:create(arr))
  end

  function e.resetShake()
    local s = game_scene:getGameScene()
    if s then
      s:stopAllActions()
      s:setPosition(ccp(0, 0))
    end
  end

  function e.flash()
    scene.m_colorLayer:setOpacity(255)
    scene.m_colorLayer:runAction(CCFadeOut:create(0.1))
  end

  function e.resetFlash()
    scene.m_colorLayer:stopAllActions()
    scene.m_colorLayer:setOpacity(0)
  end

  -- A replaced dim or camera action would never call its done, so the displaced callback is
  -- called once when its action is replaced or reset; callbacks run exactly once on every path.
  local dimLayer, dimDone
  local function settleDim()
    local f = dimDone
    dimDone = nil
    if f then f() end
  end

  function e.dim(alpha, frames, done)
    if not dimLayer then
      dimLayer = CCLayerColor:create(ccc4(0, 0, 0, 0), win.width * 3, win.height * 3)
      dimLayer:setPosition(ccp(-win.width, -win.height))
      layer:addChild(dimLayer, DIM_Z)
    end
    local stale = dimDone
    dimDone = nil
    dimLayer:stopAllActions()
    if frames <= 0 then
      dimLayer:setOpacity(alpha)
      done()
    else
      dimDone = done
      dimLayer:runAction(CCFadeTo:create(seconds(frames), alpha))
      e.delay(frames, function() if dimDone == done then settleDim() end end)
    end
    if stale then stale() end
  end

  function e.resetDim()
    if dimLayer then
      dimLayer:removeFromParentAndCleanup(true)
      dimLayer = nil
    end
    settleDim()
  end

  -- camera ------------------------------------------------------------------------
  local saved, cameraActions, cameraDone = nil, {}, nil
  -- Completion of the last layer's tween: every layer has finished, so the references are dropped.
  local function settleCamera()
    local f = cameraDone
    cameraDone = nil
    cameraActions = {}
    if f then f() end
  end

  local function stopCameraAction(name)
    local action = cameraActions[name]
    cameraActions[name] = nil
    if action then scene[name]:stopAction(action) end
  end

  -- Maps a point f of m_battle_layer (its local space) to the parent space of the battle layer in the
  -- SAVED state. A layer with scale s and anchor ap maps its local point g to
  -- (x + ap.x + s * (g.x - ap.x), y + ap.y + s * (g.y - ap.y)); the CCB layers ignore the anchor for
  -- position, as the target formula below assumes. Using the saved values (not the zoomed ones)
  -- makes every camera call focus on the screen point the focus had before any zoom.
  local function savedPointInParent(f)
    local sb = saved[BATTLE_LAYER]
    local ap = scene[BATTLE_LAYER]:getAnchorPointInPoints()
    return sb.x + ap.x + sb.scale * (f.x - ap.x), sb.y + ap.y + sb.scale * (f.y - ap.y)
  end

  function e.camera(zoom, focus, frames, done)
    if not saved then
      saved = {}
      for _, name in ipairs(CAMERA_LAYERS) do
        local l = scene[name]
        local x, y = l:getPosition()
        saved[name] = {scale = l:getScale(), x = x, y = y}
      end
    end
    local fx, fy = savedPointInParent(points(focus)[1])
    local parentOfBattle = scene[BATTLE_LAYER]:getParent()
    local world = parentOfBattle:convertToWorldSpace(ccp(fx, fy))
    local stale = cameraDone
    cameraDone = nil
    local t = frames > 0 and seconds(frames) or 0
    for i, name in ipairs(CAMERA_LAYERS) do
      local l, s = scene[name], saved[name]
      stopCameraAction(name)
      local fp = l:getParent():convertToNodeSpace(world)
      local ap = l:getAnchorPointInPoints()
      -- Keeps the focus point fixed on screen: at zoom 1 the target is exactly the saved position.
      local tx, ty = s.x + (fp.x - (s.x + ap.x)) * (1 - zoom), s.y + (fp.y - (s.y + ap.y)) * (1 - zoom)
      if t <= 0 then
        l:setScale(s.scale * zoom)
        l:setPosition(ccp(tx, ty))
      else
        local action = CCSpawn:createWithTwoActions(CCScaleTo:create(t, s.scale * zoom), CCMoveTo:create(t, ccp(tx, ty)))
        cameraActions[name] = action
        l:runAction(action)
      end
    end
    if t > 0 then
      cameraDone = done
      e.delay(frames, function() if cameraDone == done then settleCamera() end end)
    end
    if stale then stale() end
    if t <= 0 then done() end
  end

  function e.resetCamera()
    if not saved then return end
    for _, name in ipairs(CAMERA_LAYERS) do
      local l, s = scene[name], saved[name]
      stopCameraAction(name)
      l:setScale(s.scale)
      l:setPosition(ccp(s.x, s.y))
    end
    saved, cameraActions = nil, {}
    settleCamera()
  end

  -- skip ---------------------------------------------------------------------------
  function e.watchSkip(cb) skipCb = cb end

  -- Stops the clock: called by the runner's cleanup (finish or Skip), after which nothing is pending.
  function e.unwatch()
    skipCb = nil
    if tickId then
      scheduler:unscheduleScriptEntry(tickId)
      tickId = nil
    end
  end

  -- Scheduled last: if anything above throws, no tick is left running (the runner's setup guard
  -- cannot unwatch an engine that was never returned).
  tickId = scheduler:scheduleScriptFunc(function(dt)
    if scene.m_clickFlag and skipCb then
      local f = skipCb
      skipCb = nil
      e.unwatch()
      return f()
    end
    clock.tick(dt)
  end, 0, false)

  return e
end

return E
