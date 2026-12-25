-- DGAI Bridge: in-process game state + actions over file IPC (no input simulation).
local PF = require("PukeyFramework")
local LOCALAPPDATA = (os.getenv("LOCALAPPDATA") or ""):gsub("\\", "/")
local DIR = LOCALAPPDATA .. "/DGAI/"
local STATE = DIR .. "state.json"
local CMDS = DIR .. "commands.txt"
local LOGF = DIR .. "lua.log"
local LOG_LAST = 0
local function log(msg)
    local f = io.open(LOGF, "a")
    if f then f:write(os.date("%H:%M:%S ") .. tostring(msg) .. "\n"); f:close() end
end
log("DGAI loading")
local GODDESS_MODE = false
local GODDESS_TARGET = nil
local GODDESS_ORDER = nil
local GODDESS_TARGET_OBJ = nil
local GODDESS_ORDER_OBJS = nil
local PENDING_INTERACT = nil
local objname, getf, call, ftext
local function nav_btn_visible(o)
    local v = false
    pcall(function() v = o:IsVisible() == true end)
    return v
end
local function press_visible_text(text)
    local n = 0
    local all = PF.Conn.FindAll("UINavComponent")
    for _, o in ipairs(all) do
        if PF.Conn.IsValid(o) and nav_btn_visible(o) then
            local txt = ftext(getf(o, "NavText")) or ftext(getf(o, "Text")) or ""
            if txt ~= "" and string.find(txt, text, 1, true) then
                local ok, r = pcall(function() return o.OnPressed:Broadcast() end)
                log(string.format("uipress '%s' on '%s' -> %s %s", text, tostring(txt), tostring(ok), tostring(r)))
                n = n + 1
            end
        end
    end
    return n
end
local function request_skip()
    local n = 0
    for _, sk in ipairs(PF.Conn.FindAll("BCS_SkipButton")) do
        if PF.Conn.IsValid(sk) and nav_btn_visible(sk) then
            local ok, r = pcall(function() return call(sk, "BCS_OnSkipRequested") end)
            log("skip BCS_OnSkipRequested -> " .. tostring(ok) .. " " .. tostring(r))
            local ok2, r2 = pcall(function() return call(sk, "RequestSkip", "DGAI") end)
            log("skip RequestSkip -> " .. tostring(ok2) .. " " .. tostring(r2))
            n = n + 1
        end
    end
    if n == 0 then n = press_visible_text("跳过") end
    if n == 0 then
        local cs = PF.Conn.FindFirst("BCS_ChobiComicSkipSubsystem")
        if PF.Conn.IsValid(cs) then
            local ok, r = pcall(function() return call(cs, "RequestSkip") end)
            log("skip ChobiComicSkipSubsystem.RequestSkip -> " .. tostring(ok) .. " " .. tostring(r))
            if ok then n = 1 end
        else log("skip ChobiComicSkipSubsystem not found") end
    end
    return n
