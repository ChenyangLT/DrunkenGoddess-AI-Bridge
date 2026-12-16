# -*- coding: utf-8 -*-
"""把内部状态翻译成可给模型看的盘面，并请求/校验决策。不依赖屏幕或点击。"""
from __future__ import annotations
import json, time
from typing import Any, Optional
from .bridge import load_config
from .vision import ModelClient, VLMError, parse_json_obj
from . import cards as card_db

SYSTEM = """你是桌游《酒鬼女神的酒诡》的中文军师，替玩家做选择。这是轮盘赌式喝酒对决：
- 每回合先看三瓶酒（酒度已公开），然后它们被打乱倒进三只杯，杯口朝下。
- 你选一只杯自己喝；之后梵(Femme)会喝剩下两杯中的一杯。
- 醉度(当前/上限)：你或梵的醉度达到或超过自己的上限，就醉倒（正好等于上限也算）。你的目标是让梵先醉倒，同时自己别醉倒。
- 水是 -3 度(降低醉度)，其余酒度通常为 1/5/9；特殊杯可能被倍增。
- 酒诡卡需要当前醉度>=门槛才能打出，用后进入弃牌堆。立即牌会立刻进入选杯并结束本回合出牌，必须最后打。
- 卡牌（门槛，需要指定杯数，效果）：
  查验(1,1)：揭示一只未知杯；双杯双饮(2,2,立即)：你喝指定的两只杯，剩下留给梵，必须最后；
  冷静(2,0)：当前醉度-8、上限降低；恶魔的祝福(10,1)：指定一杯酒度翻倍，别让自己喝它；
  错乱之钟(10,2,立即)：指定两只杯让梵喝，必须最后；碎杯破局(2,1,立即)：砸碎指定一杯，你本回合不喝，梵喝剩下两杯之一，必须最后；
  兴奋剂(1,0)：按本局你已喝杯数获得恶魔之肝；天堂地狱(2,1)：指定一杯随机变成水(-3)或9度；
  呕吐之吻(2,0,立即)：本回合你饮酒增加的醉度全转给梵，然后进入选杯，必须最后；重置一饮(2,0)：把手牌重随机；
  恶魔之肝、烂醉是被动手牌(不能打出，不要选择)。
- 每回合可以点“对决”结束出牌；不必强行出牌。出牌阶段每一步只做一个动作，由程序执行；需要目标的牌必须给出全部目标杯下标（按杯子在盘面上的下标0/1/2）。
- 选杯时绝不能选择已知会让自己达到或超过上限的杯（除非没有别的杯）；优先已揭示的安全杯或 -3 水。未知杯显示为 "?"，cups_known_values 只是三瓶酒度的多重集合，并不对应具体杯位，不要声称某只未知杯是“已知安全杯”；若只能猜，在 reason 里明确说明是概率风险。
- 对“终杯宣告/打烊宣言”类规则要记住：梵需要超过上限+10 才真正醉倒，否则会退到上限-6。
只输出一个 JSON 对象，不要 markdown、不要解释 JSON 之外的内容。say 不超过 24 个汉字；reason 不超过 70 个汉字，只写核心理由，不要长篇推演。不同阶段的 JSON 格式：
- phase=bottle_draft: {"action":"lock"|"reroll","say":"...","reason":"..."}
- phase=card_play: {"action":"play_card","card_index":手牌下标,"targets":[杯下标,...],"say":"...","reason":"..."} 或 {"action":"end_cards","say":"...","reason":"..."}
  targets 数量必须等于卡牌需要指定的杯数；不需要目标的牌 targets 为 []。只能选当前可打出的非被动手牌。
- phase=glasses: {"action":"choose_glass","cup":0/1/2,"say":"...","reason":"..."}
- phase=rule_screen: {"action":"accept_rule","say":"...","reason":"..."}
- 其他: {"action":"wait","say":"...","reason":"..."}
"""

