-- The runner prepends the per-run cfg table. All file reads are data, never Lua code.
local clock, seq, decision, sample, poll = 0, 0, 0, -1, -1
local state, mission, action, pulseFrame = "", "", nil, false
local charted, escorts, lastGoals = {}, {}, {}
local lastEvents = {}
local started, booted, atDebrief, tip, ended, quit = false, false, false, false, false, false
local nextTarget, nextShot, menuDue, selected, issued, lastView = 0, 0, 0, nil, nil, nil
local fired = {}
local goalNames = {[0]="failed", [1]="complete", [2]="incomplete"}
local objectTag = {}

local function stringJSON(s)
    return '"' .. s:gsub('[%z\1-\31\\"]', function(c)
        return string.format("\\u%04x", string.byte(c))
    end) .. '"'
end

local function json(v)
    local k = type(v)
    if k == "string" then return stringJSON(v) end
    if k ~= "table" then return tostring(v) end
    local items = {}
    if (next(v) == nil and getmetatable(v) ~= objectTag) or v[1] ~= nil then
        for _, item in ipairs(v) do items[#items+1] = json(item) end
        return "[" .. table.concat(items, ",") .. "]"
    end
    for key, value in pairs(v) do items[#items+1] = stringJSON(key) .. ":" .. json(value) end
    return "{" .. table.concat(items, ",") .. "}"
end

local function append(file, line)
    local f = cf.openFile(file, "a", "data/cache")
    if f:isValid() then f:write(line .. "\n"); f:close() end
end

local function record(kind, fields, public)
    if quit then return end
    local r = fields or {}
    r.kind, r.time, r.run = kind, math.floor(clock * 100 + 0.5) / 100, cfg.run
    if public then seq = seq + 1; r.id = seq end
    local line = json(r)
    append("trace.jsonl", line)
    if public then append("cockpit.jsonl", line) end
end

local function post(event)
    ba.postGameEvent(ba.GameEvents[event])
end

local function finish(reason)
    if quit then return end
    if reason then record("error", {reason=reason}) end
    if not ended then record("ended", {}, true); ended = true end
    record("finished")
    quit = true
    post("GS_EVENT_QUIT_GAME")
end

local function shipName(h)
    return h and h:isValid() and h.Name or ""
end

local function selfShip()
    return mn.Ships[cfg.player[mission] or ""]
end

local function send(button)
    ba.getControlInfo().useButtonControl(-1, button)
    pulseFrame = true
    record("input", {button=button})
end

local function respond(status, reason)
    if not action then return end
    if action.verb == "order" and status ~= "complete" and #mn.CommItems > 0 then send("SQUADMSG_MENU") end
    record("objective", {action=action.verb, decision=decision, status=status, reason=reason or ""}, true)
    action = nil
end

local function chartPosition(ship, name)
    if not charted[name] then return nil end
    local marker = mn.Ships[name]
    if marker:isValid() and marker.Class.Type.Name:lower() == "navbuoy" and marker:checkVisibility(ship) == 2 then
        return marker
    end
    return nil
end

local function availableTarget(ship)
    local other = ship.Target
    if other and other:isValid() and other:getBreedName() == "Ship" and other:checkVisibility(ship) == 2 then
        return other
    end
    return nil
end

local function description(ship, other)
    if not other then return "" end
    return ship.Team:attacks(other.Team) and "selected hostile" or "selected contact"
end

local function glance(ship)
    local target = availableTarget(ship)
    local markers, escortList = setmetatable({}, objectTag), {}
    for name in pairs(charted) do
        local marker = chartPosition(ship, name)
        if marker then markers[name] = math.floor(ship.Position:getDistance(marker.Position)) end
    end
    escorts = {}
    local hud = hu.HUDDrawn and not hu.HUDDisabledExceptMessages
    local escortCount = hud and hu.getHUDConfigShowStatus("Escort list") and #mn.EscortShips or 0
    for i = 1, escortCount do
        local other = mn.EscortShips[i]
        if other:isValid() and other:checkVisibility(ship) == 2 then
            local label = "Escort " .. i
            escorts[label] = other
            escortList[#escortList+1] = label
        end
    end
    local partial, hostiles = 0, 0
    -- Restrict unselected returns to short radar range. Expose no names or world positions.
    if hud and hu.getHUDConfigShowStatus("radar") then
        for i = 1, #mn.Ships do
            local other = mn.Ships[i]
            if other:isValid() and ship.Position:getDistance(other.Position) <= 2000 then
                local vis = other:checkVisibility(ship)
                if vis == 1 then partial = partial + 1
                elseif vis == 2 and ship.Team:attacks(other.Team) then hostiles = hostiles + 1 end
            end
        end
    end
    local ammo = {}
    for i = 1, #ship.SecondaryBanks do ammo[i] = ship.SecondaryBanks[i].AmmoLeft end
    return {action=action and action.verb or "idle", target=description(ship, target),
            target_range=target and math.floor(ship.Position:getDistance(target.Position)) or -1,
            markers=markers, escorts=escortList, hostiles=hostiles, partial_returns=partial,
            hull=math.max(0, math.floor(100 * ship.HitpointsLeft / math.max(1, ship.Class.HitpointsMax) + 0.5)),
            directive_lines=hu.getDirectiveLines(), secondary_ammo=ammo}
end

local function goals(phase, force)
    for i = 1, #mn.Goals do
        local g = mn.Goals[i]
        local value = goalNames[g.isGoalSatisfied] or "unknown"
        if force or lastGoals[g.Name] ~= value then
            record("goal", {name=g.Name, status=value, phase=phase})
            lastGoals[g.Name] = value
        end
    end
end

local function loadout(ship)
    local primary, secondary = {}, {}
    for i = 1, #ship.PrimaryBanks do primary[i] = ship.PrimaryBanks[i].WeaponClass.Name end
    for i = 1, #ship.SecondaryBanks do secondary[i] = ship.SecondaryBanks[i].WeaponClass.Name end
    record("loadout", {ship=ship.Class.Name, primary=primary, secondary=secondary,
                       difficulty=ba.getGameDifficulty(), campaign=mn.isInCampaign()})
end

local function watchEvents()
    for _, name in ipairs(cfg.watch) do
        local status = "missing"
        if mn.Events[name]:isValid() then
            if mn.evaluateSEXP('( is-event-true-delay "' .. name .. '" 0 )') then status = "true"
            elseif mn.evaluateSEXP('( is-event-false-delay "' .. name .. '" 0 )') then status = "false"
            else status = "incomplete" end
        end
        if lastEvents[name] ~= status then
            record("event", {name=name, status=status})
            lastEvents[name] = status
        end
    end
end

local function startObjective(ship)
    local f = cf.openFile("objective.txt", "r", "data/cache")
    if not f:isValid() then return end
    local content = f:read("*a") or ""
    f:close()
    local lines = {}
    for line in content:gmatch("([^\n]*)\n") do lines[#lines+1] = line:gsub("\r$", "") end
    local id, expiry = tonumber(lines[2]), tonumber(lines[7])
    if (#lines ~= 8 and #lines ~= 9) or lines[1] ~= cfg.run or not id or not expiry or id <= decision or id > seq then return end
    if action then respond("interrupted", "new objective") end
    decision = id
    action = {verb=lines[3], target=lines[4], recipient=lines[5], order=lines[6], expires=expiry,
              step=1, stop=lines[8], untilRadio=lines[9] or ""}
    record("objective", {action=action.verb, decision=id, status="received", stop=action.stop}, true)
    if clock >= expiry then respond("timeout", "expired before receipt"); return end
    if action.verb == "approach" or action.verb == "withdraw" then
        action.handle = chartPosition(ship, action.target)
        if not action.handle then respond("blocked", "destination unavailable") end
    elseif action.verb == "escort" then
        action.handle = escorts[action.target]
        if not action.handle then respond("blocked", "escort unavailable") end
    elseif action.verb == "order" then
        action.handle = availableTarget(ship)
        if action.order:lower():find("my target", 1, true) and not action.handle then
            respond("blocked", "target unavailable"); return
        end
        send("SQUADMSG_MENU")
        menuDue = clock + 0.18
    elseif action.verb == "engage" then
        selected = nil
        fired = {}
        nextTarget = clock
    elseif action.verb == "jump" then
        record("warp_request", {markers=glance(ship).markers})
        goals("warp request", true)
        send("END_MISSION")
        respond("sent", "warp requested")
    elseif action.verb ~= "hold" then
        respond("blocked", "unknown objective")
    end
end

local function steer(ship, destination, stopAt)
    local delta = destination.Position - ship.Position
    local distance = delta:getMagnitude()
    if distance < stopAt then return true, distance, 1 end
    local offset = ship.Orientation:rotateVector(delta:getNormalized())
    local heading = math.atan2(offset.x, offset.z)
    local pitch = -math.atan2(offset.y, math.sqrt(offset.x*offset.x + offset.z*offset.z))
    local ci = ba.getControlInfo()
    ci.Heading = math.max(-1, math.min(1, heading * 2))
    ci.Pitch = math.max(-1, math.min(1, pitch * 2))
    ci.Bank = math.max(-0.3, math.min(0.3, -heading * 0.25))
    ci.ForwardCruise = offset.z > 0.55 and 1 or 0.2
    return false, distance, offset.z
end

local function commandWingman(ship)
    if clock < menuDue then return end
    if action.handle and action.handle ~= availableTarget(ship) then
        respond("blocked", "selected target changed"); return
    end
    local names, chosen = {}, nil
    local want = ({"ships", action.recipient:lower(), action.order:lower()})[action.step]
    if not want then return end
    for i = 1, #mn.CommItems do
        local item = mn.CommItems[i]
        if item:isValid() then
            names[#names+1] = {label=item.Name, enabled=item.Active}
            local label = item.Name:lower():gsub("&", "")
            if item.Active and (label == want or (want == "first available" and not chosen)) then chosen = item end
        end
    end
    record("comm_menu", {choices=names}, true)
    if not chosen then
        respond("blocked", "menu choice unavailable: " .. want)
    else
        local label = chosen.Name
        if chosen:selectItem() then
            record("menu_selection", {label=label}, true)
            if action then action.step = action.step + 1 end
        else respond("blocked", "menu selection refused") end
    end
    menuDue = clock + 0.25
end

local function fly(ship)
    local ci = ba.getControlInfo()
    ci.Heading, ci.Pitch, ci.Bank, ci.Forward, ci.ForwardCruise = 0, 0, 0, 0, 0
    if not action then return end
    if clock >= action.expires then respond("timeout", "objective deadline"); return end
    if action.verb == "approach" or action.verb == "withdraw" or action.verb == "escort" then
        local other = action.handle
        if not other:isValid() or other:checkVisibility(ship) ~= 2
                or (action.verb == "escort" and escorts[action.target] ~= other) then
            respond("blocked", "contact lost"); return
        end
        local arrived = steer(ship, other, action.verb == "escort" and 450 or 240)
        if arrived and action.verb ~= "escort" then respond("complete", "marker reached") end
    elseif action.verb == "order" then
        commandWingman(ship)
    elseif action.verb == "engage" then
        local target = availableTarget(ship)
        if not target or not ship.Team:attacks(target.Team) then
            if selected then respond("blocked", "target lost"); return end
            if clock >= nextTarget then send("TARGET_NEXT_CLOSEST_HOSTILE"); nextTarget = clock + 0.8 end
            return
        end
        if selected and selected ~= target then respond("blocked", "target changed"); return end
        if not selected then
            selected = target
            record("acquired", {target="selected hostile"}, true)
            record("target_readback", {target=shipName(target)})
        end
        local _, range, alignment = steer(ship, target, 1)
        if clock >= nextShot and alignment > 0.96 then
            for i = 1, #ship.PrimaryBanks do
                local bank = ship.PrimaryBanks[i]
                if bank.Armed and range <= math.min(1800, bank.WeaponClass.Range) then ship:firePrimary(); break end
            end
            for i = 1, #ship.SecondaryBanks do
                local bank = ship.SecondaryBanks[i]
                if bank.Armed and bank.AmmoLeft > 0 and range <= math.min(1800, bank.WeaponClass.Range) then
                    ship:fireSecondary(); break
                end
            end
            nextShot = clock + 0.3
        end
    end
end

engine.addHook("On Message Received", function()
    if started and not ended then
        record("radio", {sender=hv.SenderString, text=hv.Message}, true)
        if action and action.untilRadio ~= "" and hv.Message:lower():find(action.untilRadio:lower(), 1, true) then
            respond("interrupted", "received stop message")
        end
        record("message_id", {name=hv.Name})
        local ship = selfShip()
        if ship:isValid() then
            record("message_state", {name=hv.Name, markers=glance(ship).markers})
            goals("radio", true)
        end
    end
end)
for hook, kind in pairs({["On Ship Arrive"]="arrival", ["On Ship Depart"]="departure", ["On Ship Death"]="death"}) do
    local event = kind
    engine.addHook(hook, function() record(event, {name=shipName(hv.Ship)}) end)
end
for hook, kind in pairs({["On Primary Fire"]="primary_fire", ["On Secondary Fire"]="secondary_fire"}) do
    local event = kind
    engine.addHook(hook, function()
        if started and shipName(hv.User) == cfg.player[mission] then
            record(event, {shooter=shipName(hv.User), target=shipName(hv.Target)})
            if not fired[event] then
                fired[event] = true
                record("fired", {bank=event == "primary_fire" and "primary" or "secondary"}, true)
            end
        end
    end)
end
engine.addHook("On Weapon Collision", function()
    if started and hv.Ship and hv.Ship:isValid() and hv.Weapon.Parent == selfShip() then
        record("weapon_hit", {shooter=cfg.player[mission], target=shipName(hv.Ship), weapon=hv.Weapon.Class.Name})
    end
end)
engine.addHook("On Mission Goal Status Changed", function()
    record("goal", {name=hv.Name, status=hv.State and "complete" or "failed", phase="change"})
end)
engine.addHook("On Mission About To End", function()
    if started and not ended then
        local ship = selfShip()
        if ship:isValid() then record("departure_state", {markers=glance(ship).markers}) end
        goals("leaving", true)
    end
end)
engine.addHook("On HUD Comm Order Issued", function()
    local recipient = hv.Recipient:get()
    issued = {ship=recipient, target=shipName(hv.Target), command=tostring(hv.Order), time=clock}
    record("order_issued", {sender=shipName(hv.Sender), recipient=shipName(recipient),
                            target=issued.target, order=tostring(hv.Order)})
    if action and action.verb == "order" then respond("complete", "comm order issued") end
end)
engine.addHook("On Dialog Init", function()
    if hv.IsDeathPopup then return end
    tip = tostring(hv.Text):find("NEW USER TIP", 1, true) ~= nil
    if not tip then record("error", {reason="Unexpected game dialog: " .. tostring(hv.Text)}) end
end)
engine.addHook("On Dialog Frame", function() if tip then hv.Submit(2) end end, {}, function() return tip end)
engine.addHook("On Dialog Close", function() tip = false end)

local function verifyOrder()
    if not issued then return end
    if clock - issued.time > 4 or not issued.ship:isValid() then issued = nil; return end
    for i = 1, #issued.ship.Orders do
        local order = issued.ship.Orders[i]
        local orderType = tostring(order:getType())
        local matchingAttack = issued.command == "SQUAD_MESSAGE_ATTACK_TARGET" and orderType == "ORDER_ATTACK"
        if shipName(order.Target) == issued.target and (matchingAttack or issued.command ~= "SQUAD_MESSAGE_ATTACK_TARGET") then
            record(matchingAttack and "assigned_order" or "recipient_order",
                   {recipient=shipName(issued.ship), target=issued.target, order=orderType, command=issued.command})
            issued = nil
            break
        end
    end
end

local function gameplay()
    clock = mn.getMissionTime()
    if pulseFrame then ba.getControlInfo().clearLuaButtonInfo(); pulseFrame = false end
    local ship = selfShip()
    if not ship:isValid() then return end
    if not started then
        started = true
        ba.setControlMode(LUA_FULL_CONTROLS)
        ba.setButtonControlMode(LUA_ADDITIVE_BUTTON_CONTROL)
        if cfg.speed ~= 1 then mn.runSEXP("( set-time-compression " .. cfg.speed * 100 .. " )") end
        loadout(ship)
    end
    if clock >= sample then
        lastView = glance(ship)
        record("cockpit", lastView, true)
        goals("flight", false)
        watchEvents()
        sample = clock + cfg.sampleSeconds
    end
    if clock >= poll then startObjective(ship); poll = clock + 0.1 end
    verifyOrder()
    fly(ship)
    if clock >= cfg.limit then
        record("case_timeout", {reason="mission-time deadline"})
        finish()
    end
end

local function atBriefing()
    mission = mn.getMissionFilename():lower():gsub("%.fs2$", "")
    if atDebrief or cfg.resume then
        local pool, playerSlot = setmetatable({}, objectTag), ui.ShipWepSelect.Loadout_Ships[1].ShipClassIndex
        for i = 1, #tb.ShipClasses do
            local sc = tb.ShipClasses[i]
            if cfg.nextShip ~= "" and sc.Name == cfg.nextShip then
                pool[sc.Name] = {spares=ui.ShipWepSelect.Ship_Pool[i], equipped=playerSlot == i,
                                 unlocked=sc.AllowedInCampaign}
            end
        end
        record("handoff", {mission=mission, campaign=mn.isInCampaign(), pool=pool})
        for name, ship in pairs(pool) do
            record("selectable_ship", {name=name, spares=ship.spares, equipped=ship.equipped,
                   unlocked=ship.unlocked, available=ship.unlocked and (ship.equipped or ship.spares > 0)})
        end
        finish()
        return
    end
    local brief = ui.Briefing.getBriefing()
    for i = 1, #brief do
        local txt = brief[i].Text
        record("briefing", {text=txt}, true)
        for _, name in ipairs((cfg.charts[mission] or {})[txt] or {}) do charted[name] = true end
    end
    for i = 1, #ui.Briefing.Objectives do
        local goal = ui.Briefing.Objectives[i]
        if goal.isGoalValid and goal.Type ~= "bonus" then
            record("briefed_goal", {text=goal.Message, type=goal.Type}, true)
        end
    end
    local result = tostring(ui.Briefing.commitToMission())
    if result ~= "COMMIT_SUCCESS" then finish("Briefing commit failed: " .. result) end
end

-- acceptMission/replayMission close the scripting debrief themselves. Own its
-- entire lifecycle in campaign mode so the retail UI cannot close it twice.
if cfg.campaign then
    engine.addHook("On State Start", function()
        if hv.NewState.Name == "GS_STATE_DEBRIEF" then ui.Debriefing.initDebriefing() end
    end, {}, function() return hv.NewState.Name == "GS_STATE_DEBRIEF" end)
    engine.addHook("On State End", function() end, {},
        function() return hv.OldState.Name == "GS_STATE_DEBRIEF" end)
end

local function debrief()
    atDebrief = true
    ba.setControlMode(NORMAL_CONTROLS)
    ba.getControlInfo().clearLuaButtonInfo()
    ba.setButtonControlMode(NORMAL_BUTTON_CONTROLS)
    record("last_cockpit", {view=lastView or {}})
    goals("debrief", true)
    local stages = ui.Debriefing.getDebriefing()
    for i = 1, #stages do
        if (cfg.safeStages[mission] or {})[i] then
            if stages[i]:checkVisible() then record("stage", {index=i, text=stages[i].Text}) end
        else
            record("uninspected_stage", {index=i})
        end
    end
    record("debrief", {campaign=mn.isInCampaign(), must_replay=ui.Debriefing.mustReplay()})
    record("ended", {}, true)
    ended = true
    if cfg.campaign then
        if ui.Debriefing.mustReplay() then ui.Debriefing.replayMission(true)
        else ui.Debriefing.acceptMission(true) end
    else finish() end
end

engine.addHook("On Frame", function()
    local s = ba.getCurrentGameState().Name
    if quit then return end
    if s ~= state then
        state = s
        record("state", {name=s})
        if s == "GS_STATE_DEATH_DIED" or s == "GS_STATE_DEATH_BLEW_UP" then
            record("pilot_lost", {view=lastView or {}})
            finish()
        elseif s == "GS_STATE_INITIAL_PLAYER_SELECT" then
            if #ui.PilotSelect.enumeratePilots() == 0 then ui.PilotSelect.createPilot("NfsPilot", false) end
            ui.PilotSelect.selectPilot("NfsPilot", false)
        elseif s == "GS_STATE_MAIN_MENU" and cfg.campaign and not booted then
            booted = true
            post("GS_EVENT_NEW_CAMPAIGN")
        elseif s == "GS_STATE_FICTION_VIEWER" then
            post("GS_EVENT_START_BRIEFING")
        elseif s == "GS_STATE_CMD_BRIEF" then post("GS_EVENT_START_BRIEFING")
        elseif s == "GS_STATE_BRIEFING" then atBriefing()
        elseif s == "GS_STATE_DEBRIEF" then debrief() end
    end
    if s == "GS_STATE_GAME_PLAY" then gameplay() end
end, {}, function() return cfg.campaign and ba.getCurrentGameState().Name == "GS_STATE_DEBRIEF" end)