end
local function install_bridge_hooks()
    local function raw(x)
        if x == nil then return nil end
        local ok, v = pcall(function() return x:get() end)
        if ok then return v end
        return x
    end
    local god_fake = {}
    local function god_free(gg)
        return PF.Conn.IsValid(gg) and not PF.Conn.IsValid(getf(gg, "SelectedBy")) and PF.Conn.IsValid(getf(gg, "DrinkData"))
    end
    local function god_pick_target()
        if GODDESS_ORDER_OBJS then
            for _, gg in ipairs(GODDESS_ORDER_OBJS) do
                if god_free(gg) then return gg end
            end
        end
        if PF.Conn.IsValid(GODDESS_TARGET_OBJ) and god_free(GODDESS_TARGET_OBJ) then return GODDESS_TARGET_OBJ end
        return nil
    end
    local function post(ctx, handler, playerArg, bartenderArg)
        local ok, err = pcall(function()
            -- 还原 pre-hook 时临时标记为“已被玩家选中”的杯子，避免影响后续结算
            local player = raw(playerArg) or PF.Game.GetPlayer()
            for _, gg in ipairs(god_fake) do
                if PF.Conn.IsValid(gg) then
                    local okA = pcall(function() gg.SelectedBy = nil end)
                    if not okA then pcall(function() gg:Deselect() end) end
                end
            end
            god_fake = {}
            local glasses = PF.Game.GetGlasses()
            local b = raw(bartenderArg) or PF.Game.GetBartender()
            local bname = objname(b)
            log("HOOK BartenderSelectGlass post mode=" .. tostring(GODDESS_MODE) .. " target=" .. tostring(GODDESS_TARGET) .. " bartender=" .. tostring(bname))
            for i, g in ipairs(glasses) do
                local sel = getf(g, "SelectedBy")
                local sn = objname(sel)
                log(string.format("  glass[%d] sel=%s empty=%s", i-1, tostring(sn), tostring(getf(g, "empty"))))
            end
        end)
        if not ok then log("HOOK post error: " .. tostring(err)) end
    end
    local pre = function(ctx, handler, playerArg, bartenderArg)
        local ok, err = pcall(function()
            if not GODDESS_MODE then return end
            local target = god_pick_target()
            if not PF.Conn.IsValid(target) then return end
            local player = raw(playerArg) or PF.Game.GetPlayer()
            god_fake = {}
            for _, gg in ipairs(PF.Game.GetGlasses()) do
                if gg ~= target and PF.Conn.IsValid(gg) and not PF.Conn.IsValid(getf(gg, "SelectedBy")) then
                    local okA = pcall(function() gg.SelectedBy = player end)
                    if okA then god_fake[#god_fake + 1] = gg end
                end
            end
            log("HOOK SelectGlass pre mark=" .. tostring(#god_fake) .. " target=" .. tostring(objname(target)))
        end)
        if not ok then log("HOOK pre error: " .. tostring(err)) end
    end
    local ok, id, pid = pcall(RegisterHook, "/Script/Bacchus.BCS_BartenderSelectGlassAlgorithmDataAsset:SelectGlass", pre, post)
    local r = id
    log("hook BCS_BartenderSelectGlassAlgorithmDataAsset -> " .. tostring(ok) .. " " .. tostring(r))
    local redirecting = false
    local function gpre(ctx, selectorArg)
    end
    local function gpost(ctx, selectorArg)
        local ok2, err = pcall(function()
            local g = ctx:get()
            local sel = raw(selectorArg)
            local sn = objname(sel) or ""
            log("HOOK Glass.Select post sel=" .. sn .. " glass=" .. tostring(getf(g, "GlassLabel")))
            if redirecting or not GODDESS_MODE then return end
            if not GODDESS_ORDER_OBJS and not GODDESS_TARGET_OBJ then return end
            local isBart = false
            if sn:find("BP_BT", 1, true) or sn:find("Bartender", 1, true) then isBart = true end
            if not isBart then return end
            local bart = sel
            local glasses = PF.Game.GetGlasses()
            if isBart then
                log("GODPOST mode=" .. tostring(GODDESS_MODE) .. " orderN=" .. tostring(GODDESS_ORDER_OBJS and #GODDESS_ORDER_OBJS or -1) .. " targetObj=" .. tostring(GODDESS_TARGET_OBJ ~= nil))
                for oi, gg in ipairs(GODDESS_ORDER_OBJS or {}) do
                    local okA, s2 = pcall(function() return getf(gg, "SelectedBy") end)
                    local okB, em = pcall(function() return getf(gg, "empty") end)
                    log("  order " .. oi .. " same=" .. tostring(gg == g) .. " sel=" .. tostring(s2) .. " nil=" .. tostring(s2 == nil) .. " empty=" .. tostring(em) .. " valid=" .. tostring(PF.Conn.IsValid(gg)))
                end
            end
            local target, targetIdx = nil, nil
            if GODDESS_ORDER_OBJS then
                for oi, gg in ipairs(GODDESS_ORDER_OBJS) do
                    if PF.Conn.IsValid(gg) and gg ~= g then
                        local s2 = getf(gg, "SelectedBy")
                        local drink2 = getf(gg, "DrinkData")
                        if not PF.Conn.IsValid(s2) and PF.Conn.IsValid(drink2) then target = gg; targetIdx = oi - 1; break end
                    end
                end
            elseif PF.Conn.IsValid(GODDESS_TARGET_OBJ) and GODDESS_TARGET_OBJ ~= g then
                local s2 = getf(GODDESS_TARGET_OBJ, "SelectedBy")
                local drink2 = getf(GODDESS_TARGET_OBJ, "DrinkData")
                if not PF.Conn.IsValid(s2) and PF.Conn.IsValid(drink2) then target = GODDESS_TARGET_OBJ; targetIdx = (GODDESS_TARGET or 1) - 1 end
            end
            if not PF.Conn.IsValid(target) or target == g then return end
            redirecting = true
            local okD, rD = pcall(function() g:Deselect() end)
            local okS, rS = pcall(function() target:Select(bart) end)
            redirecting = false
            log(string.format("HOOK Glass.Select redirect %s -> target %s deselect=%s/%s select=%s/%s", objname(g), tostring(targetIdx), tostring(okD), tostring(rD), tostring(okS), tostring(rS)))
        end)
        if not ok2 then log("HOOK Glass.Select post error: " .. tostring(err)) end
    end
    local okG, gid, gpid = pcall(RegisterHook, "/Script/Bacchus.BCS_Glass:Select", gpre, gpost)
    log("hook BCS_Glass:Select -> " .. tostring(okG) .. " " .. tostring(gid) .. " " .. tostring(gpid))
end
ftext = function(v)
    if v == nil then return nil end
    local ok, s = pcall(function() return v:ToString() end)
    if ok and s ~= nil then return tostring(s) end
    ok, s = pcall(function() return tostring(v) end)
    return ok and s or nil
end
local function arr_items(arr)
    local out = {}
    if arr == nil then return out end
    local ok, n = pcall(function() return arr:GetArrayNum() end)
    if ok and type(n) == "number" then
        for i = 1, n do
            local okE, e = pcall(function() return arr[i] end)
            if okE then out[#out+1] = e end
        end
    end
    return out
end
objname = function(o)
    if o == nil then return nil end
    local ok, s = pcall(function() return o:GetFullName() end)
    return ok and tostring(s) or nil
end
getf = function(o, k)
    local ok, v = pcall(function() return o[k] end)
    if ok then return v end
    ok, v = pcall(function() return PF.Values.Get(o, k) end)
    if ok then return v end
    return nil
end
call = function(o, name, ...)
    local args = table.pack(...)
    local ok, r = pcall(function() return PF.Conn.Call(o, name, table.unpack(args, 1, args.n)) end)
    if not ok then return false, tostring(r) end
    return r
end
local function get_choice_lists()
    local out = {}
    local list = PF.Conn.FindAll("BCS_ChoiceListWidget")
    for _, w in ipairs(list) do
        if PF.Conn.IsValid(w) then
            local vis = false
            pcall(function() vis = w:IsVisible() == true end)
            local choices = {}
            local arr = getf(w, "PreviewChoices")
            for _, e in ipairs(arr_items(arr)) do
                local t = ftext(e)
                if t then choices[#choices+1] = t end
            end
            if vis or #choices > 0 then
                out[#out+1] = { w = w, visible = vis, choices = choices }
            end
        end
    end
    return out
end
local function visible_handchoice_widget()
    local list = PF.Conn.FindAll("BCS_HandChoiceWidget")
    for _, w in ipairs(list) do
        if PF.Conn.IsValid(w) then
            local vis = false
            pcall(function() vis = w:IsVisible() == true end)
            if vis then return w end
        end
    end
    return nil
end
local function get_handchoice()
    local hw = visible_handchoice_widget()
    if not PF.Conn.IsValid(hw) then return nil end
    local vis = true
    return { w = hw, visible = vis, left = ftext(getf(hw, "Text_Left")) or "", right = ftext(getf(hw, "Text_Right")) or "", money = getf(hw, "UseMoney") == true, money_count = getf(hw, "UseMoneyCount") or 0 }
end
local function card_list(player, prog)
    local out = {}
    local pItems = arr_items(getf(prog, "CurrentSkillItems"))
    for _, data in ipairs(pItems) do
        if PF.Conn.IsValid(data) then
            local nm = ftext(getf(data, "ItemName")) or ("card_" .. tostring(getf(data, "SkillItemID")))
            out[#out+1] = {
                index = #out,
                name = nm,
                level = 1,
                required = getf(data, "RequiredAlcohol") or 0,
                kind = "hand",
                need_glass = getf(data, "bRequiresUnopenedGlass") == true,
                id = getf(data, "SkillItemID"),
                sealed = getf(data, "bIsSealed") == true,
                facedown = getf(data, "bIsFaceDown") == true,
            }
        end
    end
    if #out > 0 then return out end
    local items = PF.Conn.FindAll("BCS_SkillItem")
    for _, item in ipairs(items) do
        if PF.Conn.IsValid(item) then
            local data = getf(item, "SkillItemData")
            if PF.Conn.IsValid(data) then
                local nm = ftext(getf(data, "ItemName")) or ("card_" .. tostring(getf(data, "SkillItemID")))
                out[#out+1] = {
                    index = #out,
                    name = nm,
                    level = 1,
                    required = getf(data, "RequiredAlcohol") or 0,
                    kind = "skill",
                    need_glass = getf(data, "bRequiresUnopenedGlass") == true,
                    id = getf(data, "SkillItemID"),
                    sealed = getf(data, "bIsSealed") == true,
                    facedown = getf(data, "bIsFaceDown") == true,
                }
            end
        end
    end
    if #out == 0 then
        local skill = getf(player, "DrinkerSkill")
        if PF.Conn.IsValid(skill) then
            for i, ranked in ipairs(arr_items(getf(skill, "ActiveSkills"))) do
                local sd = getf(ranked, "SkillData")
                local name = sd and ftext(getf(sd, "SkillName")) or nil
                local rk = getf(ranked, "Rank") or 0
                local typ = sd and getf(sd, "SkillType") or nil
                local need = sd and (getf(sd, "bForceMoveToSelectGlass") == true) or false
                out[#out+1] = { index = i-1, name = name or ("card_" .. tostring(i-1)), level = (tonumber(rk) or 0) + 1, kind = typ, need_glass = need }
            end
        end
    end
    return out
end
local function glass_list(sub, include_hidden)
    local out = {}
    local glasses = PF.Game.GetGlasses()
    for i, g in ipairs(glasses) do
        local entry = { index = i-1, known = false, opened = false, empty = true }
        local known = getf(g, "bIsKnownToPlayer") == true
        local opened = getf(g, "bIsOpenedToPlayer") == true
        entry.known = known; entry.opened = opened
        local sel = getf(g, "SelectedBy")
        entry.selected = PF.Conn.IsValid(sel) and objname(sel) or nil
        local drink = getf(g, "DrinkData")
        if PF.Conn.IsValid(drink) then
            entry.empty = false
            local nm = ftext(getf(drink, "DrinkName")) or ""
            local alc = getf(drink, "Alcohol") or 0
            local final = getf(drink, "FinalAlcohol") or 0
            local special = getf(drink, "bIsSpecial") == true
            local mult = 1
            pcall(function() local e = g.EffectToDrink; if e and e.Multiplier then mult = e.Multiplier end end)
            local eff = alc
            local okB, b = pcall(function() return sub:GetBlessedAlcohol(drink) end)
            if okB and type(b) == "number" and b > 0 then eff = b elseif final ~= 0 then eff = final end
            if mult > 0 then eff = math.floor(eff * mult + 0.5) end
            if getf(drink, "bAlcoholFollowsBartender") == true then
                local bs = PF.Game.ReadStatus(PF.Game.GetBartenderStatus()); if bs then eff = bs.alcohol end
            end
            if known or opened or include_hidden then
                entry.name = nm; entry.alcohol = eff
            else
                entry.name = nil; entry.alcohol = nil
            end
            entry.true_name = nm
            entry.special = special; entry.mult = mult
            entry.true_alcohol = eff
        end
        out[#out+1] = entry
    end
    return out
end
local function build_state()
    local st = { ok = false, ts = os.time() }
    local sub = PF.Game.GetMainSubsystem()
    local prog = PF.Game.GetProgressSubsystem()
    local player = PF.Game.GetPlayer()
    local bart = PF.Game.GetBartender()
    if not (PF.Conn.IsValid(sub) and PF.Conn.IsValid(player)) then return st end
    st.ok = true
    local okR, rn = pcall(function() return sub:GetCurrentRoundNumber() end)
    st.round = (okR and tonumber(rn)) or getf(prog, "CurrentRound") or 0
    st.level = getf(prog, "CurrentGameLevel") or 0
    st.coins = getf(prog, "CurrentCoins") or 0
    st.turn_raw = getf(sub, "CurrentTurn") or 0
    st.phase_raw = getf(sub, "CurrentPhase") or 0
    st.hand_limit = getf(prog, "BaseHandLimit") or 0
    st.femme = PF.Game.ReadStatus(PF.Game.GetBartenderStatus()) or {}
    st.you = PF.Game.ReadStatus(PF.Game.GetPlayerStatus()) or {}
    local hand = card_list(player, prog)
    st.hand_count = #hand; st.hand = hand
    local draft = {}
    local dr = getf(sub, "PlayerDrinkHand")
    for i, d in ipairs(arr_items(dr)) do
        if PF.Conn.IsValid(d) then
            local alc = getf(d, "Alcohol") or 0
            local final = getf(d, "FinalAlcohol") or 0
            local eff = alc
            local okB, b = pcall(function() return sub:GetBlessedAlcohol(d) end)
            if okB and type(b) == "number" and b > 0 then eff = b elseif final ~= 0 then eff = final end
            draft[#draft+1] = { index = i-1, name = ftext(getf(d, "DrinkName")) or "", alcohol = eff, tp = getf(d, "TP") or 0, special = getf(d, "bIsSpecial") == true, id = getf(d, "DrinkID") or 0 }
        end
    end
    st.draft = draft
    -- 草稿三瓶可能是场景中的 ABCS_Drink 演员（而不是 PlayerDrinkHand）
    st.drink_actors = {}
    local actors = PF.Conn.FindAll("BCS_Drink")
    for i, a in ipairs(actors) do
        if PF.Conn.IsValid(a) then
            local d = getf(a, "DrinkData")
            local nm, alc, fin = "", nil, nil
            if PF.Conn.IsValid(d) then
                nm = ftext(getf(d, "DrinkName")) or ""
                alc = getf(d, "Alcohol"); fin = getf(d, "FinalAlcohol")
                local okB, b = pcall(function() return sub:GetBlessedAlcohol(d) end)
                if okB and type(b) == "number" and b > 0 then alc = b elseif fin and fin ~= 0 then alc = fin end
            end
            st.drink_actors[#st.drink_actors+1] = { i = i, name = nm, alcohol = alc, final = fin, actor = objname(a), data = objname(d) }
        end
    end
    local played = {}
    for _, d in ipairs(arr_items(getf(sub, "PlayerDrinksPlayedThisRound"))) do
        if PF.Conn.IsValid(d) then played[#played+1] = ftext(getf(d, "DrinkName")) or "" end
    end
    st.played = played
    local reveal = false
    local rf = io.open(DIR .. "reveal_all.txt", "r"); if rf then reveal = true; rf:close() end
    local glasses = glass_list(sub, reveal)
    st.glasses_count = #glasses; st.glasses = glasses
    local skill = getf(player, "DrinkerSkill")
    local buffs = {}
    if PF.Conn.IsValid(skill) then
        for _, ranked in ipairs(arr_items(getf(skill, "BuffSkills"))) do
            local sd = getf(ranked, "SkillData"); buffs[#buffs+1] = { name = sd and ftext(getf(sd, "SkillName")) or "?", level = (tonumber(getf(ranked, "Rank")) or 0) + 1 }
        end
    end
    st.buffs = buffs
    local cl = get_choice_lists()
    local choices_flat = {}
    st.choice_lists = {}
    for _, c in ipairs(cl) do
        st.choice_lists[#st.choice_lists+1] = { visible = c.visible, choices = c.choices }
        for _, t in ipairs(c.choices) do choices_flat[#choices_flat+1] = t end
    end
    st.choices = choices_flat
    local hc = get_handchoice()
    if hc then
        st.handchoice = { left = hc.left, right = hc.right, money = hc.money, money_count = hc.money_count }
    end
    local hcw = PF.Conn.FindFirst("BCS_HandCardsWidget")
    local hcw_vis = false
    if PF.Conn.IsValid(hcw) then pcall(function() hcw_vis = hcw:IsVisible() == true end) end
    st.handcards_visible = hcw_vis
    st.discard_mode = false
    st.discard_selected = 0
    if PF.Conn.IsValid(hcw) then
        st.discard_mode = getf(hcw, "bDiscardMode") == true
        local ds = getf(hcw, "DiscardSelection")
        if PF.Conn.IsValid(ds) then st.discard_selected = #arr_items(getf(ds, "SelectedItems")) end
    end
    if hcw_vis then
        local comp = getf(hcw, "CurrentComponent")
        st.card_focus = objname(comp)
    end
    local fam = getf(sub, "CurrentFamSkill")
    st.fam_skill = objname(fam)
    st.fam_skill_name = ftext(getf(fam, "FamSkillName")) or ftext(getf(fam, "SkillName")) or ftext(getf(fam, "RuleName")) or ftext(getf(fam, "Name"))
    st.fam_skill_desc = ftext(getf(fam, "Description")) or ftext(getf(fam, "Desc"))
    st.fam_skills = {}
    for _, f in ipairs(arr_items(getf(sub, "CurrentFamSkills"))) do
        st.fam_skills[#st.fam_skills+1] = ftext(getf(f, "FamSkillName")) or ftext(getf(f, "SkillName")) or ftext(getf(f, "Name")) or objname(f)
    end
    -- heuristic phase (refined after live observation)
    if hc and #choices_flat == 0 then
        local lr = hc.left .. "|" .. hc.right
        if string.find(hc.right, "接受", 1, true) then st.phase = "rule_screen"
        elseif string.find(lr, "就是它了", 1, true) then st.phase = "bottle_draft"
        elseif string.find(lr, "对决", 1, true) then st.phase = "card_play"
        else st.phase = "choice" end
    elseif #cl > 0 then
        local joined = table.concat(choices_flat, "|")
        if string.find(joined, "接受", 1, true) then st.phase = "rule_screen"
        elseif string.find(joined, "就是它了", 1, true) then st.phase = "bottle_draft"
        else st.phase = "choice" end
    elseif hcw_vis then st.phase = "card_play"
    elseif #draft == 3 and #glasses == 0 then st.phase = "bottle_draft"
    elseif #glasses >= 3 then st.phase = "glasses"
    else st.phase = "unknown" end
    if st.phase == "bottle_draft" and #st.drink_actors >= 3 then
        local cur = {}
        for i = #st.drink_actors - 2, #st.drink_actors do
            local a = st.drink_actors[i]
            if a then cur[#cur+1] = { index = #cur, name = a.name, alcohol = a.alcohol, final = a.final, special = false, id = 0 } end
        end
        st.draft = cur
    end
    return st
end
local busy = false
local function process_commands()
    local cmds = PF.IPC.ConsumeCommands(CMDS)
    if #cmds == 0 then return end
    local sub = PF.Game.GetMainSubsystem()
    local prog = PF.Game.GetProgressSubsystem()
    local player = PF.Game.GetPlayer()
    for _, parts in ipairs(cmds) do
        local cmd, a1, a2 = parts[1], parts[2], parts[3]
        log("CMD " .. table.concat(parts, "|"))
        if cmd == "handchoice" then
            local hw = visible_handchoice_widget()
            if PF.Conn.IsValid(hw) then
                local fn = (a1 == "left") and "ChobiChoiceLeft" or "ChobiChoiceRight"
                local ok, r = call(hw, fn)
                log(string.format("handchoice %s -> %s %s", tostring(a1), tostring(ok), tostring(r)))
            else log("no HandChoiceWidget") end
        elseif cmd == "handbtn" then
            local hw = visible_handchoice_widget()
            if not PF.Conn.IsValid(hw) then log("handbtn: no widget") else
            local side = a1 == "left" and "Left" or "Right"
            if a1 == "choice0" or a1 == "choice1" then
                local idx = a1 == "choice0" and 0 or 1
                local ok, r = pcall(function() return hw.OnChoiceSelected:Broadcast(idx) end)
                log(string.format("handbtn OnChoiceSelected:Broadcast(%d) -> %s %s", idx, tostring(ok), tostring(r)))
            elseif a1 == "hier" then
                local nav = getf(hw, "NavButtonLeft")
                local cls = nav and nav:GetClass()
                for depth = 1, 8 do
                    if not PF.Conn.IsValid(cls) then break end
                    log("HIER " .. tostring(objname(cls)))
                    local cnt = 0
                    pcall(function() cls:ForEachFunction(function(fn)
                        cnt = cnt + 1; if cnt > 100 then return true end
                        log("   HF " .. fn:GetFName():ToString())
                    end) end)
                    local okS, sup = pcall(function() return cls:GetSuperStruct() end)
                    if not okS or not PF.Conn.IsValid(sup) then
                        okS, sup = pcall(function() return cls:GetSuperClass() end)
                    end
                    cls = (okS and sup) or nil
                end
            elseif a2 == "click" or a2 == "press" or a2 == "release" or a2 == "hover" or a2 == "unhover" then
                local nav = getf(hw, "NavButton" .. side)
                local fns = { click = "OnButtonClicked", press = "OnButtonPressed", release = "OnButtonReleased", hover = "OnButtonHovered", unhover = "OnButtonUnhovered" }
                local ok, r = pcall(function() local f = nav[fns[a2]]; return f(nav) end)
                log(string.format("handbtn %s %s -> %s %s", side, fns[a2], tostring(ok), tostring(r)))
            elseif a2 == "onclicked" or a2 == "onpressed" or a2 == "onreleased" or a2 == "onpressed2" then
                local nav = getf(hw, "NavButton" .. side)
                local key = ({ onclicked = "OnClicked", onpressed = "OnPressed", onreleased = "OnReleased", onpressed2 = "OnPressed" })[a2]
                local ok, r = pcall(function() local d = nav[key]; return d:Broadcast() end)
                log(string.format("handbtn %s %s:Broadcast -> %s %s", side, key, tostring(ok), tostring(r)))
            else
                local names = a2 == "bnd" and { "BndEvt__WB_Choise_NavButton" .. side .. "_K2Node_ComponentBoundEvent_" .. (side == "Left" and "7" or "6") .. "_OnPressedEvent__DelegateSignature" } or { "OnPressed" .. side }
                for _, nm in ipairs(names) do
                    local ok, r = pcall(function()
                        if a2 == "bnd" then return hw[nm](hw, nil) else return hw[nm]:Broadcast() end
                    end)
                    log(string.format("handbtn %s.%s -> %s %s", side, nm, tostring(ok), tostring(r)))
                end
            end
            end
        elseif cmd == "lock" or cmd == "reroll" or cmd == "accept_rule" or cmd == "duel" then
            local key = cmd
            local hc2 = get_handchoice()
            if key == "accept_rule" then key = "lock" end
            if hc2 then
                local want = nil
                if key == "lock" then want = "就是它了" elseif key == "reroll" then want = "更改" elseif key == "duel" then want = "对决" end
                local side = nil
                if want and string.find(hc2.left, want, 1, true) then side = "left" elseif want and string.find(hc2.right, want, 1, true) then side = "right" end
                if side then
                    local fn = side == "left" and "ChobiChoiceLeft" or "ChobiChoiceRight"
                    local ok, r = call(hc2.w, fn)
                    log(string.format("handchoice %s (%s) -> %s %s", side, want, tostring(ok), tostring(r)))
                else log("handchoice: button not found for " .. tostring(want)) end
            else
            local idx = tonumber(a1) or 0
            local lists = get_choice_lists()
            local chosen, label = nil, nil
            for _, c in ipairs(lists) do
                if #c.choices > 0 then chosen = c; break end
            end
            if chosen then
                if cmd == "lock" then
                    for i, t in ipairs(chosen.choices) do if string.find(t, "就是它了", 1, true) or string.find(t, "接受", 1, true) then idx = i - 1; break end end
                elseif cmd == "reroll" then
                    for i, t in ipairs(chosen.choices) do if string.find(t, "更改", 1, true) then idx = i - 1; break end end
                elseif cmd == "accept_rule" then
                    for i, t in ipairs(chosen.choices) do if string.find(t, "接受", 1, true) then idx = i - 1; break end end
                end
                label = chosen.choices[idx + 1] or "?"
                local ok, r = call(chosen.w, "BCS_OnChoiceListSelected", idx)
                log(string.format("choice[%d]=%s -> %s %s", idx, tostring(label), tostring(ok), tostring(r)))
            else
                log("no visible choice list")
            end
            end
        elseif cmd == "choice" then
            local idx = tonumber(a1) or 0
            local lists = get_choice_lists()
            local chosen, label = nil, nil
            for _, c in ipairs(lists) do
                if #c.choices > 0 then chosen = c; break end
            end
            if chosen then
                if cmd == "lock" then
                    for i, t in ipairs(chosen.choices) do if string.find(t, "就是它了", 1, true) or string.find(t, "接受", 1, true) then idx = i - 1; break end end
                elseif cmd == "reroll" then
                    for i, t in ipairs(chosen.choices) do if string.find(t, "更改", 1, true) then idx = i - 1; break end end
                elseif cmd == "accept_rule" then
                    for i, t in ipairs(chosen.choices) do if string.find(t, "接受", 1, true) then idx = i - 1; break end end
                end
                label = chosen.choices[idx + 1] or "?"
                local ok, r = call(chosen.w, "BCS_OnChoiceListSelected", idx)
                log(string.format("choice[%d]=%s -> %s %s", idx, tostring(label), tostring(ok), tostring(r)))
            else
                log("no visible choice list")
            end
        elseif cmd == "use_card" then
            local idx = tonumber(a1) or 0
            local skill = getf(player, "DrinkerSkill")
            if PF.Conn.IsValid(skill) then
                local ok, r = call(skill, "ActivateSkillItem", idx)
                log(string.format("use_card %d -> %s %s", idx, tostring(ok), tostring(r)))
            else log("no DrinkerSkill") end
        elseif cmd == "select_glass" or cmd == "select_cup" then
            local idx = tonumber(a1) or 0
            if a2 ~= nil then GODDESS_TARGET = (tonumber(a2) or 0) + 1; log("select_glass: goddess target=" .. tostring(GODDESS_TARGET)) end
            local glasses = PF.Game.GetGlasses()
            local g = glasses[idx + 1]
            if PF.Conn.IsValid(g) then
                local ok, r = call(g, "Select", player)
                log(string.format("select_glass %d -> %s %s", idx, tostring(ok), tostring(r)))
            else log("glass not found") end
        elseif cmd == "godmode" then
            GODDESS_MODE = (a1 == "1" or a1 == "true")
            if not GODDESS_MODE then GODDESS_TARGET = nil; GODDESS_TARGET_OBJ = nil; GODDESS_ORDER = nil; GODDESS_ORDER_OBJS = nil end
            log("godmode=" .. tostring(GODDESS_MODE))
        elseif cmd == "godtarget" then
            GODDESS_TARGET = (tonumber(a1) or 0) + 1
            local gl = PF.Game.GetGlasses()
            GODDESS_TARGET_OBJ = gl and gl[GODDESS_TARGET] or nil
            log("godtarget=" .. tostring(GODDESS_TARGET) .. " found=" .. tostring(PF.Conn.IsValid(GODDESS_TARGET_OBJ)))
        elseif cmd == "godorder" then
            GODDESS_ORDER = {}
            GODDESS_ORDER_OBJS = {}
            local gl = PF.Game.GetGlasses() or {}
            local parts = {}
            for n in string.gmatch(a1 or "", "%d+") do
                local idx = (tonumber(n) or 0) + 1
                GODDESS_ORDER[#GODDESS_ORDER+1] = idx
                local gg = gl[idx]
                if PF.Conn.IsValid(gg) then GODDESS_ORDER_OBJS[#GODDESS_ORDER_OBJS+1] = gg end
                parts[#parts+1] = idx .. (PF.Conn.IsValid(gg) and "" or "(nil)")
            end
            log("godorder=" .. tostring(a1) .. " glasses=" .. tostring(#gl) .. " resolved=" .. table.concat(parts, ","))
        elseif cmd == "goddess_select" then
            local idx = tonumber(a1) or 0
            local glasses = PF.Game.GetGlasses()
            local g = glasses[idx + 1]
            local bart = PF.Game.GetBartender()
            if PF.Conn.IsValid(g) and PF.Conn.IsValid(bart) then
                local ok, r = call(g, "Select", bart)
                log(string.format("goddess_select %d -> %s %s", idx, tostring(ok), tostring(r)))
            else log("goddess_select: glass/bartender not found") end
        elseif cmd == "goddess_attrs" then
            local glasses = PF.Game.GetGlasses()
            for i, g in ipairs(glasses) do
                if PF.Conn.IsValid(g) then
                    log(string.format("glass[%d] selectableByScript=%s knownPlayer=%s knownBart=%s opened=%s selectedBy=%s bFocus=%s", i-1, tostring(getf(g,"bSelectableByScript")), tostring(getf(g,"bIsKnownToPlayer")), tostring(getf(g,"bIsKnownToBartender")), tostring(getf(g,"bIsOpenedToPlayer")), tostring(objname(getf(g,"SelectedBy"))), tostring(getf(g,"bIsFocusing"))))
                end
            end
        elseif cmd == "glass_selectable" then
            local idx = tonumber(a1) or 0
            local val = (a2 ~= "0")
            local glasses = PF.Game.GetGlasses()
            local g = glasses[idx + 1]
            if PF.Conn.IsValid(g) then
                local ok, r = pcall(function() g.bSelectableByScript = val end)
                log(string.format("glass_selectable %d=%s -> %s %s", idx, tostring(val), tostring(ok), tostring(r)))
            else log("glass_selectable: not found") end
        elseif cmd == "godinfo" then
            for _, cls in ipairs({"BCS_BartenderSelectGlassAlgorithmDataAsset", "BartenderSelectGlassAlgorithmDataAsset"}) do
                local objs = PF.Conn.FindAll(cls)
                log("class " .. cls .. " count=" .. tostring(#objs))
                for i = 1, math.min(#objs, 3) do log("  obj " .. tostring(objname(objs[i])) .. " class=" .. tostring(objname(objs[i]:GetClass()))) end
            end
        elseif cmd == "skip" then
            local n = request_skip()
            log("skip requested n=" .. tostring(n))
        elseif cmd == "advance" then
            local n = 0
            for _, pc in ipairs(PF.Conn.FindAll("UINavPCComponent")) do
                if PF.Conn.IsValid(pc) then
                    local ok, r = pcall(function() return pc:SimulateSelect() end)
                    log("advance SimulateSelect -> " .. tostring(ok) .. " " .. tostring(r))
                    n = n + 1
                end
            end
            if n == 0 then n = press_visible_text("继续") + press_visible_text("下一步") + press_visible_text("OK") + press_visible_text("确定") end
            log("advance n=" .. tostring(n))
        elseif cmd == "uipress" then
            local n = press_visible_text(a1 or "")
            log("uipress n=" .. tostring(n) .. " text=" .. tostring(a1))
        elseif cmd == "searchinfo" then
            local ss = PF.Conn.FindFirst("BCS_SearchModeSubsystem") or PF.Conn.FindFirst("SearchModeSubsystem")
            log("search subsystem=" .. tostring(objname(ss)))
            if PF.Conn.IsValid(ss) then
                local cur = getf(ss, "CurrentInteractingObject")
                log("search current=" .. tostring(objname(cur)) .. " won=" .. tostring(getf(ss, "bIsWon")) .. " event=" .. tostring(getf(ss, "bIsEventScene")))
                for i, ob in ipairs(arr_items(getf(ss, "InteractObjects"))) do
                    local tn = ""
                    local okT, t = pcall(function() return call(ob, "GetInteractActionText") end)
                    if okT then tn = ftext(t) or tostring(t or "") end
                    log(string.format("  interact[%d] %s text=%s focused=%s interacted=%s", i-1, tostring(objname(ob)), tostring(tn), tostring(getf(ob, "bIsFocused")), tostring(getf(ob, "bIsInteracted"))))
                end
                local sp = getf(ss, "SearchModePlayer")
                local okp, p = pcall(function() return sp:get() end)
                if okp then sp = p end
                log("search player=" .. tostring(objname(sp)))
                if PF.Conn.IsValid(sp) then
                    local okL, loc = pcall(function() return sp:K2_GetActorLocation() end)
                    if okL and loc then log(string.format("search player loc x=%s y=%s z=%s", tostring(loc.X), tostring(loc.Y), tostring(loc.Z))) end
                end
            end
        elseif cmd == "interact" then
            local ss = PF.Conn.FindFirst("BCS_SearchModeSubsystem") or PF.Conn.FindFirst("SearchModeSubsystem")
            local target = nil
            if PF.Conn.IsValid(ss) then
                target = getf(ss, "CurrentInteractingObject")
                if not PF.Conn.IsValid(target) and a1 then
                    target = arr_items(getf(ss, "InteractObjects"))[(tonumber(a1) or 0) + 1]
                end
                if not PF.Conn.IsValid(target) then
                    -- prefer a not-yet-interacted object whose action text is 交谈; else nearest
                    local sp = getf(ss, "SearchModePlayer")
                    local okp, p = pcall(function() return sp:get() end)
                    if okp then sp = p end
                    local best, bestd = nil, nil
                    local talk = nil
                    local ploc = nil
                    if PF.Conn.IsValid(sp) then
                        local okL, pl = pcall(function() return sp:K2_GetActorLocation() end)
                        if okL then ploc = pl end
                    end
                    for _, ob in ipairs(arr_items(getf(ss, "InteractObjects"))) do
                        if getf(ob, "bIsInteracted") ~= true then
                            local tn = ftext(getf(ob, "InteractActionText")) or ""
                            if not talk and (string.find(tn, "交谈") or string.find(tn, "交谈")) then talk = ob end
                            local okO, ol = pcall(function() return ob:K2_GetActorLocation() end)
                            if ploc and okO and ol then
                                local dx, dy, dz = ploc.X - ol.X, ploc.Y - ol.Y, ploc.Z - ol.Z
                                local d = dx * dx + dy * dy + dz * dz
                                if not bestd or d < bestd then best, bestd = ob, d end
                            else
                                if not best then best = ob end
                            end
                        end
                    end
                    target = talk or best or arr_items(getf(ss, "InteractObjects"))[1]
                end
            end
            if PF.Conn.IsValid(target) then
                local ok1, r1 = call(target, "SetCanInteract", true)
                local ok2, r2 = call(target, "Interacted")
                log(string.format("interact target=%s set=%s/%s fired=%s/%s", tostring(objname(target)), tostring(ok1), tostring(r1), tostring(ok2), tostring(r2)))
            else log("interact: no interact object") end
        elseif cmd == "interactinfo" then
            local ss = PF.Conn.FindFirst("BCS_SearchModeSubsystem") or PF.Conn.FindFirst("SearchModeSubsystem")
            if PF.Conn.IsValid(ss) then
                local sp = getf(ss, "SearchModePlayer")
                local okp, p = pcall(function() return sp:get() end)
                if okp then sp = p end
                local okL, pl = pcall(function() return sp:K2_GetActorLocation() end)
                log(string.format("iinfo player=%s loc=%s,%s,%s current=%s", tostring(objname(sp)), tostring(pl and pl.X), tostring(pl and pl.Y), tostring(pl and pl.Z), tostring(objname(getf(ss, "CurrentInteractingObject")))))
                for i, ob in ipairs(arr_items(getf(ss, "InteractObjects"))) do
                    local okO, ol = pcall(function() return ob:K2_GetActorLocation() end)
                    local d = -1
                    if okL and okO and pl and ol then
                        local dx, dy, dz = pl.X - ol.X, pl.Y - ol.Y, pl.Z - ol.Z
                        d = math.sqrt(dx * dx + dy * dy + dz * dz)
                    end
                    local tn = ftext(getf(ob, "InteractActionText")) or ""
                    local fn = ftext(getf(ob, "FocusingText")) or ""
                    log(string.format("  ii[%d] %s dist=%.0f action=%s focus=%s interacted=%s focused=%s", i-1, tostring(objname(ob)), d, tostring(tn), tostring(fn), tostring(getf(ob, "bIsInteracted")), tostring(getf(ob, "bIsFocused"))))
                end
            else log("interactinfo: no subsystem") end
        elseif cmd == "walk_interact" then
            local ss = PF.Conn.FindFirst("BCS_SearchModeSubsystem") or PF.Conn.FindFirst("SearchModeSubsystem")
            if not PF.Conn.IsValid(ss) then log("walk_interact: no subsystem") else
                local sp = getf(ss, "SearchModePlayer")
                local okp, p = pcall(function() return sp:get() end)
                if okp then sp = p end
                local want = a1 or "交谈"
                local idx = a2 and tonumber(a2) or nil
                local objs = arr_items(getf(ss, "InteractObjects"))
                local target = nil
                if idx then target = objs[idx + 1] end
                if not PF.Conn.IsValid(target) then
                    local fallback = nil
                    for _, ob in ipairs(objs) do
                        local tn = ftext(getf(ob, "InteractActionText")) or ""
                        if tn ~= "" and (want == "" or string.find(tn, want, 1, true)) then
                            if getf(ob, "bIsInteracted") ~= true then target = ob; break end
                            if not fallback then fallback = ob end
                        end
                    end
                    if not PF.Conn.IsValid(target) then target = fallback end
                end
                if not PF.Conn.IsValid(target) then
                    target = getf(ss, "CurrentInteractingObject")
                end
                if PF.Conn.IsValid(target) and PF.Conn.IsValid(sp) then
                    local okL, pl = pcall(function() return sp:K2_GetActorLocation() end)
                    local okO, ol = pcall(function() return target:K2_GetActorLocation() end)
                    local moved = false
                    if okL and okO and pl and ol then
                        local dx, dy = pl.X - ol.X, pl.Y - ol.Y
                        local d = math.sqrt(dx * dx + dy * dy)
                        if d < 0.01 then dx, dy, d = 1, 0, 1 end
                        local dest = 110
                        pl.X = ol.X + dx / d * dest
                        pl.Y = ol.Y + dy / d * dest
                        local okM, rm = pcall(function() return sp:K2_SetActorLocation(pl, false, {}, true) end)
                        moved = okM and rm ~= false
                        log(string.format("walk_interact moved=%s (%s) from dist=%.0f to=(%.1f,%.1f,%.1f) target=%s",
                            tostring(moved), tostring(rm), d, pl.X, pl.Y, pl.Z, tostring(objname(target))))
                    else log("walk_interact: cannot read locations") end
                    PENDING_INTERACT = { obj = target, ticks = 4 }
                else log("walk_interact: target or player not found") end
            end
        elseif cmd == "walktest" then
            local ss = PF.Conn.FindFirst("BCS_SearchModeSubsystem")
            if PF.Conn.IsValid(ss) then
                local sp = getf(ss, "SearchModePlayer")
                local okp, p = pcall(function() return sp:get() end)
                if okp then sp = p end
                if PF.Conn.IsValid(sp) then
                    local okL, pl = pcall(function() return sp:K2_GetActorLocation() end)
                    log(string.format("walktest loc=%s pos=%.1f,%.1f,%.1f", tostring(okL), pl and pl.X or -1, pl and pl.Y or -1, pl and pl.Z or -1))
                    local ok1, r1 = pcall(function() return sp:K2_SetActorLocation(pl, false, {}, true) end)
                    log("walktest K2_SetActorLocation -> " .. tostring(ok1) .. " " .. tostring(r1))
                    local ok2, r2 = pcall(function() return sp:SetActorLocation(pl, false, {}, true) end)
                    log("walktest SetActorLocation -> " .. tostring(ok2) .. " " .. tostring(r2))
                else log("walktest: player invalid") end
            else log("walktest: no subsystem") end
        elseif cmd == "end_cards" then
            local w = PF.Conn.FindFirst("BCS_HandCardsWidget")
            local right = w and getf(w, "WB_ChoiseHandItem_Right")
            if PF.Conn.IsValid(right) then
                local mode = a1 or "u"
                local ok, r
                if mode == "r" then ok, r = pcall(function() return right.OnPressedRight:Broadcast() end)
                elseif mode == "click" then ok, r = pcall(function() return right:OnButtonClicked() end)
                elseif mode == "nav" then ok, r = pcall(function() return right.OnPressed:Broadcast() end)
                else ok, r = pcall(function() return right.OnPressed:Broadcast() end) end
                log(string.format("end_cards %s -> %s %s", tostring(mode), tostring(ok), tostring(r)))
            else log("end_cards: no right hand widget") end
        elseif cmd == "inspect" then
            local name = a1 or "BCS_PlayerProgressSubsystem"
            local objs = PF.Conn.FindAll(name)
            for i = 1, math.min(#objs, 3) do log("INSPECT " .. tostring(objname(objs[i]))) end
        elseif cmd == "classprops" then
            local cls = PF.Conn.StaticFind(a1 or "/Script/UINavigation.UINavComponent")
            if PF.Conn.IsValid(cls) then
                log("CLASSPROPS " .. tostring(objname(cls)))
                pcall(function() cls:ForEachProperty(function(p)
                    log("   CP " .. p:GetFName():ToString() .. " : " .. tostring(objname(p:GetClass())))
                end) end)
                pcall(function() cls:ForEachFunction(function(fn)
                    log("   CF " .. fn:GetFName():ToString())
                end) end)
            else log("CLASSPROPS class not found: " .. tostring(a1)) end
        elseif cmd == "cards" then
            local items = PF.Conn.FindAll("BCS_SkillItem")
            log("cards: BCS_SkillItem count=" .. tostring(#items))
            for i, it in ipairs(items) do
                if PF.Conn.IsValid(it) then
                    local d = getf(it, "SkillItemData")
                    log(string.format("  item[%d] %s data=%s name=%s id=%s", i, tostring(objname(it)), tostring(objname(d)), d and tostring(ftext(getf(d, "ItemName"))) or "nil", d and tostring(getf(d, "SkillItemID")) or "nil"))
                end
            end
            local pItems = arr_items(getf(prog, "CurrentSkillItems"))
            log("prog.CurrentSkillItems n=" .. tostring(#pItems))
            for i, d in ipairs(pItems) do
                local nm = ftext(getf(d, "ItemName"))
                log(string.format("  psi[%d] %s name=%s", i, tostring(objname(d)), tostring(nm)))
            end
            local skill = getf(player, "DrinkerSkill")
            local a = arr_items(getf(skill, "ActiveSkills"))
            local b = arr_items(getf(skill, "BuffSkills"))
            log(string.format("DrinkerSkill ActiveSkills=%d BuffSkills=%d", #a, #b))
            local ph = getf(sub, "SkillItemPlacementHandler")
            if PF.Conn.IsValid(ph) then
                local ok, r = pcall(function() return ph:GetPlacementSkillItems() end)
                log("placement ok=" .. tostring(ok) .. " type=" .. type(r) .. " val=" .. tostring(r))
            end
            local cardsW = PF.Conn.FindAll("BCS_HandCardsWidget")
            log("BCS_HandCardsWidget count=" .. tostring(#cardsW))
            for i, w in ipairs(cardsW) do log(string.format("  handw[%d] %s", i, tostring(objname(w)))) end
        elseif cmd == "wdump" then
            local classes = { "BCS_HandChoiceWidget", "BCS_MenuRootWidget", "BCS_UserWidget", "BCS_ChoiceListWidget", "BCS_StatusCheckWidget", "BCS_HandCardsWidget", "BCS_SkillItem", "BCS_SkillItemPlacementHandler", "BCS_MainGameHUD", "BCS_HandCheckWidget" }
            for _, cn in ipairs(classes) do
                local objs = PF.Conn.FindAll(cn)
                log(string.format("WCLASS %s count=%d", cn, #objs))
                for i = 1, math.min(#objs, 12) do
                    local o = objs[i]
                    if PF.Conn.IsValid(o) then
                        local vis = "?"
                        pcall(function() vis = tostring(o:IsVisible()) end)
                        local extra = ""
                        if cn == "BCS_HandChoiceWidget" then extra = " L=" .. tostring(ftext(getf(o, "Text_Left"))) .. " R=" .. tostring(ftext(getf(o, "Text_Right"))) end
                        log(string.format("  W[%d] %s vis=%s%s", i, tostring(objname(o)), vis, extra))
                    end
                end
            end
        elseif cmd == "winspect" then
            local cn = a1 or "BCS_HandCardsWidget"
            local objs = PF.Conn.FindAll(cn)
            log("WINSPECT " .. cn .. " count=" .. tostring(#objs))
            for i = 1, math.min(#objs, 3) do
                local o = objs[i]
                if PF.Conn.IsValid(o) then
                    log("  OBJ " .. tostring(objname(o)))
                    local cls = o:GetClass()
                    for depth = 1, 6 do
                        if not PF.Conn.IsValid(cls) then break end
                        log("  CLASS " .. tostring(objname(cls)))
                        pcall(function() cls:ForEachProperty(function(p)
                            local pn = p:GetFName():ToString()
                            local okv, v = pcall(function() return o[pn] end)
                            local vs = tostring(v)
                            if okv and type(v) == "userdata" then vs = tostring(objname(v)) end
                            if type(v) == "userdata" and not okv then vs = "?" end
                            log("    P " .. pn .. " = " .. vs)
                        end) end)
                        local okS, sup = pcall(function() return cls:GetSuperStruct() end)
                        if not okS or not PF.Conn.IsValid(sup) then break end
                        cls = sup
                    end
                end
            end
        elseif cmd == "hwidgets" then
            local ws = PF.Conn.FindAll("BCS_HandCardsWidget") or {}
            log("hwidgets count=" .. tostring(#ws))
            for _, w in ipairs(ws) do
                log(string.format("  HW %s visible=%s first=%s current=%s", tostring(objname(w)), tostring(w:IsVisible()), tostring(objname(getf(w, "FirstComponent"))), tostring(objname(getf(w, "CurrentComponent")))))
                local fc = getf(w, "FirstComponent")
                local sl = fc and getf(fc, "Slot")
                local par = sl and getf(sl, "Parent")
                log("    firstSlot=" .. tostring(objname(sl)) .. " parent=" .. tostring(objname(par)))
            end
        elseif cmd == "allcards" then
            local raw = PF.Conn.FindAll("WB_MainGame_SkillCard_C") or {}
            for _, c in ipairs(raw) do
                local ok, nm = pcall(function() return ftext(c.SkillData.ItemName) end)
                if ok and nm and nm ~= "查验" then log("  OTHER " .. tostring(objname(c)) .. " visible=" .. tostring(c:IsVisible()) .. " vis=" .. tostring(c.Visibility) .. " skill=" .. tostring(nm)) end
            end
        elseif cmd == "uinav" then
            local w = PF.Conn.FindFirst("BCS_HandCardsWidget")
            local pc = w and getf(w, "UINavPC")
            if not PF.Conn.IsValid(pc) then log("uinav: no UINavPC") else
                log("uinav active=" .. tostring(objname(getf(pc, "ActiveWidget"))) .. " comp=" .. tostring(objname(getf(getf(pc, "ActiveWidget"), "CurrentComponent"))))
                local act = a1 or "select"
                local fn = ({ select = "SimulateSelect", start = "SimulateStartSelect", stop = "SimulateStopSelect", back = "SimulateReturn", ret = "SimulateReturn", click = "SimulateMouseClick", press = "SimulateMousePress", release = "SimulateMouseRelease" })[act]
                if fn then
                    local ok, r = pcall(function() return pc[fn](pc) end)
                    log(string.format("uinav %s -> %s %s", fn, tostring(ok), tostring(r)))
                    local comp = getf(getf(pc, "ActiveWidget"), "CurrentComponent")
                    log("uinav now comp=" .. tostring(objname(comp)))
                else log("uinav: unknown action " .. tostring(act)) end
            end
        elseif cmd == "cardsel" then
            local w = PF.Conn.FindFirst("BCS_HandCardsWidget")
            if not PF.Conn.IsValid(w) then log("cardsel: no hand widget") else
                local mode = a1 or "sel"
                local card = getf(w, "FirstComponent")
                if mode == "cur" then card = getf(w, "CurrentComponent") end
                if mode == "next" then
                    local ok, r = pcall(function() return w:OnNext() end)
                    log("cardsel next -> " .. tostring(ok) .. " " .. tostring(r) .. " now=" .. tostring(objname(getf(w, "CurrentComponent"))))
                elseif mode == "sel" or mode == "cur" then
                    if PF.Conn.IsValid(card) then
                        local ok, r = pcall(function() return card.OnSelected:Broadcast(card) end)
                        log("cardsel " .. mode .. " card=" .. tostring(objname(card)) .. " OnSelected -> " .. tostring(ok) .. " " .. tostring(r))
                    else log("cardsel: no card") end
                elseif mode == "click" or mode == "pressed" then
                    if PF.Conn.IsValid(card) then
                        local ok, r = pcall(function() if mode == "click" then return card:OnButtonClicked() else return card.OnPressed:Broadcast() end end)
                        log("cardsel " .. mode .. " card=" .. tostring(objname(card)) .. " -> " .. tostring(ok) .. " " .. tostring(r))
                    else log("cardsel: no card") end
                elseif mode == "focus" then
                    if PF.Conn.IsValid(card) then
                        local ok, r = pcall(function() w.CurrentComponent = card end)
                        local ok2, r2 = pcall(function() return w:GoToWidget(card) end)
                        log("cardsel focus card=" .. tostring(objname(card)) .. " set=" .. tostring(ok) .. "/" .. tostring(r) .. " goto=" .. tostring(ok2) .. "/" .. tostring(r2) .. " now=" .. tostring(objname(getf(w, "CurrentComponent"))))
                    else log("cardsel: no card") end
                else log("cardsel: unknown mode " .. tostring(mode)) end
            end
        elseif cmd == "cardlist" then
            local hw = PF.Conn.FindFirst("BCS_HandCardsWidget")
            local raw = PF.Conn.FindAll("WB_MainGame_SkillCard_C") or {}
            local hwfull = hw and (tostring(objname(hw)):match("%s(.+)$")) or ""
            local n = #arr_items(getf(prog, "CurrentSkillItems"))
            local shown = {}
            for _, c in ipairs(raw) do
                local full = tostring(objname(c)):match("%s(.+)$") or ""
                local suffix = full:match("Card_(%d+)$")
                if PF.Conn.IsValid(c) and hwfull ~= "" and full:sub(1, #hwfull + 1) == hwfull .. "." and suffix then
                    local num = tonumber(suffix); local boxnum = math.floor(num / 10); local idx = num % 10
                    if boxnum == n and idx >= 1 and idx <= n then shown[idx] = c end
                end
            end
            log("cardlist active=" .. tostring(#shown) .. " raw=" .. tostring(#raw) .. " n=" .. tostring(n))
            for i, c in ipairs(shown) do
                local sd = c.SkillData
                log("  cardwidget " .. i .. " " .. tostring(objname(c)) .. " vis=" .. tostring(c.Visibility) .. " canselect=" .. tostring(c.CanSelect) .. " skill=" .. tostring(sd and ftext(sd.ItemName) or "nil"))
            end
        elseif cmd == "play_card" then
            local idx = tonumber(a1) or 0
            local hw = PF.Conn.FindFirst("BCS_HandCardsWidget")
            local hwfull = hw and (tostring(objname(hw)):match("%s(.+)$")) or ""
            local n = #arr_items(getf(prog, "CurrentSkillItems"))
            local raw = PF.Conn.FindAll("WB_MainGame_SkillCard_C") or {}
            local arr = {}
            for _, c in ipairs(raw) do
                local full = tostring(objname(c)):match("%s(.+)$") or ""
                local suffix = full:match("Card_(%d+)$")
                if PF.Conn.IsValid(c) and hwfull ~= "" and full:sub(1, #hwfull + 1) == hwfull .. "." and suffix then
                    local num = tonumber(suffix); local boxnum = math.floor(num / 10); local i = num % 10
                    if boxnum == n and i >= 1 and i <= n then arr[i] = c end
                end
            end
            table.sort(arr, function(x, y)
                local xn = tostring(objname(x) or ""); local yn = tostring(objname(y) or "")
                local xi = tonumber(xn:match("Card_(%d+)")) or 0; local yi = tonumber(yn:match("Card_(%d+)")) or 0
                return xi < yi
            end)
            local card = arr[idx + 1]
            log(string.format("play_card idx=%d cards=%d target=%s", idx, #arr, tostring(objname(card))))
            if PF.Conn.IsValid(card) then
                local ok, r = pcall(function() return card.OnSelected:Broadcast(card) end)
                log(string.format("play_card %d -> %s %s", idx, tostring(ok), tostring(r)))
            else log("play_card: card widget not found") end
        elseif cmd == "discard" then
            local idx = tonumber(a1) or 0
            local hw = PF.Conn.FindFirst("BCS_HandCardsWidget")
            local hwfull = hw and (tostring(objname(hw)):match("%s(.+)$")) or ""
            local n = #arr_items(getf(prog, "CurrentSkillItems"))
            local raw = PF.Conn.FindAll("WB_MainGame_SkillCard_C") or {}
            local arr = {}
            for _, c in ipairs(raw) do
                local full = tostring(objname(c)):match("%s(.+)$") or ""
                local suffix = full:match("Card_(%d+)$")
                if PF.Conn.IsValid(c) and hwfull ~= "" and full:sub(1, #hwfull + 1) == hwfull .. "." and suffix then
                    local num = tonumber(suffix); local boxnum = math.floor(num / 10); local i = num % 10
                    if boxnum == n and i >= 1 and i <= n then arr[i] = c end
                end
            end
            table.sort(arr, function(x, y)
                local xn = tostring(objname(x) or ""); local yn = tostring(objname(y) or "")
                local xi = tonumber(xn:match("Card_(%d+)")) or 0; local yi = tonumber(yn:match("Card_(%d+)")) or 0
                return xi < yi
            end)
            local card = arr[idx + 1]
            log(string.format("discard idx=%d cards=%d mode=%s target=%s", idx, #arr, tostring(getf(hw, "bDiscardMode")), tostring(objname(card))))
            if PF.Conn.IsValid(card) then
                local ok, r = call(hw, "HandleDiscardCardSelected", card)
                log(string.format("discard select -> %s %s", tostring(ok), tostring(r)))
            else log("discard: card widget not found") end
        elseif cmd == "discard_confirm" then
            local hw = PF.Conn.FindFirst("BCS_HandCardsWidget")
            local ok, r = call(hw, "ConfirmDiscard")
            log(string.format("discard_confirm -> %s %s", tostring(ok), tostring(r)))
        elseif cmd == "fnparams" then
            local cls = PF.Conn.StaticFind(a1 or "/Script/UINavigation.UINavPCComponent")
            local target = a2
            if PF.Conn.IsValid(cls) then
                pcall(function() cls:ForEachFunction(function(fn)
                    if fn:GetFName():ToString() == target then
                        log("FN " .. target)
                        pcall(function() fn:ForEachProperty(function(p)
                            local pn = p:GetFName():ToString()
                            local pcls = objname(p:GetClass())
                            log("   FP " .. pn .. " : " .. tostring(pcls))
                        end) end)
                    end
                end) end)
            else log("fnparams: class not found") end
        elseif cmd == "props" then
            local objs = PF.Conn.FindAll(a1 or "BCS_HandCardsWidget")
            local o = objs and objs[1]
            if a2 and a2 ~= "" then o = getf(o, a2) end
            if not PF.Conn.IsValid(o) then log("props: object not found " .. tostring(a1) .. " " .. tostring(a2)) else
                log("PROPS " .. tostring(objname(o)))
                local cls = o:GetClass()
                for depth = 1, 5 do
                    if not PF.Conn.IsValid(cls) then break end
                    log("  PCLASS " .. tostring(objname(cls)))
                    pcall(function() cls:ForEachProperty(function(p)
                        local pn = p:GetFName():ToString()
                        local okv, v = pcall(function() return o[pn] end)
                        local vs = tostring(v)
                        if okv and type(v) == "userdata" then vs = tostring(objname(v)) end
                        log("    P " .. pn .. " = " .. vs)
                    end) end)
                    local okS, sup = pcall(function() return cls:GetSuperStruct() end)
                    if not okS or not PF.Conn.IsValid(sup) then break end
                    cls = sup
                end
            end
        elseif cmd == "debug" then
            log("=== DEBUG ===")
            local function inspect_obj(tag, o)
                if not PF.Conn.IsValid(o) then log(tag .. " invalid") return end
                local cls = o:GetClass()
                log(tag .. " " .. tostring(objname(o)) .. " class=" .. tostring(objname(cls)))
                local n = 0
                    pcall(function() cls:ForEachProperty(function(p)
                        cnt = cnt + 1; if cnt > 120 then return true end
                        local pn = p:GetFName():ToString()
                        local okv, v = pcall(function() return nav[pn] end)
                        local vs = tostring(v)
                        if okv and type(v) == "userdata" then vs = tostring(objname(v)) end
                        log(string.format("   HP %s = %s", pn, vs))
                    end) end)
                    cnt = 0
                    pcall(function() cls:ForEachFunction(function(fn)
                    n = n + 1; if n > 80 then return true end
                    local pn = p:GetFName():ToString()
                    local okv, v = pcall(function() return o[pn] end)
                    log(string.format("   P %s = %s", pn, (okv and type(v) == "userdata") and objname(v) or tostring(v)))
                end) end)
                local m = 0
                pcall(function() cls:ForEachFunction(function(fn)
                    m = m + 1; if m > 120 then return true end
                    log("   F " .. fn:GetFName():ToString())
                end) end)
            end
            local hw = PF.Conn.FindFirst("BCS_HandChoiceWidget")
            if PF.Conn.IsValid(hw) then
                inspect_obj("WIDGET", hw)
                inspect_obj("NAVLEFT", getf(hw, "NavButtonLeft"))
                inspect_obj("NAVRIGHT", getf(hw, "NavButtonRight"))
                inspect_obj("HANDCHECK", getf(hw, "HandCheckButton"))
            end
            local classes = { "BCS_MainGameSubsystem", "BCS_Drink", "BCS_Glass", "BCS_ChoiceListWidget", "BCS_HandChoiceWidget", "BCS_HandCardsWidget", "BCS_StatusCheckWidget", "BCS_SkipButton", "BCS_MainGameDirector", "BCS_MainGameRuleDataAsset", "BCS_DrinkPlacementHandler", "BCS_GlassPlacementHandler", "BCS_UserWidget" }
            for _, cls in ipairs(classes) do
                local objs = PF.Conn.FindAll(cls)
                log(string.format("class %s count=%d", cls, #objs))
                for i = 1, math.min(#objs, 8) do
                    local o = objs[i]
                    if PF.Conn.IsValid(o) then
                        local vis = "?"
                        pcall(function() vis = tostring(o:IsVisible()) end)
                        log(string.format("  [%d] %s vis=%s", i, tostring(objname(o)), tostring(vis)))
                        if cls == "BCS_ChoiceListWidget" then
                            local pc = arr_items(getf(o, "PreviewChoices"))
                            local cb = arr_items(getf(o, "ChoiceButtons"))
                            local labs = {}
                            for _, t in ipairs(pc) do labs[#labs+1] = tostring(ftext(t)) end
                            log("     PreviewChoices=" .. table.concat(labs, " | ") .. " buttons=" .. tostring(#cb))
                            for bi, b in ipairs(cb) do
                                local bn = objname(b)
                                local children = {}
                                if PF.Conn.IsValid(b) then
                                    pcall(function() local w = b.Widget; if w then children[#children+1] = objname(w) end end)
                                end
                                log(string.format("     btn[%d]=%s %s", bi-1, tostring(bn), table.concat(children, ",")))
                            end
                        elseif cls == "BCS_HandChoiceWidget" then
                            for _, key in ipairs({"NavButtonLeft", "NavButtonRight", "HandCheckButton", "HandCheckNav"}) do log("     " .. key .. "=" .. tostring(objname(getf(o, key)))) end
                            local bbs = arr_items(getf(o, "BottleNavButtons"))
                            for bi, b in ipairs(bbs) do log(string.format("     bottle[%d]=%s", bi-1, tostring(objname(b)))) end
                        elseif cls == "BCS_HandCardsWidget" then
                            log("     bDiscardMode=" .. tostring(getf(o, "bDiscardMode")) .. " DiscardSelection=" .. tostring(objname(getf(o, "DiscardSelection"))))
                        elseif cls == "BCS_Drink" then
                            local d = getf(o, "DrinkData")
                            if PF.Conn.IsValid(d) then
                                log(string.format("     DrinkData=%s name=%s alc=%s final=%s id=%s", tostring(objname(d)), tostring(ftext(getf(d, "DrinkName"))), tostring(getf(d, "Alcohol")), tostring(getf(d, "FinalAlcohol")), tostring(getf(d, "DrinkID"))))
                            else log("     DrinkData=nil") end
                        end
                    end
                end
            end
            -- subsystem functions / arrays
            local dr = getf(sub, "PlayerDrinkHand")
            local okN, n = pcall(function() return dr:GetArrayNum() end)
            log(string.format("PlayerDrinkHand type=%s num_ok=%s n=%s", type(dr), tostring(okN), tostring(n)))
            for _, fn in ipairs({"GetCurrentRoundNumber", "GetCurrentTurn", "GetFreeChangeCountPerTurn", "GetRerollCost", "GetHandLimit"}) do
                local okF, r = pcall(function() return sub[fn](sub) end)
                log(string.format("sub.%s -> ok=%s r=%s", fn, tostring(okF), tostring(r)))
            end
            local okP, pc = pcall(function() return prog.PlayerDrinkHand end)
            log("prog.PlayerDrinkHand ok=" .. tostring(okP) .. " = " .. tostring(pc))
            log("fields: round=" .. tostring(getf(prog, "CurrentRound")) .. " coins=" .. tostring(getf(prog, "CurrentCoins")) .. " sub.CurrentPhase=" .. tostring(getf(sub, "CurrentPhase")) .. " sub.MainGameRule=" .. tostring(objname(getf(sub, "MainGameRule"))) .. " fam=" .. tostring(objname(getf(sub, "CurrentFamSkill"))))
            log("=== DEBUG END ===")
        elseif cmd == "reload" then log("reload unsupported") end
    end
end
LoopAsync(250, function()
    if busy then return end
    busy = true
    ExecuteInGameThread(function()
        local ok, err = pcall(function()
            if PENDING_INTERACT then
                PENDING_INTERACT.ticks = PENDING_INTERACT.ticks - 1
                if PENDING_INTERACT.ticks <= 0 then
                    local ob = PENDING_INTERACT.obj
                    PENDING_INTERACT = nil
                    if PF.Conn.IsValid(ob) then
                        local ok1, r1 = call(ob, "SetCanInteract", true)
                        local ok2, r2 = call(ob, "Interacted")
                        log(string.format("walk_interact fire %s set=%s/%s fired=%s/%s", tostring(objname(ob)), tostring(ok1), tostring(r1), tostring(ok2), tostring(r2)))
                    end
                end
            end
            process_commands()
            local st = build_state()
            PF.IPC.WriteState(STATE, st)
        end)
        if not ok then log("tick error: " .. tostring(err)) end
        busy = false
    end)
end)
install_bridge_hooks()
log("DGAI loop started")
