-- The runner prepends the per-run cfg table. All file reads are data, never Lua code.
local clock, seq, decision, sample, poll, briefingPoll = 0, 0, 0, -1, -1, 0
local state, mission, action, pulseFrame = "", "", nil, false
local charted, escorts, lastGoals = {}, {}, {}
local lastEvents = {}
local started, booted, atDebrief, tip, ended, quit = false, false, false, false, false, false
local nextTarget, nextShot, menuDue, selected, issued, lastView = 0, 0, 0, nil, nil, nil
local attempt, briefingGate, warp, supportRequested = 0, nil, nil, false
local compression, speedChange = cfg.speed, nil
local reinforcing = {}
local fired = {}
local goalNames = {[0]="failed", [1]="complete", [2]="incomplete"}
local objectTag = {}
local emptyObject = setmetatable({}, objectTag)
local logQueue, firstRecord, lastRecord, published = {}, 1, 0, 0
local retryAt, blockedSince, recordError, finishing = 0, nil, nil, false

local function stringJSON(s)
    return '"' .. s:gsub('[%z\1-\31\\"]', function(c)
        return string.format("\\u%04x", string.byte(c))
    end) .. '"'
end

local function json(v)
    local k = type(v)
    if k == "string" then return stringJSON(v) end
    if k == "nil" or (k == "number" and (v ~= v or math.abs(v) == math.huge)) then return "null" end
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
    if not f:isValid() then return false end
    local written = f:write(line .. "\n") == 1 and f:flush()
    f:close()
    if not written then recordError = "could not append to " .. file end
    return written
end

local function flushRecords(now)
    if now < retryAt or recordError then return end
    while firstRecord <= lastRecord do
        local entry = logQueue[firstRecord]
        if not entry.traced then entry.traced = append("trace.jsonl", entry.line) end
        if not entry.traced or (entry.id and not append("cockpit.jsonl", entry.line)) then
            blockedSince = blockedSince or now
            if now - blockedSince >= 5 then recordError = "record files stayed locked" end
            retryAt = now + 0.04
            return
        end
        if entry.id then published = entry.id end
        logQueue[firstRecord] = nil
        firstRecord = firstRecord + 1
        blockedSince = nil
    end
    firstRecord, lastRecord = 1, 0
end

local function record(kind, fields, public)
    if finishing or quit or recordError then return end
    if lastRecord - firstRecord >= 1023 then
        recordError = "record queue is full"
        return
    end
    local r = fields or {}
    r.kind, r.time, r.run = kind, math.floor(clock * 100 + 0.5) / 100, cfg.run
    r.mission, r.attempt = mission, attempt
    if public then seq = seq + 1; r.id = seq end
    lastRecord = lastRecord + 1
    logQueue[lastRecord] = {line=json(r), id=public and r.id or nil}
    if firstRecord == lastRecord then flushRecords(time.getCurrentTime():getSeconds()) end
end

local function post(event)
    ba.postGameEvent(ba.GameEvents[event])
end

local function finish(reason)
    if finishing or quit then return end
    if reason then record("error", {reason=reason}) end
    if not ended then record("ended", {}, true); ended = true end
    record("finished")
    finishing = true
end

local function breed(h)
    return h and h:isValid() and h:getBreedName() or ""
end

local function shipName(h)
    local kind = breed(h)
    return (kind == "Ship" or kind == "Wing") and h.Name or ""
end

local function displayName(h)
    local kind = breed(h)
    if kind == "Ship" or kind == "Wing" then return h:getDisplayString() end
    if kind == "Weapon" then return tostring(h.Class) end
    if kind == "Asteroid" then return "Asteroid" end
    return ""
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
    if action.verb == "order" and status ~= "complete" and hu.isCommMenuOpen() then
        send("SQUADMSG_MENU")
        menuDue = clock + 0.18
    end
    record("objective", {action=action.verb, decision=action.decision, status=status, reason=reason or ""}, true)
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
    if breed(other) == "Ship" and other:checkVisibility(ship) == 2 then
        return other
    end
    return nil
end

local function threatTarget(ship, threat)
    local other = ship.Target
    local kind = breed(other)
    if (threat == "asteroid" and kind == "Asteroid")
            or (threat == "bomb" and kind == "Weapon" and other.Class.Bomb and ship.Team:attacks(other.Team)) then
        return other
    end
    return nil
end

local function mentions(label, name)
    return (" " .. label:lower() .. " "):find(" " .. name:lower() .. " ", 1, true) ~= nil
end

local function matchesContact(other, name)
    return name == "" or name == "selected hostile" or name == "selected contact" or escorts[name] == other
        or mentions(displayName(other), name)
end

local function cycleControl(button, limit, interval, reason)
    if clock < nextTarget then return end
    if action.cycles >= limit then respond("blocked", reason); return end
    send(button)
    action.cycles = action.cycles + 1
    nextTarget = clock + interval
end

local function cargoRead(other)
    local name = shipName(other)
    return name ~= "" and not name:find('"', 1, true)
        and mn.evaluateSEXP('( is-cargo-known-delay 0 "' .. name .. '" )') or false
end

local function acquireContact(ship, wanted, hostile)
    local target = availableTarget(ship)
    if target and (not hostile or ship.Team:attacks(target.Team)) and matchesContact(target, wanted) then
        return target
    end
    local closest = hostile and (wanted == "" or wanted == "selected hostile")
    cycleControl(closest and "TARGET_NEXT_CLOSEST_HOSTILE" or "TARGET_NEXT",
                 64, closest and 0.8 or 0.35, "no eligible contact after targeting sweep")
    return nil
end

