-- SAHHT: status bar above a unit's health bar. The server sends a `status` frame {src, icons = {{key, count}, ...}}
-- whenever a unit's buffs, debuffs, controls or damage over time change; `st_<key>.png` comes from tools/status_icon_art/.
local SHHHT_ICON = 18
local SHHHT_ICON_GAP = 2
local SHHHT_ICON_MAX = 6

-- The live animation table of unit `id` (attack side 0-4, defence side 100+), or nil.
function game_battle_scene.shhhtLiveAnim(self,id)
    if id < 100 then return self.m_AtkAnims[id + 1] end
    return self.m_DfdAnims[id - 99]
end

-- A count at the top-left corner of the icon centred on (x, y), white on a black shadow.
local function shhhtCountLabel(node,x,y,count)
    for _,layer in ipairs({{0.7,-0.7,ccc3(0,0,0)},{0,0,ccc3(255,255,255)}}) do
        local label = CCLabelTTF:create(tostring(count),TYPE_FACE_TABLE.Arial_BoldMT,9)
        label:setColor(layer[3])
        label:setAnchorPoint(ccp(0,1))
        label:setPosition(x - SHHHT_ICON * 0.5 + 1 + layer[1],y + SHHHT_ICON * 0.5 - 1 + layer[2])
        node:addChild(label)
    end
end

function game_battle_scene.shhhtDrawStatus(self,tab,icons)
    local hpBg = tab.shhhtHpBg
    if hpBg == nil then return end
    if tab.shhhtStatus == nil then
        tab.shhhtStatus = CCNode:create()
        hpBg:addChild(tab.shhhtStatus)
    end
    local node = tab.shhhtStatus
    node:removeAllChildrenWithCleanup(true)
    local shown = #icons
    if shown > SHHHT_ICON_MAX then shown = SHHHT_ICON_MAX - 1 end
    local slots = shown + (#icons > shown and 1 or 0)
    local step = SHHHT_ICON + SHHHT_ICON_GAP
    local bgSize = hpBg:getContentSize()
    local x0 = (bgSize.width - (slots * step - SHHHT_ICON_GAP)) * 0.5 + SHHHT_ICON * 0.5
    local y = bgSize.height + SHHHT_ICON * 0.5 + 1
    for i = 1,shown do
        local icon = CCSprite:create("st_" .. tostring(icons[i][1]) .. ".png")
        if icon ~= nil then
            icon:setScale(SHHHT_ICON / icon:getContentSize().width)
            icon:setPosition(x0 + (i - 1) * step,y)
            node:addChild(icon)
            if icons[i][2] > 1 then shhhtCountLabel(node,x0 + (i - 1) * step,y,icons[i][2]) end
        end
    end
    if slots > shown then
        local more = CCLabelTTF:create("+" .. tostring(#icons - shown),TYPE_FACE_TABLE.Arial_BoldMT,10)
        more:setPosition(x0 + shown * step,y)
        node:addChild(more)
    end
end

-- A purely visual frame: a drawing failure must never stall the playback.
function game_battle_scene.shhhtStatusFunc(self,param)
    local tab = self:shhhtLiveAnim(param.src)
    if tab == nil then return end
    local ok,err = pcall(self.shhhtDrawStatus,self,tab,param.icons or {})
    if not ok then cclog("SHHHT status bar failed: " .. tostring(err)) end
end