def visible_prompt_state(st: dict, memory: Optional[dict] = None) -> dict:
    """只保留玩家可见信息：未揭示的杯不输出酒度/酒名。"""
    mem = memory or {}
    you = st.get('you') or {}
    fem = st.get('femme') or {}
    gls = []
    for g in st.get('glasses') or []:
        opened = bool(g.get('opened'))
        item = {'index': g.get('index'), 'opened': opened}
        if opened:
            item['alcohol'] = g.get('alcohol')
            item['name'] = g.get('name')
            item['mult'] = g.get('mult', 1.0)
        else:
            item['value'] = '?'
            item['name'] = '?'
        gls.append(item)
    cups_known = None
    dm = mem.get('cups_known')
    if isinstance(dm, list):
        cups_known = dm
    hand = []
    for c in st.get('hand') or []:
        name = c.get('name') or '?'
        info = card_db.CARDS.get(name, {})
        hand.append({
            'index': c.get('index', len(hand)),
            'name': name,
            'level': c.get('level', 1),
            'required': c.get('required', info.get('threshold', 0)),
            'targets': info.get('targets', 0),
            'immediate': bool(info.get('immediate')),
            'passive': bool(info.get('passive')),
            'effect': info.get('effect', ''),
            'hint': info.get('hint', ''),
            'sealed': bool(c.get('sealed')),
            'facedown': bool(c.get('facedown')),
        })
    rule_name = st.get('rule_name') or mem.get('rule_name') or ''
    rule_desc = st.get('rule_desc') or mem.get('rule_desc') or (card_db.rule_text(rule_name) if rule_name else '')
    return {
        'phase': st.get('phase'),
        'round': st.get('round'),
        'turn': (st.get('turn_raw') or 0) + 1,
        'coins': st.get('coins'),
        'you': {'current': you.get('alcohol'), 'limit': you.get('alcoholMax'), 'busted': you.get('busted')},
        'femme': {'current': fem.get('alcohol'), 'limit': fem.get('alcoholMax'), 'busted': fem.get('busted')},
        'draft_bottles': [{'alcohol': d.get('alcohol'), 'name': d.get('name')} for d in (st.get('draft') or [])],
        'cups': gls,
        'cups_known_values': cups_known,
        'hand_cards': hand,
        'rule_name': rule_name,
        'rule_desc': rule_desc,
        'hand_limit': st.get('hand_limit'),
    }

def _safe_int(v, lo, hi):
    if isinstance(v, bool) or v is None:
        return None
    try:
        n = int(v)
    except Exception:
        return None
    return n if lo <= n <= hi else None

def _playable_cards(st: dict):
    you = st.get('you') or {}
    cur = int(you.get('alcohol') or 0)
    out = []
    for c in st.get('hand') or []:
        nm = str(c.get('name') or '')
        info = card_db.CARDS.get(nm)
        if not info or info.get('passive') or info.get('negative'):
            continue
        if c.get('sealed') or c.get('facedown'):
            continue
        req = c.get('required')
        if req is None:
            req = info.get('threshold', 0)
        if cur < int(req or 0):
            continue
        out.append(c)
    return out

def _safe_two_cups(st: dict):
    """找出两只已揭示且合计安全的杯；返回下标列表或 None。"""
    you = st.get('you') or {}
    cur, lim = int(you.get('alcohol') or 0), int(you.get('alcoholMax') or 0)
    known = []
    for g in st.get('glasses') or []:
        if g.get('opened') and g.get('alcohol') is not None:
            try:
                known.append((int(g.get('alcohol')), int(g.get('index', 0))))
            except Exception:
                pass
    known.sort()
    if len(known) < 2:
        return None
    a, b = known[0], known[1]
    if cur + a[0] + b[0] < lim:
        return [a[1], b[1]]
    return None