local function primaryView()
    local items = {}
    for i = 1, #mn.Goals do
        local g = mn.Goals[i]
        if g.isGoalValid and g.Type == "primary" then
            items[#items+1] = {name=g.Name, text=g.Message, status=goalNames[g.isGoalSatisfied] or "unknown"}
        end
    end
    return items
end

local function hullPercent(ship)
    return math.max(0, math.floor(100 * ship.HitpointsLeft / math.max(1, ship.Class.HitpointsMax) + 0.5))
end

local function bankWeapon(bank)
    local weapon = bank.WeaponClass
    return weapon and weapon:isValid() and weapon or nil
end

local function bankView(banks)
    local out = {}
    for i = 1, #banks do
        local bank = banks[i]
        local weapon = bankWeapon(bank)
        out[i] = {weapon=weapon and tostring(weapon) or "", armed=bank.Armed}
    end
    return out
end

local function description(ship, other)
    if not other then return "" end
    return ship.Team:attacks(other.Team) and "selected hostile" or "selected contact"
end

local function visibleEscort(label)
    if escorts[label] then return escorts[label] end
    for _, ship in pairs(escorts) do
        if ship:isValid() and displayName(ship) == label then return ship end
    end
end

local function glance(ship)
    local hud = hu.HUDDrawn and not hu.HUDDisabledExceptMessages
    local targetHUD = hud and hu.getHUDConfigShowStatus("Target monitor")
    local target = targetHUD and availableTarget(ship) or nil
    local threat = targetHUD and (threatTarget(ship, "bomb") or threatTarget(ship, "asteroid")) or nil
    local monitored = target or threat
    local sub = target and ship.TargetSubsystem
    local markers, escortList, escortStatus = setmetatable({}, objectTag), {}, {}
    for name in pairs(charted) do
        local marker = chartPosition(ship, name)
        if marker then markers[name] = math.floor(ship.Position:getDistance(marker.Position)) end
    end
    escorts = {}
    local escortCount = hud and hu.getHUDConfigShowStatus("Escort list") and #mn.EscortShips or 0
    for i = 1, escortCount do
        local other = mn.EscortShips[i]
        if other:isValid() and other:checkVisibility(ship) == 2 then
            local label = "Escort " .. i
            escorts[label] = other
            escortList[#escortList+1] = label
            escortStatus[#escortStatus+1] = {label=label, name=displayName(other), hull=hullPercent(other)}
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
    local current = monitored and {name=displayName(monitored), kind=breed(monitored)} or nil
    if target then
        current.cargo_read = cargoRead(target)
        current.speed = target.Physics.Velocity:getMagnitude()
    end
    if current and sub and sub:isValid() then
        current.subsystem = {name=sub.NameOnHUD, destroyed=sub.HitpointsLeft <= 0}
    end
    return {action=action and action.verb or "idle", target=description(ship, target),
            target_range=monitored and math.floor(ship.Position:getDistance(monitored.Position)) or -1,
            selected_target=current, escort_status=escortStatus, primary=primaryView(),
            markers=markers, escorts=escortList, hostiles=hostiles, partial_returns=partial,
            hull=hullPercent(ship), speed=ship.Physics.Velocity:getMagnitude(),
            banks={primary=bankView(ship.PrimaryBanks), secondary=bankView(ship.SecondaryBanks)},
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
    for i = 1, #ship.PrimaryBanks do
        local weapon = bankWeapon(ship.PrimaryBanks[i])
        primary[i] = weapon and weapon.Name or ""
    end
    for i = 1, #ship.SecondaryBanks do
        local weapon = bankWeapon(ship.SecondaryBanks[i])
        secondary[i] = weapon and weapon.Name or ""
    end
    record("loadout", {ship=ship.Class.Name, primary=primary, secondary=secondary,
                       difficulty=ba.getGameDifficulty(), campaign=mn.isInCampaign()})
end

local function evaluateCondition(condition)
    -- Lua's evaluator treats single exclamation marks as quotes.
    return mn.evaluateSEXP((condition:gsub("!", "!!")))
end

local function watchEvents()
    for _, name in ipairs(cfg.watch) do
        local status = "missing"
        if mn.Events[name]:isValid() then
            if evaluateCondition('( is-event-true-delay "' .. name .. '" 0 )') then status = "true"
            elseif evaluateCondition('( is-event-false-delay "' .. name .. '" 0 )') then status = "false"
            else status = "incomplete" end
        end
        if lastEvents[name] ~= status then
            record("event", {name=name, status=status})
            lastEvents[name] = status
        end
    end
end

local function readDecision()
    local f = cf.openFile("objective.txt", "r", "data/cache")
    if not f:isValid() then return end
    local content = f:read("*a") or ""
    f:close()
    local lines = {}
    for line in content:gmatch("([^\n]*)\n") do lines[#lines+1] = line:gsub("\r$", "") end
    local id, expiry = tonumber(lines[2]), tonumber(lines[7])
    if lines[1] ~= cfg.run or not id or not expiry or id <= decision or id > published then return end
    local options = {}
    if lines[10] == "2" then
        if tonumber(lines[11]) ~= attempt then return end
        for i = 12, #lines do
            local key, value = lines[i]:match("^(%a[%w_]*)=(.*)$")
            if not key then return end
            options[key] = value
        end
    elseif #lines ~= 8 and #lines ~= 9 then return end
    return {verb=lines[3], target=lines[4], recipient=lines[5], order=lines[6], expires=expiry,
            step=1, cycles=0, stop=lines[8], untilRadio=lines[9] or "", options=options}, id
end

local function startObjective(ship)
    local nextAction, id = readDecision()
    if not nextAction then return end
    if warp and (warp.started or warp.departed or (nextAction.verb == "jump" and not warp.warned)) then
        decision = id
        record("objective", {action=nextAction.verb, decision=id, status="received"}, true)
        record("objective", {action=nextAction.verb, decision=id, status="blocked", reason="warp pending"}, true)
        return
    end
    if nextAction.verb == "compression" then
        decision = id
        local requested = tonumber(nextAction.options.speed)
        record("objective", {action="compression", decision=id, status="received"}, true)
        if clock >= nextAction.expires or (requested ~= 1 and requested ~= 2 and requested ~= 4) then
            record("objective", {action="compression", decision=id, status="blocked", reason="expired or invalid"}, true)
            return
        end
        mn.runSEXP("( set-time-compression " .. requested * 100 .. " )")
        speedChange = {decision=id, speed=requested, wall=time.getCurrentTime():getSeconds(), sim=clock}
        record("speed_requested", {decision=id, speed=requested}, true)
        return
    end
    if action then respond("interrupted", "new objective") end
    decision, action = id, nextAction
    action.decision = id
    record("objective", {action=action.verb, decision=id, status="received", stop=action.stop}, true)
    if clock >= action.expires then respond("timeout", "expired before receipt"); return end
    if action.verb == "approach" or action.verb == "withdraw" then
        action.handle = chartPosition(ship, action.target)
        if not action.handle then respond("blocked", "destination unavailable") end
    elseif action.verb == "land" or action.verb == "set_speed" or action.verb == "match_speed" or action.verb == "fly_through"
            or action.verb == "face" then
        nextTarget = clock
    elseif action.verb == "escort" then
        action.handle = visibleEscort(action.target)
        if not action.handle or not action.handle:isValid() then respond("blocked", "escort unavailable") end
    elseif action.verb == "order" then
        action.menu = action.options.menu or "ships"
        local command = action.order:lower()
        if (action.menu == "ships" or action.menu == "wings")
                and (command:find("my target", 1, true) or command == "destroy subsystem") then
            action.handle = availableTarget(ship)
            if not action.handle then respond("blocked", "target unavailable"); return end
        end
        action.step = 0
    elseif action.verb == "engage" or action.verb == "inspect" or action.verb == "acquire"
            or action.verb == "select_subsystem" or action.verb == "select_bank" or action.verb == "intercept" then
        selected = nil
        fired = {}
        nextTarget, nextShot = clock, clock
        if action.verb == "select_subsystem" then
            action.handle = availableTarget(ship)
            if not action.handle then respond("blocked", "select a ship first") end
        end
    elseif action.verb == "jump" then
        warp = {decision=id, requested=clock, attempt=attempt}
        record("warp_request", {decision=id, markers=glance(ship).markers, start_timeout=cfg.warpStart,
                                departure_timeout=cfg.warpDeparture})
        goals("warp request", true)
        send("END_MISSION")
        respond("sent", "warp requested")
    elseif action.verb ~= "hold" then
        respond("blocked", "unknown objective")
    end
end

local function steer(ship, destination, stopAt, aim)
    local delta = (aim or destination.Position) - ship.Position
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
    if clock < menuDue or pulseFrame then return end
    if action.handle and action.handle ~= availableTarget(ship) then
        respond("blocked", "selected target changed"); return
    end
    if action.step == 0 then
        -- Restart at the root menu. A close and reopen require separate input frames.
        if not hu.isCommMenuOpen() then action.step = 1 end
        send("SQUADMSG_MENU")
        menuDue = clock + 0.18
        return
    end
    if not hu.isCommMenuOpen() then respond("blocked", "comm menu closed"); return end
    local group = action.menu
    local path = {group, action.recipient:lower(), action.order:lower()}
    if group == "support" then path = {action.order:lower()}
    elseif group == "reinforcements" then path[3] = nil end
    local want = path[action.step]
    if not want then return end
    local names, chosen = {}, nil
    for i = 1, #mn.CommItems do
        local item = mn.CommItems[i]
        if item:isValid() then
            names[#names+1] = {label=item.Name, enabled=item.Active}
            local label = item.Name:lower():gsub("&", "")
            if item.Active and (label == want or (want == "first available" and not chosen)) then chosen = item end
        end
    end
    record("comm_menu", {choices=names}, true)
    if not chosen then respond("blocked", "menu choice unavailable: " .. want); return end
    local label, final = chosen.Name, action.step == #path
    if not chosen:selectItem() then respond("blocked", "menu selection refused"); return end
    record("menu_selection", {label=label, menu=group}, true)
    if final and group == "reinforcements" then
        reinforcing[label:lower()] = label
        respond("complete", "reinforcement selected")
    elseif final and group == "support" then
        supportRequested = want ~= "abort rearm"
        respond("complete", "support command selected")
    elseif action then
        action.step = action.step + 1
    end
    menuDue = clock + 0.25
end

local function fireAt(ship, target, aim)
    local _, range, alignment = steer(ship, target, 1, aim)
    if clock < nextShot or alignment <= 0.96 then return end
    if action.options.fire ~= "secondary" then
        for i = 1, #ship.PrimaryBanks do
            local bank = ship.PrimaryBanks[i]
            local weapon = bankWeapon(bank)
            if bank.Armed and weapon and range <= math.min(1800, weapon.Range) then ship:firePrimary(); break end
        end
    end
    if action.options.fire ~= "primary" then
        for i = 1, #ship.SecondaryBanks do
            local bank = ship.SecondaryBanks[i]
            local weapon = bankWeapon(bank)
            if bank.Armed and weapon and bank.AmmoLeft > 0 and range <= math.min(1800, weapon.Range) then
                ship:fireSecondary(); break
            end
        end
    end
    nextShot = clock + 0.3
end

local function dot(a, b)
    return a.x*b.x + a.y*b.y + a.z*b.z
end

local function precision(ship)
    local ci = ba.getControlInfo()
    local speed = ship.Physics.Velocity:getMagnitude()
    local maximum = math.max(1, ship.Physics.VelocityMax.z)
    local verb = action.verb
    local within, evidence = false, {decision=action.decision, action=verb, speed=speed}
    if verb == "set_speed" then
        local desired = tonumber(action.options.speed_mps)
        if desired > maximum then respond("blocked", "requested speed exceeds available forward speed"); return end
        ci.ForwardCruise = desired/maximum
        within = math.abs(speed-desired) <= 1
    else
        local other = action.handle or chartPosition(ship, action.target) or acquireContact(ship, action.target, false)
        if not other then return end
        if not other:isValid() or other:checkVisibility(ship) ~= 2 then
            respond("blocked", "lost visual reference"); return
        end
        action.handle = other
        local delta = other.Position - ship.Position
        local range = delta:getMagnitude()
        local direction = delta:getNormalized()
        local relative = ship.Physics.Velocity - other.Physics.Velocity
        local offset = ship.Orientation:rotateVector(direction)
        local angle = math.deg(math.acos(math.min(1, math.max(-1, offset.z))))
        evidence.range, evidence.heading_error_deg, evidence.relative_speed = range, angle, relative:getMagnitude()
        if verb == "fly_through" then
            action.plane = action.plane or direction
            local remaining = dot(delta, action.plane)
            if remaining <= 0 then
                local lateral = math.sqrt(math.max(0,range*range-remaining*remaining))
                evidence.lateral = lateral
                record("navigation", evidence)
                if dot(relative, action.plane) > 0 and lateral <= (tonumber(action.options.radius_m) or 100) then
                    respond("complete", "crossed mark")
                else respond("blocked", "missed crossing") end
                return
            end
            steer(ship, other, 0, other.Position + action.plane*math.max(0, 80-remaining))
        elseif verb == "face" then
            steer(ship, other, 0)
            ci.ForwardCruise = 0
            within = angle <= (tonumber(action.options.tolerance_deg) or 5)
        elseif verb == "match_speed" then
            local v = other.Physics.Velocity
            local targetSpeed = v:getMagnitude()
            if targetSpeed > maximum+1 then respond("blocked", "reference is receding too fast"); return end
            local radius = tonumber(action.options.standoff_m) or range
            if math.abs(range-radius) > 30 then
                steer(ship, other, 0)
                ci.ForwardCruise = math.min(1, math.max(0, (dot(v,direction)+(range-radius)*0.35)/maximum))
            else
                if targetSpeed > 1 then steer(ship, other, 0, ship.Position+v) end
                ci.ForwardCruise = targetSpeed/maximum
                within = evidence.relative_speed < 2
            end
        else
            local radius = tonumber(action.options.standoff_m)
            local distance = range-radius
            steer(ship, other, 0)
            -- Allow the engines to coast down before the requested radius.
            local closing = math.max(0, dot(relative, direction))
            local braking = closing * 1.6
            evidence.closing, evidence.braking_distance = closing, braking
            local desired = math.max(0, math.min(maximum, (distance-braking)*0.4))
            ci.ForwardCruise = offset.z > 0.7 and desired/maximum or 0
            within = math.abs(distance) < 10 and speed < 4
            if distance <= -10 and speed < 4 then respond("blocked", "inside requested radius"); return end
        end
    end
    if clock >= (action.measure or 0) then
        record("navigation", evidence)
        action.measure = clock+0.25
    end
    if within then
        action.stable = action.stable or clock
        if clock-action.stable >= 0.5 then respond("complete", "within tolerance") end
    else action.stable = nil end
end

local function land(ship)
    local threshold = action.step == 2
    local name = threshold and action.options.centerline or action.target
    local other = action.handle or chartPosition(ship, name) or visibleEscort(name) or acquireContact(ship, name, false)
    if not other then return end
    if not other:isValid() or other:checkVisibility(ship) ~= 2 then
        respond("blocked", "wave off: lost reference"); return
    end
    action.handle = other
    local ci = ba.getControlInfo()
    local delta = other.Position - ship.Position
    local speed = ship.Physics.Velocity:getMagnitude()
    local vmax = math.max(1, ship.Physics.VelocityMax.z)
    local _, range, cosine = steer(ship, other, 0)
    local angle = math.deg(math.acos(math.min(1, math.max(-1, cosine))))
    local direction = delta:getNormalized()
    local drift = dot(other.Physics.Velocity, direction)
    local relative = dot(ship.Physics.Velocity, direction)-drift
    local limit = threshold and (tonumber(action.options.speed_mps) or 35) or vmax
    local desired = math.min(limit, math.max(0, drift+(range-55)*0.4))
    if angle > (threshold and 12 or 35) then desired = 0 end
    if clock >= (action.measure or 0) then
        record("navigation", {decision=action.decision, action="land", reference=name, step=action.step,
               range=range, speed=speed, closing=relative, heading_error_deg=angle})
        action.measure = clock+0.2
    end
    if threshold and (range < 55 or (range < 180 and (angle > 20 or speed > 40))) then
        ci.ForwardCruise = 0
        respond("blocked", "wave off: unsafe speed, alignment or overshoot"); return
    end
    if not threshold and range < 110 and speed < 24 then
        action.step, action.handle, action.cycles, nextTarget = 2, nil, 0, clock
        record("approach_mark", {decision=action.decision, range=range, speed=speed}, true)
        desired = 0
    end
    ci.ForwardCruise = math.min(1, desired/vmax)
end

local function navigate(ship)
    if action.verb == "approach" and action.options.standoff_m then precision(ship); return end
    local other = action.handle
    local escort = action.verb == "escort"
    if not other:isValid() or other:checkVisibility(ship) ~= 2 then
        respond("blocked", "contact lost"); return
    end
    local standoff = tonumber(action.options.standoff_m) or 450
    local matching = escort and action.options.match_speed == "true"
    local arrived, range, alignment = steer(ship, other, matching and 1 or (escort and standoff or 240))
    if matching and alignment > 0.55 then
        local direction = (other.Position - ship.Position):getNormalized()
        local speed = other.Physics.Velocity
        local closing = speed.x * direction.x + speed.y * direction.y + speed.z * direction.z
        local cruise = (closing + (range - standoff) * 0.35) / math.max(1, ship.Physics.VelocityMax.z)
        ba.getControlInfo().ForwardCruise = math.max(0, math.min(1, cruise))
    end
    if arrived and not escort then respond("complete", "marker reached") end
end

local function acquireBomb(ship)
    local target = threatTarget(ship, "bomb")
    if not target then cycleControl("TARGET_NEXT_BOMB", 5, 0.35, "no eligible bomb target") end
    return target
end

local function targetOrInspect(ship)
    local target
    local selector = action.options.selector
    if selector == "reticle" then
        if action.step == 1 then
            send("TARGET_SHIP_IN_RETICLE")
            action.step, nextTarget = 2, clock + 0.2
            return
        end
        if clock < nextTarget then return end
        target = availableTarget(ship) or threatTarget(ship, "asteroid") or threatTarget(ship, "bomb")
        if not target then respond("blocked", "no eligible reticle target"); return end
    elseif selector == "bomb" then
        target = acquireBomb(ship)
    else
        target = acquireContact(ship, action.target, false)
    end
    if not target then return end
    if action.verb == "acquire" then
        record("target_selected", {name=displayName(target), target_kind=breed(target)}, true)
        respond("complete", "target acquired")
    elseif cargoRead(target) then
        record("inspection", {target=displayName(target), cargo_read=true,
                              target_speed=target.Physics.Velocity:getMagnitude()}, true)
        respond("complete", "cargo displayed on the HUD")
    else
        local _, range, alignment = steer(ship, target, 1)
        local standoff = math.max(105, target.Radius + 57)
        local ci = ba.getControlInfo()
        if range <= standoff then ci.ForwardCruise = 0
        elseif range < standoff + 350 and alignment > 0.55 then
            ci.ForwardCruise = math.min(0.65, (range - standoff) / 260 + 0.07)
        end
    end
end

local function selectSubsystem(ship)
    if availableTarget(ship) ~= action.handle then respond("blocked", "selected ship changed"); return end
    local subsystem = ship.TargetSubsystem
    if subsystem and subsystem:isValid() and mentions(subsystem.NameOnHUD, action.target) then
        record("subsystem_selected", {target=displayName(action.handle), name=subsystem.NameOnHUD}, true)
        respond("complete", "subsystem selected")
    else
        cycleControl("TARGET_NEXT_SUBOBJECT", math.max(1, #action.handle), 0.3, "subsystem unavailable on target")
    end
end

local function selectBank(ship)
    local primary = action.options.bank == "primary"
    local banks = primary and ship.PrimaryBanks or ship.SecondaryBanks
    local wanted, available = action.options.weapon:lower(), false
    for i = 1, #banks do
        local bank = banks[i]
        local weapon = bankWeapon(bank)
        if weapon and (tostring(weapon):lower() == wanted or weapon.Name:lower() == wanted) then
            available = true
            if bank.Armed then
                record("bank_selected", {bank=action.options.bank, weapon=tostring(weapon)}, true)
                respond("complete", "weapon bank armed")
                return
            end
        end
    end
    if not available then respond("blocked", "weapon unavailable on this ship")
    else
        cycleControl(primary and "CYCLE_NEXT_PRIMARY" or "CYCLE_SECONDARY",
                     2 * #banks, 0.3, "weapon bank could not be armed")
    end
end

local function intercept(ship)
    local threat = action.options.threat
    local target = threatTarget(ship, threat)
    if selected and selected ~= target then respond("blocked", "threat no longer selected"); return end
    if not target then
        if threat == "asteroid" then respond("blocked", "no HUD-acquired asteroid")
        else acquireBomb(ship) end
        return
    end
    if not selected then
        selected = target
        record("threat_acquired", {name=displayName(target), threat=threat}, true)
    end
    fireAt(ship, target)
end

local function engage(ship)
    local target
    if selected then target = availableTarget(ship)
    else target = acquireContact(ship, action.target, true) end
    if selected and selected ~= target then respond("blocked", "target changed"); return end
    if not target or not ship.Team:attacks(target.Team) then return end
    if not selected then
        selected = target
        local subsystem = ship.TargetSubsystem
        if subsystem and subsystem:isValid() then action.subsystem = subsystem end
        record("acquired", {target="selected hostile"}, true)
        record("target_readback", {target=shipName(target)})
    end
    local subsystem = action.subsystem
    if subsystem and not subsystem:isValid() then respond("blocked", "subsystem lost"); return end
    if subsystem and subsystem.HitpointsLeft <= 0 then
        record("subsystem_destroyed", {target=displayName(target), name=subsystem.NameOnHUD}, true)
        respond("complete", "subsystem destroyed"); return
    end
    fireAt(ship, target, subsystem and subsystem.WorldPosition or nil)
end

local handlers = {
    land=land, face=precision, set_speed=precision, match_speed=precision, fly_through=precision,
    approach=navigate, withdraw=navigate, escort=navigate, order=commandWingman,
    acquire=targetOrInspect, inspect=targetOrInspect, select_subsystem=selectSubsystem,
    select_bank=selectBank, intercept=intercept, engage=engage
}

local function fly(ship)
    local ci = ba.getControlInfo()
    ci.Heading, ci.Pitch, ci.Bank, ci.Forward, ci.ForwardCruise = 0, 0, 0, 0, 0
    if not action then return end
    if clock >= action.expires then respond("timeout", "objective deadline"); return end
    local handler = handlers[action.verb]
    if handler then handler(ship) end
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
            record("message_state", {name=hv.Name, text=hv.Message, markers=glance(ship).markers})
            goals("radio", true)
        end
    end
end)
for hook, kind in pairs({["On Ship Arrive"]="arrival", ["On Ship Depart"]="departure", ["On Ship Death"]="death"}) do
    local event = kind
    engine.addHook(hook, function()
        local other = hv.Ship
        local name = shipName(other)
        record(event, {name=name})
        if event == "arrival" and breed(other) == "Ship" then
            local ship = selfShip()
            for key, label in pairs(reinforcing) do
                if mentions(displayName(other), label) or mentions(name, label) then
                    record("reinforcement_arrived", {recipient=label},
                           ship:isValid() and other:checkVisibility(ship) == 2)
                    reinforcing[key] = nil
                end
            end
        elseif event == "departure" and warp and name == cfg.player[mission] then
            warp.departed = clock
            record("warp_departed", {decision=warp.decision}, true)
        end
    end)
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
    local hit, weapon = hv.Ship, hv.Weapon
    if started and hit and hit:isValid() and weapon and weapon:isValid() and weapon.Parent == selfShip() then
        local class = weapon.Class
        if class and class:isValid() then
            record("weapon_hit", {shooter=cfg.player[mission], target=shipName(hit), weapon=class.Name})
        end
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
local nativeOrders = {
    SQUAD_MESSAGE_ATTACK_TARGET="ORDER_ATTACK", SQUAD_MESSAGE_PROTECT_TARGET="ORDER_GUARD",
    SQUAD_MESSAGE_DISABLE_TARGET="ORDER_DISABLE", SQUAD_MESSAGE_DISARM_TARGET="ORDER_DISARM",
    SQUAD_MESSAGE_IGNORE_TARGET="ORDER_IGNORE_NEW", SQUAD_MESSAGE_CAPTURE_TARGET="ORDER_DOCK",
    SQUAD_MESSAGE_FORMATION="ORDER_FORM_ON_WING", SQUAD_MESSAGE_COVER_ME="ORDER_GUARD",
    SQUAD_MESSAGE_ENGAGE_ENEMY="ORDER_ATTACK_ANY", SQUAD_MESSAGE_DEPART="ORDER_DEPART",
    SQUAD_MESSAGE_STAY_NEAR_ME="ORDER_STAY_NEAR", SQUAD_MESSAGE_STAY_NEAR_TARGET="ORDER_STAY_NEAR",
    SQUAD_MESSAGE_KEEP_SAFE_DIST="ORDER_KEEP_SAFE_DISTANCE"
}
local ordersTargetingSender = {SQUAD_MESSAGE_FORMATION=true, SQUAD_MESSAGE_COVER_ME=true,
                               SQUAD_MESSAGE_STAY_NEAR_ME=true}
local targetlessOrders = {SQUAD_MESSAGE_DEPART=true, SQUAD_MESSAGE_ENGAGE_ENEMY=true,
                          SQUAD_MESSAGE_KEEP_SAFE_DIST=true}

engine.addHook("On HUD Comm Order Issued", function()
    local recipient = hv.Recipient:get()
    local sender, name, command = shipName(hv.Sender), shipName(recipient), tostring(hv.Order)
    local target = ordersTargetingSender[command] and sender or shipName(hv.Target)
    if targetlessOrders[command] then target = "" end
    record("order_issued", {sender=sender, recipient=name, target=target, order=command})
    local members = {}
    local kind = breed(recipient)
    if kind == "Ship" then
        members[name] = recipient
    elseif kind == "Wing" then
        for i = 1, #recipient do
            local member = recipient[i]
            local memberName = shipName(member)
            if memberName ~= "" and memberName ~= sender then members[memberName] = member end
        end
    end
    local expected = nativeOrders[command]
    if expected and next(members) then
        issued = {recipient=name, members=members, target=target, command=command, expected=expected, time=clock}
    end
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
    if clock - issued.time > 4 then issued = nil; return end
    for name, ship in pairs(issued.members) do
        if not ship:isValid() then
            issued.members[name] = nil
        else
            for i = 1, #ship.Orders do
                local order = ship.Orders[i]
                local orderType = tostring(order:getType())
                if orderType:gsub("_TACTICAL$", "") == issued.expected and shipName(order.Target) == issued.target then
                    record(issued.expected == "ORDER_ATTACK" and "assigned_order" or "recipient_order",
                           {recipient=issued.recipient, member=name, target=issued.target,
                            order=orderType, command=issued.command})
                    issued.members[name] = nil
                    break
                end
            end
        end
    end
    if not next(issued.members) then issued = nil end
end

local function gameplay()
    clock = mn.getMissionTime()
    if pulseFrame then ba.getControlInfo().clearLuaButtonInfo(); pulseFrame = false end
    if warp and warp.departed then return end
    local ship = selfShip()
    if not ship:isValid() then return end
    if not started then
        started = true
        ba.setControlMode(LUA_FULL_CONTROLS)
        ba.setButtonControlMode(LUA_ADDITIVE_BUTTON_CONTROL)
        compression, speedChange = cfg.speed, nil
        mn.runSEXP("( set-time-compression " .. cfg.speed * 100 .. " )")
        loadout(ship)
        record("sortie_started", {campaign=mn.isInCampaign()}, true)
    end
    if warp then
        local departing = ship:isDepartingWarp()
        if not warp.started and departing then
            warp.started = clock
            record("warp_started", {decision=warp.decision, late=warp.warned or false}, true)
        elseif not warp.started and not warp.warned and clock-warp.requested >= cfg.warpStart then
            warp.warned = true
            record("objective", {action="jump", decision=warp.decision, status="unconfirmed",
                   reason="No warp start observed. Reassess the cockpit before retrying."}, true)
        elseif warp.started and not departing and clock-warp.started > 1 then
            record("objective", {action="jump", decision=warp.decision, status="interrupted",
                   reason="Warp stopped before a confirmed departure"}, true)
            warp = nil
        elseif warp.started and not warp.slow and clock-warp.started >= cfg.warpDeparture then
            warp.slow = true
            record("objective", {action="jump", decision=warp.decision, status="unconfirmed",
                   reason="Warp started without a confirmed departure"}, true)
        end
    end
    if supportRequested and ship:isDocked() then
        supportRequested = false
        record("support_docked", {}, true)
    end
    if clock >= sample then
        if speedChange then
            local wall = time.getCurrentTime():getSeconds() - speedChange.wall
            if wall >= 1 then
                local measured = (clock-speedChange.sim) / wall
                local ok = math.abs(measured-speedChange.speed) < speedChange.speed * 0.3
                if ok then compression = speedChange.speed end
                record("objective", {action="compression", decision=speedChange.decision, observed=measured,
                       requested=speedChange.speed, wall_seconds=wall, status=ok and "complete" or "blocked"}, true)
                speedChange = nil
            end
        end
        lastView = glance(ship)
        lastView.compression = compression
        if warp and warp.warned and not warp.started then lastView.warp_retry_ready = true end
        record("cockpit", lastView, true)
        -- Post-flight map only. Keep absolute coordinates out of the public record.
        local p = ship.Position
        record("position", {position={p.x, p.y, p.z}})
        goals("flight", false)
        watchEvents()
        sample = clock + cfg.sampleSeconds
    end
    if clock >= poll then startObjective(ship); poll = clock + 0.1 end
    verifyOrder()
    if not warp or not warp.started then fly(ship) end
    if clock >= cfg.limit then
        record("case_timeout", {reason="mission-time deadline"})
        finish()
    end
end

local function commitBriefing()
    local result = tostring(ui.Briefing.commitToMission())
    if result ~= "COMMIT_SUCCESS" then finish("Briefing commit failed: " .. result) end
end

local function launchFromBriefing(now)
    if not briefingGate or now < briefingPoll then return end
    briefingPoll = now + 0.1
    local nextAction, id = readDecision()
    if not nextAction or id ~= briefingGate or nextAction.verb ~= "launch" then return end
    briefingGate, decision = nil, id
    record("objective", {action="launch", decision=id, status="received", stop=nextAction.stop}, true)
    commitBriefing()
    if not quit then record("objective", {action="launch", decision=id, status="complete"}, true) end
end

local function inventory()
    local uiLoadout = ui.ShipWepSelect
    local ships, weapons, slots = setmetatable({}, objectTag), setmetatable({}, objectTag), {}
    local wanted = cfg.inventory or {ships={}, weapons={}}
    local player = uiLoadout.Loadout_Ships[1]
    local first = uiLoadout.Loadout_Wings[1][1]
    local function collect(classes, pool, names, items, isShip)
        local filter = {}
        for _, name in ipairs(names) do filter[name] = true end
        if isShip and cfg.nextShip ~= "" then filter[cfg.nextShip] = true end
        for i = 1, #classes do
            local item = classes[i]
            if filter[item.Name] then
                local spare = pool[i]
                local equipped = isShip and player.ShipClassIndex == i or false
                if not isShip then
                    for j = 1, #player.Weapons do
                        if player.Weapons[j] == i then equipped = true end
                    end
                end
                local ok, unlocked = pcall(function() return item.AllowedInCampaign end)
                local value = {spares=spare, equipped=equipped}
                if ok and type(unlocked) == "boolean" then
                    value.unlocked = unlocked
                    local locked = (isShip and first.isShipLocked) or (not isShip and first.isWeaponLocked)
                    if spare then value.available = unlocked and (equipped or (not locked and spare > 0)) end
                end
                items[item.Name] = value
            end
        end
    end
    collect(tb.ShipClasses, uiLoadout.Ship_Pool, wanted.ships, ships, true)
    collect(tb.WeaponClasses, uiLoadout.Weapon_Pool, wanted.weapons, weapons, false)
    for i = 1, #uiLoadout.Loadout_Ships do
        local slot = uiLoadout.Loadout_Ships[i]
        if slot.ShipClassIndex > 0 then
            local entry = uiLoadout.Loadout_Wings[math.floor((i-1)/4)+1][(i-1)%4+1]
            local banks = {}
            for j=1,#slot.Weapons do banks[j]=slot.Weapons[j] end
            slots[#slots+1] = {slot=i, ship=tb.ShipClasses[slot.ShipClassIndex].Name,
                               ship_locked=entry.isShipLocked, weapons_locked=entry.isWeaponLocked, banks=banks}
        end
    end
    record("inventory", {ships=ships, weapons=weapons, slots=slots})
    return ships, weapons
end

local function selections(ships, weapons)
    for kind, pool in pairs({selectable_ship=ships, selectable_weapon=weapons}) do
        for name, item in pairs(pool) do
            record(kind, {name=name, spares=item.spares, equipped=item.equipped,
                          unlocked=item.unlocked, available=item.available})
        end
    end
end

local function atBriefing()
    mission = mn.getMissionFilename():lower():gsub("%.fs2$", "")
    if not cfg.playthrough and (atDebrief or cfg.resume) then
        local ships, weapons = inventory()
        record("handoff", {mission=mission, campaign=mn.isInCampaign(), pool=ships})
        selections(ships, weapons)
        finish()
        return
    end
    attempt = attempt + 1
    clock, sample, poll, briefingPoll, decision = 0, -1, -1, 0, seq
    charted, escorts, lastGoals, lastEvents = {}, {}, {}, {}
    action, selected, issued, lastView = nil, nil, nil, nil
    started, atDebrief, pulseFrame = false, false, false
    nextTarget, nextShot, menuDue = 0, 0, 0
    warp, supportRequested, fired, reinforcing = nil, false, {}, {}
    if cfg.campaign then
        local ships, weapons = inventory()
        if cfg.playthrough then selections(ships, weapons) end
    end
    if cfg.routes and cfg.routes[mission] then
        local count = (cfg.counts[mission] or 0) + 1
        cfg.counts[mission] = count
        local policy = cfg.routes[mission][math.min(count, 2)]
        cfg.warpStart, cfg.warpDeparture = policy.warpStart, policy.warpDeparture
        cfg.limit, cfg.watch, cfg.sampleSeconds, cfg.nextShip =
            policy.limit, policy.watch, policy.sampleSeconds, policy.nextShip
    end
    local brief = ui.Briefing.getBriefing()
    for i = 1, #brief do
        local txt = brief[i].Text
        local markers = (cfg.charts[mission] or {})[txt] or {}
        record("briefing", {text=txt, markers=markers}, true)
        for _, name in ipairs(markers) do charted[name] = true end
    end
    for i = 1, #ui.Briefing.Objectives do
        local goal = ui.Briefing.Objectives[i]
        if goal.isGoalValid and goal.Type ~= "bonus" then
            record("briefed_goal", {text=goal.Message, type=goal.Type}, true)
        end
    end
    if cfg.playthrough then
        record("briefing_ready", {campaign=mn.isInCampaign()}, true)
        briefingGate = seq
    else commitBriefing() end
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
    if action and action.verb == "land" then respond("complete", "native debrief reached; verify recovery goal") end
    ba.setControlMode(NORMAL_CONTROLS)
    ba.getControlInfo().clearLuaButtonInfo()
    ba.setButtonControlMode(NORMAL_BUTTON_CONTROLS)
    record("last_cockpit", {view=lastView or emptyObject})
    goals("debrief", true)
    local stages = ui.Debriefing.getDebriefing()
    for i = 1, #stages do
        if (cfg.safeStages[mission] or {})[i] then
            if stages[i]:checkVisible() then record("stage", {index=i, text=stages[i].Text}) end
        else
            record("uninspected_stage", {index=i})
        end
    end
    local mustReplay = ui.Debriefing.mustReplay()
    if warp then record("warp_debrief", {decision=warp.decision}, true); warp = nil end
    if cfg.playthrough then
        local gate = cfg.advance[mission]
        if gate then record("campaign_advance", {condition=gate, satisfied=evaluateCondition(gate)}) end
        record("mission_debrief", {campaign=mn.isInCampaign(), must_replay=mustReplay, primary=primaryView()}, true)
        started = false
    else
        record("debrief", {campaign=mn.isInCampaign(), must_replay=mustReplay})
        record("ended", {}, true)
        ended = true
    end
    if cfg.campaign then
        if mustReplay then ui.Debriefing.replayMission(true)
        else ui.Debriefing.acceptMission(true) end
    else finish() end
end

engine.addHook("On Frame", function()
    if quit then return end
    local now = time.getCurrentTime():getSeconds()
    flushRecords(now)
    if recordError or (finishing and firstRecord > lastRecord) then
        if recordError then ba.println("FATAL ERROR: NeuralFS recorder " .. recordError) end
        quit = true
        post("GS_EVENT_QUIT_GAME")
        return
    end
    if finishing then return end
    local s = ba.getCurrentGameState().Name
    if s ~= state then
        state = s
        record("state", {name=s})
        if s == "GS_STATE_DEATH_DIED" or s == "GS_STATE_DEATH_BLEW_UP" then
            warp = nil
            record("pilot_lost", {view=lastView or emptyObject})
            finish()
        elseif s == "GS_STATE_INITIAL_PLAYER_SELECT" then
            if #ui.PilotSelect.enumeratePilots() == 0 then ui.PilotSelect.createPilot("NfsPilot", false) end
            ui.PilotSelect.selectPilot("NfsPilot", false)
        elseif s == "GS_STATE_MAIN_MENU" and cfg.campaign and not booted then
            booted = true
            post("GS_EVENT_NEW_CAMPAIGN")
        elseif cfg.playthrough and ((s == "GS_STATE_MAIN_MENU" and atDebrief) or s == "GS_STATE_END_OF_CAMPAIGN") then
            record("campaign_terminal", {state=s}, true)
            finish()
        elseif s == "GS_STATE_FICTION_VIEWER" then
            post("GS_EVENT_START_BRIEFING")
        elseif s == "GS_STATE_CMD_BRIEF" then post("GS_EVENT_START_BRIEFING")
        elseif s == "GS_STATE_BRIEFING" then atBriefing()
        elseif s == "GS_STATE_DEBRIEF" then debrief() end
    end
    if finishing then return end
    if s == "GS_STATE_GAME_PLAY" then gameplay()
    elseif s == "GS_STATE_BRIEFING" then launchFromBriefing(now) end
end, {}, function() return cfg.campaign and ba.getCurrentGameState().Name == "GS_STATE_DEBRIEF" end)