def fallback_action(st: dict, ps: dict) -> dict:
    phase = st.get('phase')
    you = st.get('you') or {}
    cur, lim = int(you.get('alcohol') or 0), int(you.get('alcoholMax') or 0)
    if phase == 'bottle_draft':
        return {'action': 'lock', 'say': '这轮酒面不错，就它了。', 'reason': '按本地安全策略锁定当前三瓶。', '_fallback': True}
    if phase == 'card_play':
        cups = st.get('glasses') or []
        hidden = [g for g in cups if not g.get('opened')]
        playable = _playable_cards(st)
        for c in playable:
            nm = str(c.get('name') or '')
            ci = int(c.get('index', 0))
            if nm == '查验' and hidden:
                return {'action': 'play_card', 'card_index': ci, 'targets': [int(hidden[0].get('index', 0))],
                        'say': '先查验一只未知杯，稳一点。', 'reason': '手牌为可用的查验，先揭示未知杯。', '_fallback': True}
            if nm == '兴奋剂':
                return {'action': 'play_card', 'card_index': ci, 'targets': [],
                        'say': '打兴奋剂，提前攒减醉被动。', 'reason': '兴奋剂无目标且当前可打出。', '_fallback': True}
        for c in playable:
            nm = str(c.get('name') or '')
            ci = int(c.get('index', 0))
            if nm == '冷静' and cur >= max(2, lim // 2):
                return {'action': 'play_card', 'card_index': ci, 'targets': [],
                        'say': '喝高了，先用冷静降醉度。', 'reason': '当前醉度偏高，冷静可立即降低醉度。', '_fallback': True}
            if nm == '双杯双饮':
                t = _safe_two_cups(st)
                if t:
                    return {'action': 'play_card', 'card_index': ci, 'targets': t,
                            'say': '两杯都已知安全，双杯双饮。', 'reason': '两只已揭示杯合计不会爆上限。', '_fallback': True}
            if nm == '碎杯破局' and cur >= max(2, lim - 9):
                bad = [g for g in cups if g.get('opened') and g.get('alcohol') is not None and cur + int(g.get('alcohol')) >= lim]
                tgt = int(bad[0].get('index', 0)) if bad else (int(cups[0].get('index', 0)) if cups else None)
                if tgt is not None:
                    return {'action': 'play_card', 'card_index': ci, 'targets': [tgt],
                            'say': '快爆了，碎杯保命。', 'reason': '碎杯破局让你本回合不喝酒，规避爆上限。', '_fallback': True}
        return {'action': 'end_cards', 'say': '这轮不出牌，直接对决。', 'reason': '没有合适且安全的牌，进入选杯。', '_fallback': True}
    if phase == 'glasses':
        cups = st.get('glasses') or []
        safe = []
        for g in cups:
            if g.get('opened') and g.get('alcohol') is not None:
                try:
                    alc = int(g.get('alcohol'))
                except Exception:
                    continue
                if cur + alc < lim:
                    safe.append((alc, g.get('index', 0)))
        if safe:
            safe.sort()
            idx = safe[0][1]
            return {'action': 'choose_glass', 'cup': idx, 'say': '选已确认安全的杯。', 'reason': f'已揭示且安全的最小酒度杯（{safe[0][0]}度），避免超过上限。', '_fallback': True}
        hidden = [g for g in cups if not g.get('opened')]
        if hidden:
            h = hidden[0]
            return {'action': 'choose_glass', 'cup': h.get('index', 0), 'say': '没有已确认的安全杯，只能小赌一把。', 'reason': '已揭示的杯都会爆上限或不存在；选择未知杯。', '_fallback': True}
        if cups:
            cand = sorted([(int(g.get('alcohol') or 0), g.get('index', 0)) for g in cups])[0]
            return {'action': 'choose_glass', 'cup': cand[1], 'say': '只能选风险最低的杯。', 'reason': '所有杯都会达到/超过上限，选择酒度最低的。', '_fallback': True}
        return {'action': 'wait', 'say': '等画面稳定。', 'reason': '选杯阶段尚无可用杯。', '_fallback': True}
    if phase == 'rule_screen':
        return {'action': 'accept_rule', 'say': '接受这条规则。', 'reason': '不花硬币改规则，继续对局。', '_fallback': True}
    return {'action': 'wait', 'say': '等待进入下一步。', 'reason': '当前阶段没有可执行动作。', '_fallback': True}

def _extract_targets(act: dict):
    t = act.get('targets')
    if t is None:
        tg = act.get('target')
        if tg is None:
            t = []
        else:
            t = [tg]
    if isinstance(t, (int, str)):
        t = [t]
    if not isinstance(t, list):
        return None
    out = []
    for x in t:
        try:
            n = int(x)
        except Exception:
            return None
        out.append(n)
    return out

def validate_action(st: dict, act: dict) -> tuple[bool, str, dict]:
    """字段级校验 + 安全护栏。返回 (合法, 理由, 规范化动作)。"""
    phase = st.get('phase')
    if not isinstance(act, dict):
        return False, '模型输出不是对象', {}
    action = str(act.get('action') or '').strip().lower()
    out = {'action': action, 'say': str(act.get('say') or '')[:120], 'reason': str(act.get('reason') or '')[:400]}
    you = st.get('you') or {}
    cur, lim = int(you.get('alcohol') or 0), int(you.get('alcoholMax') or 0)
    if phase == 'bottle_draft':
        if action not in ('lock', 'reroll'):
            return False, '草稿阶段只能 lock/reroll', out
        return True, '', out
    if phase == 'card_play':
        hand = st.get('hand') or []
        cups = st.get('glasses') or []
        if action == 'end_cards':
            return True, '', out
        if action == 'play_card':
            if not hand:
                return False, '没有手牌', out
            ci = _safe_int(act.get('card_index', 0), 0, len(hand) - 1)
            if ci is None:
                return False, '手牌下标无效', out
            c = hand[ci]
            name = str(c.get('name') or '')
            info = card_db.CARDS.get(name)
            if not info:
                return False, f'未知卡牌：{name}', out
            if info.get('passive') or info.get('negative'):
                return False, f'「{name}」是被动牌，不能主动打出', out
            if c.get('sealed') or c.get('facedown'):
                return False, '手牌被封印/背面朝上，不能使用', out
            req = c.get('required')
            if req is None:
                req = info.get('threshold', 0)
            if cur < int(req or 0):
                return False, '当前醉度不足，不能打出该牌', out
            need_n = int(info.get('targets', 0))
            targets = _extract_targets(act)
            if targets is None:
                return False, 'targets 必须是杯下标数组', out
            if len(targets) != need_n:
                return False, f'「{name}」需要恰好 {need_n} 个杯目标，实际给了 {len(targets)} 个', out
            if len(set(targets)) != len(targets):
                return False, '卡牌目标杯不能重复', out
            for ti in targets:
                if ti < 0 or ti >= len(cups):
                    return False, f'杯下标无效：{ti}', out
            if name == '查验':
                if not any(not g.get('opened') for g in cups):
                    return False, '没有未知杯可查验', out
                if any(cups[ti].get('opened') for ti in targets):
                    return False, '查验目标必须是未揭示的杯', out
            if name == '双杯双饮':
                known_sum = 0
                all_known = True
                for ti in targets:
                    g = cups[ti]
                    if g.get('opened') and g.get('alcohol') is not None:
                        try:
                            known_sum += int(g.get('alcohol'))
                        except Exception:
                            all_known = False
                    else:
                        all_known = False
                # 最优情况都会爆时拒绝；已全部揭示且合计会爆时拒绝
                if all_known and cur + known_sum >= lim:
                    return False, f'双杯双饮的两只已揭示杯合计 {known_sum}，会使你达到/超过上限，拒绝执行', out
            if name == '恶魔的祝福':
                g = cups[targets[0]]
                if g.get('opened') and g.get('alcohol') is not None and int(g.get('alcohol')) <= 0:
                    return False, '恶魔的祝福用在非正值(水)杯上无效，拒绝执行', out
            out['card_index'] = ci
            out['targets'] = targets
            return True, '', out
        return False, '出牌阶段只能 play_card/end_cards', out
    if phase == 'glasses':
        if action != 'choose_glass':
            return False, '选杯阶段只能 choose_glass', out
        cups = st.get('glasses') or []
        idx = _safe_int(act.get('cup'), 0, max(0, len(cups) - 1))
        if idx is None or idx >= len(cups):
            return False, '杯下标无效', out
        g = cups[idx]
        if g.get('opened') and g.get('alcohol') is not None:
            try:
                alc = int(g.get('alcohol'))
            except Exception:
                alc = None
            if alc is not None and cur + alc >= lim:
                others_safe = False
                for j, h in enumerate(cups):
                    if j == idx or not h.get('opened'):
                        continue
                    try:
                        if cur + int(h.get('alcohol')) < lim:
                            others_safe = True
                    except Exception:
                        pass
                has_hidden = any(not h.get('opened') for h in cups)
                if others_safe or has_hidden:
                    return False, f'该杯已知会使你达到/超过上限（{cur}+{alc}>={lim}），拒绝执行', out
        out['cup'] = idx
        return True, '', out
    if phase == 'rule_screen':
        return True, '', {'action': 'accept_rule', 'say': out.get('say'), 'reason': out.get('reason')}
    return True, '', {'action': 'wait', 'say': out.get('say'), 'reason': out.get('reason')}

class Planner:
    def __init__(self, cfg: Optional[dict] = None, logger=None):
        self.cfg = cfg or load_config()
        self.client = ModelClient(self.cfg['ai'], logger)
        self.log = logger or (lambda s: None)
        self.last_decision = None
        self.last_ps = None
        self.last_error = ''

    def set_config(self, cfg: dict):
        self.cfg = cfg
        self.client = ModelClient(cfg['ai'], self.log)

    def decide(self, st: dict, memory: Optional[dict] = None, on_delta=None) -> dict:
        ps = visible_prompt_state(st, memory)
        self.last_ps = ps
        user = ('当前可见盘面（JSON）：\n' + json.dumps(ps, ensure_ascii=False, separators=(',', ':')) +
                '\n请根据以上盘面和规则输出下一步动作的 JSON。')
        phase = st.get('phase')
        hints = {
            'bottle_draft': '本阶段是草稿阶段，只能输出 lock 或 reroll，不能输出 play_card/choose_glass。',
            'card_play': '本阶段是出牌阶段，只能输出 play_card（card_index + targets）或 end_cards；targets 数量严格等于卡牌需要指定的杯数。',
            'glasses': '本阶段是选杯阶段，只能输出 choose_glass，并给出 cup 下标 0/1/2。此时不要输出卡牌动作。',
            'rule_screen': '本阶段是规则页，只能输出 accept_rule。',
        }
        if phase in hints:
            user += '\n' + hints[phase]
        t0 = time.time()
        try:
            act = self.client.chat_json(SYSTEM, user, max_predict=int(self.cfg['ai'].get('planner_max_predict', 360)), fmt=True)
            ok, why, norm = validate_action(st, act)
            if not ok:
                self.log(f'[模型动作被护栏拒绝] {why}；动作={json.dumps(act, ensure_ascii=False)[:220]}')
                fb = fallback_action(st, ps)
                fb['reason'] = '模型输出不符合当前阶段要求，已改用本地安全策略。'
                fb['_guard_message'] = why
                fb['_guard_rejected'] = True
                fb['_model_raw'] = act
                self.last_decision = fb
                self.last_error = why
                return fb
            norm['_elapsed'] = round(time.time() - t0, 2)
            self.last_decision = norm; self.last_error = ''
            return norm
        except VLMError as e:
            self.last_error = str(e)
            self.log(f'[模型调用失败] {e}')
            fb = fallback_action(st, ps)
            fb['_error'] = str(e)
            self.last_decision = fb
            return fb
        except Exception as e:
            self.last_error = f'{e.__class__.__name__}: {e}'
            self.log(f'[规划异常] {self.last_error}')
            fb = fallback_action(st, ps)
            fb['_error'] = self.last_error
            self.last_decision = fb
            return fb
