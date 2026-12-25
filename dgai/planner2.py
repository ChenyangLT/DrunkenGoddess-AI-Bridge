# -*- coding: utf-8 -*-
"""把内部状态翻译成可见盘面，并请求/校验决策。优先短指令，旧 JSON 兜底。"""
from __future__ import annotations
import copy, json, time
from typing import Optional
from .bridge import load_config
from .vision import ModelClient, VLMError
from . import cards as card_db
from .dsl import parse_decision, format_action, dsl_for_phase

_RULES = """你在玩桌游《酒鬼女神的酒诡》的喝酒对决，做决策要快、短、准。
- 每回合三瓶公开酒倒进三只杯并盖住；玩家与梵各喝一杯。醉度达到或超过上限就输（等于上限也输）。
- 水=-3，酒通常1/5/9，特殊杯可能倍增高。未揭示杯是"?"；draft_bottles 只是值的多重集合，不代表杯位。
- 酒诡卡需当前醉度>=required 才能打；被动牌不能打；立即牌会结束出牌、必须最后打。卡牌 target 数见 hand_cards。
- 需要目标时 targets 是杯下标0起；选杯时 cup 是0起。
- 不要选已知会让自己达到/超过上限的杯。目标：让对手先醉倒。
- 只输出一行短指令，可用 | 加一句理由；不要JSON、markdown或长推演。"""

_JSON_HINT = """
JSON 兜底格式：bottle_draft → {"action":"lock"|"reroll"}；card_play → {"action":"play_card","card_index":0起,"targets":[...]} 或 {"action":"end_cards"}；glasses → 玩家 {"action":"choose_glass","cup":0起} / 女神 {"action":"rank_cups","order":[0,1,2]}；rule_screen → {"action":"accept_rule"|"reroll_rule"}；弃牌 → {"action":"discard_card","card_index":0起}。"""

def build_system(side='player'):
    who = '玩家' if side != 'goddess' else '梵（女神，接管内置女神）'
    goal = '让梵先醉倒，同时自己别醉倒' if side != 'goddess' else '让玩家先醉倒，同时自己别醉倒'
    return _RULES + f'\n你替{who}做决定，目标：{goal}。'


def apply_peek(st: dict, peek: bool = False) -> dict:
    """按侧开启透视时，给未揭示杯补上真实度数和名字（不改变 opened 标志）。"""
    if not peek:
        return st
    out = copy.deepcopy(st)
    for g in out.get('glasses') or []:
        if g.get('alcohol') is None and g.get('true_alcohol') is not None:
            g['alcohol'] = g.get('true_alcohol')
            g['peeked'] = True
        if (g.get('name') in (None, '?')) and g.get('true_name'):
            g['name'] = g.get('true_name')
            g['peeked'] = True
    return out


def _known_alc(g: dict):
    a = g.get('alcohol')
    if a is None:
        return None
    try:
        return int(a)
    except Exception:
        return None


def visible_prompt_state(st: dict, memory: Optional[dict] = None, peek: bool = False, side: str = 'player') -> dict:
    mem = memory or {}
    you = st.get('you') or {}
    fem = st.get('femme') or {}
    gls = []
    for g in st.get('glasses') or []:
        opened = bool(g.get('opened'))
        item = {'index': g.get('index'), 'opened': opened}
        if opened or (peek and (g.get('peeked') or g.get('true_alcohol') is not None)):
            item['alcohol'] = g.get('alcohol') if g.get('alcohol') is not None else g.get('true_alcohol')
            item['name'] = g.get('name') if g.get('name') not in (None, '?') else g.get('true_name', '?')
            item['mult'] = g.get('mult', 1.0)
            if not opened:
                item['peeked'] = True
        else:
            item['value'] = '?'
            item['name'] = '?'
        gls.append(item)
    cups_known = mem.get('cups_known') if isinstance(mem.get('cups_known'), list) else None
    hand = []
    cur = int(you.get('alcohol') or 0)
    for c in st.get('hand') or []:
        name = c.get('name') or '?'
        info = card_db.CARDS.get(name, {})
        req = c.get('required', info.get('threshold', 0)) or 0
        passive = bool(info.get('passive') or info.get('negative'))
        sealed = bool(c.get('sealed') or c.get('facedown'))
        hand.append({
            'index': c.get('index', len(hand)), 'name': name, 'level': c.get('level', 1),
            'required': req, 'targets': info.get('targets', 0), 'immediate': bool(info.get('immediate')),
            'passive': passive, 'playable': bool(not passive and not sealed and cur >= int(req)),
            'effect': info.get('effect', ''), 'hint': info.get('hint', ''),
            'sealed': bool(c.get('sealed')), 'facedown': bool(c.get('facedown')),
        })
    rule_name = st.get('rule_name') or mem.get('rule_name') or ''
    rule_desc = st.get('rule_desc') or mem.get('rule_desc') or (card_db.rule_text(rule_name) if rule_name else '')
    hc = st.get('handchoice') or {}
    out = {
        'phase': st.get('phase'), 'round': st.get('round'), 'turn': (st.get('turn_raw') or 0) + 1,
        'coins': st.get('coins'),
        'you': {'current': you.get('alcohol'), 'limit': you.get('alcoholMax'), 'busted': you.get('busted')},
        'femme': {'current': fem.get('alcohol'), 'limit': fem.get('alcoholMax'), 'busted': fem.get('busted')},
        'draft_bottles': [{'alcohol': d.get('alcohol'), 'name': d.get('name')} for d in (st.get('draft') or [])],
        'cups': gls, 'cups_known_values': cups_known, 'hand_cards': hand,
        'hand_limit': st.get('hand_limit'), 'hand_count': st.get('hand_count', len(hand)),
        'discard_mode': bool(st.get('discard_mode')),
        'discard_selected': st.get('discard_selected', 0),
        'rule_name': rule_name, 'rule_desc': rule_desc,
    }
    if st.get('choices'):
        out['choices'] = st.get('choices')
    if hc:
        out['options'] = [hc.get('left'), hc.get('right')]
    if st.get('phase') in ('unknown', 'choice') and st.get('choices'):
        out['choices'] = st.get('choices')
    return out


def _safe_int(v, lo, hi):
    if isinstance(v, bool) or v is None:
        return None
    try:
        n = int(v)
    except Exception:
        return None
    return n if lo <= n <= hi else None


def _playable_cards(st: dict):
    cur = int((st.get('you') or {}).get('alcohol') or 0)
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
    cur = int((st.get('you') or {}).get('alcohol') or 0)
    lim = int((st.get('you') or {}).get('alcoholMax') or 0)
    known = []
    for g in st.get('glasses') or []:
        a = _known_alc(g)
        if a is not None and (g.get('opened') or g.get('peeked')):
            known.append((a, int(g.get('index', 0))))
    known.sort()
    if len(known) >= 2 and cur + known[0][0] + known[1][0] < lim:
        return [known[0][1], known[1][1]]
    return None


def _rank_cups_for_femme(st: dict):
    fem = st.get('femme') or {}
    cur, lim = int(fem.get('alcohol') or 0), int(fem.get('alcoholMax') or 0)
    cups = st.get('glasses') or []
    scored = []
    for pos, g in enumerate(cups):
        idx = int(g.get('index', pos))
        a = _known_alc(g)
        if a is not None:
            safe = (cur + a < lim)
            # 已知安全：按度数从低到高（稳妥保命）；已知会爆：最后
            scored.append(((1 if safe else 3), a if safe else 0, idx))
        else:
            scored.append((2, 0, idx))
    scored.sort()
    return [x[2] for x in scored] or list(range(len(cups)))


def fallback_action(st: dict, ps: dict, side: str = 'player') -> dict:
    phase = st.get('phase')
    you = st.get('you') or {}
    cur, lim = int(you.get('alcohol') or 0), int(you.get('alcoholMax') or 0)
    if st.get('discard_mode') and (st.get('hand_count') or len(st.get('hand') or [])) > (st.get('hand_limit') or 0):
        if side == 'player':
            hand = st.get('hand') or []
            pick = 0
            for i, c in enumerate(hand):
                if c.get('name') == '烂醉':
                    pick = i; break
            return {'action': 'discard_card', 'card_index': pick, 'say': '弃掉最没用的牌。', 'reason': '手牌超上限，按本地策略弃牌。', '_fallback': True}
        return {'action': 'wait', 'say': '等待玩家弃牌。', 'reason': '弃牌由玩家侧处理。', '_fallback': True}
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
                        'say': '先查验一只未知杯。', 'reason': '手牌为可用的查验，先揭示未知杯。', '_fallback': True}
            if nm == '兴奋剂':
                return {'action': 'play_card', 'card_index': ci, 'targets': [],
                        'say': '打兴奋剂攒减醉被动。', 'reason': '兴奋剂无目标且当前可打出。', '_fallback': True}
        for c in playable:
            nm = str(c.get('name') or '')
            ci = int(c.get('index', 0))
            if nm == '冷静' and cur >= max(2, lim // 2):
                return {'action': 'play_card', 'card_index': ci, 'targets': [],
                        'say': '先用冷静降醉度。', 'reason': '当前醉度偏高，冷静可立即降低醉度。', '_fallback': True}
            if nm == '双杯双饮':
                t = _safe_two_cups(st)
                if t:
                    return {'action': 'play_card', 'card_index': ci, 'targets': t,
                            'say': '两杯都已知安全，双杯双饮。', 'reason': '两只已揭示杯合计不会爆上限。', '_fallback': True}
            if nm == '碎杯破局' and any((_known_alc(g) or -99) + cur >= lim for g in cups if _known_alc(g) is not None):
                bad = [g for g in cups if _known_alc(g) is not None and cur + _known_alc(g) >= lim]
                tgt = int(bad[0].get('index', 0))
                return {'action': 'play_card', 'card_index': ci, 'targets': [tgt],
                        'say': '快爆了，碎杯保命。', 'reason': '碎杯破局让你本回合不喝酒。', '_fallback': True}
            if nm == '错乱之钟':
                playable_cups = sorted([(g.get('index', 0), _known_alc(g)) for g in cups if _known_alc(g) is not None])
                if len(playable_cups) >= 2:
                    t = [playable_cups[-1][0], playable_cups[-2][0]]
                    return {'action': 'play_card', 'card_index': ci, 'targets': t,
                            'say': '敲钟，让梵喝两杯高度酒。', 'reason': '错乱之钟让高醉度杯给梵。', '_fallback': True}
        return {'action': 'end_cards', 'say': '这轮不出牌，直接对决。', 'reason': '没有合适且安全的牌。', '_fallback': True}
    if phase == 'glasses':
        cups = st.get('glasses') or []
        if side == 'goddess':
            return {'action': 'rank_cups', 'order': _rank_cups_for_femme(st), 'say': '按最稳妥的顺序喝。', 'reason': '先喝已知安全杯，避开会爆上限的杯。', '_fallback': True}
        known_safe = []
        for g in cups:
            a = _known_alc(g)
            if a is not None and (g.get('opened') or g.get('peeked')) and cur + a < lim:
                known_safe.append((a, int(g.get('index', 0))))
        if known_safe:
            known_safe.sort()
            return {'action': 'choose_glass', 'cup': known_safe[0][1], 'say': '选已确认安全的杯。', 'reason': f'已揭示的最低安全酒度（{known_safe[0][0]}度）。', '_fallback': True}
        hidden = [g for g in cups if _known_alc(g) is None]
        if hidden:
            return {'action': 'choose_glass', 'cup': int(hidden[0].get('index', 0)), 'say': '没有已确认的安全杯，小赌一把。', 'reason': '已揭示杯都会爆上限或不存在；选择未知杯。', '_fallback': True}
        if cups:
            cand = sorted([(int(_known_alc(g) or 0), int(g.get('index', 0))) for g in cups])[0]
            return {'action': 'choose_glass', 'cup': cand[1], 'say': '只能选风险最低的杯。', 'reason': '所有杯都会达到/超过上限，选酒度最低的。', '_fallback': True}
        return {'action': 'wait', 'say': '等画面稳定。', 'reason': '选杯阶段尚无可用杯。', '_fallback': True}
    if phase == 'rule_screen':
        return {'action': 'accept_rule', 'say': '接受这条规则。', 'reason': '不花硬币改规则，继续对局。', '_fallback': True}
    return {'action': 'wait', 'say': '等待进入下一步。', 'reason': '当前阶段没有可执行动作。', '_fallback': True}


def _extract_targets(act: dict):
    t = act.get('targets')
    if t is None:
        tg = act.get('target')
        t = [] if tg is None else [tg]
    if isinstance(t, (int, str)):
        t = [t]
    if not isinstance(t, list):
        return None
    out = []
    for x in t:
        n = _safe_int(x, -99, 99)
        if n is None:
            return None
        out.append(n)
    return out


def validate_action(st: dict, act: dict, side: str = 'player') -> tuple[bool, str, dict]:
    phase = st.get('phase')
    if not isinstance(act, dict):
        return False, '模型输出不是对象', {}
    action = str(act.get('action') or '').strip().lower()
    out = {'action': action, 'say': str(act.get('say') or '')[:120], 'reason': str(act.get('reason') or '')[:400]}
    you = st.get('you') or {}
    cur, lim = int(you.get('alcohol') or 0), int(you.get('alcoholMax') or 0)
    if phase == 'card_play' and st.get('discard_mode') and (st.get('hand_count') or len(st.get('hand') or [])) > (st.get('hand_limit') or 0):
        if action != 'discard_card':
            return False, '手牌超上限：必须先 discard_card_<手牌1起>', out
        hand = st.get('hand') or []
        ci = _safe_int(act.get('card_index', 0), 0, len(hand) - 1)
        if ci is None:
            return False, '弃牌手牌下标无效', out
        out['card_index'] = ci
        return True, '', out
    if phase == 'bottle_draft':
        if action not in ('lock', 'reroll'):
            return False, '草稿阶段只能 lock_bottle/reroll_bottle', out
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
                    a = _known_alc(g)
                    if a is not None and (g.get('opened') or g.get('peeked')):
                        known_sum += a
                    else:
                        all_known = False
                if all_known and cur + known_sum >= lim:
                    return False, f'双杯双饮的两只已知杯合计 {known_sum}，会使你达到/超过上限，拒绝执行', out
            if name == '恶魔的祝福':
                g = cups[targets[0]]
                a = _known_alc(g)
                if a is not None and a <= 0:
                    return False, '恶魔的祝福用在非正值(水)杯上无效，拒绝执行', out
            out['card_index'] = ci
            out['targets'] = targets
            return True, '', out
        return False, '出牌阶段只能 play_card/end_cards', out
    if phase == 'glasses':
        cups = st.get('glasses') or []
        if action == 'rank_cups':
            order = act.get('order')
            if not isinstance(order, list):
                return False, 'rank_cups 需要 order 数组', out
            nums = []
            for x in order:
                n = _safe_int(x, 0, len(cups) - 1)
                if n is None:
                    return False, 'rank_cups 次序下标无效', out
                nums.append(n)
            if sorted(nums) != list(range(len(cups))):
                return False, 'rank_cups 必须是 0..杯数-1 的一个排列', out
            out['order'] = nums
            return True, '', out
        if action != 'choose_glass':
            return False, '选杯阶段只能 select_cup_<1-3>' + ('（女神侧用 rank_cups）' if side == 'goddess' else ''), out
        idx = _safe_int(act.get('cup'), 0, max(0, len(cups) - 1))
        if idx is None or idx >= len(cups):
            return False, '杯下标无效', out
        if side == 'goddess':
            rest = [j for j in range(len(cups)) if j != idx]
            out = {'action': 'rank_cups', 'order': [idx] + rest, 'say': out.get('say'), 'reason': out.get('reason')}
            return True, '', out
        g = cups[idx]
        a = _known_alc(g)
        if a is not None and (g.get('opened') or g.get('peeked')) and cur + a >= lim:
            others_safe = False
            for j, h in enumerate(cups):
                if j == idx:
                    continue
                ha = _known_alc(h)
                if ha is not None and (h.get('opened') or h.get('peeked')) and cur + ha < lim:
                    others_safe = True
            has_hidden = any(_known_alc(h) is None for h in cups)
            if others_safe or has_hidden:
                return False, f'该杯已知会使你达到/超过上限（{cur}+{a}>={lim}），拒绝执行', out
        out['cup'] = idx
        return True, '', out
    if phase == 'rule_screen':
        if action not in ('accept_rule', 'reroll_rule'):
            return False, '规则页只能 accept_rule 或 reroll_rule', out
        return True, '', out
    if action in ('wait', 'skip_animation', 'advance_dialogue', 'continue_explore'):
        return True, '', out
    if action == 'choose_option':
        choices = st.get('choices') or []
        idx = _safe_int(act.get('index', 0), 0, max(0, len(choices) - 1)) if choices else 0
        if idx is None:
            return False, '选项下标无效', out
        out['index'] = idx
        return True, '', out
    return False, '未知或当前阶段不允许的动作', out


class Planner:
    def __init__(self, cfg: Optional[dict] = None, logger=None, side: str = 'player'):
        self.cfg = cfg or load_config()
        self.log = logger or (lambda s: None)
        self.side = side
        self.last_decision = None
        self.last_ps = None
        self.last_error = ''
        self.last_raw = ''
        self.last_usage = {}
        self._make_client()

    def _ai_cfg(self):
        if self.side == 'goddess':
            g = self.cfg.get('ai_goddess') or {}
            if g.get('use_player'):
                return self.cfg.get('ai') or {}
            if g.get('model') or g.get('base_url'):
                return g
        return self.cfg.get('ai') or {}

    def _make_client(self):
        self.client = ModelClient(self._ai_cfg(), self.log)

    def set_config(self, cfg: dict):
        self.cfg = cfg
        self._make_client()

    def _remember_usage(self):
        try:
            self.last_usage = dict(self.client.last_usage or {})
        except Exception:
            self.last_usage = {}

    def decide(self, st: dict, memory: Optional[dict] = None, on_delta=None, memory_text: str = '',
               peek: bool = False, side: Optional[str] = None) -> dict:
        side = side or self.side
        st_use = apply_peek(st, peek)
        ps = visible_prompt_state(st_use, memory, peek=peek, side=side)
        self.last_ps = ps
        system = build_system(side)
        user = ('盘面（可见信息 JSON）：' + json.dumps(ps, ensure_ascii=False, separators=(',', ':')))
        if memory_text:
            user += '\n记忆：' + str(memory_text)[:1600]
        _phase = st_use.get('phase') or ''
        _allowed = dsl_for_phase(_phase)
        if _phase == 'glasses' and side == 'goddess':
            _allowed = 'rank_cups_<1|2|3>_<1|2|3>_<1|2|3>（按你希望女神喝下的顺序排列三杯）'
        elif _phase == 'card_play' and st_use.get('discard_mode') and (st_use.get('hand_count') or 0) > (st_use.get('hand_limit') or 0):
            _allowed = 'discard_card_<1..n>（弃掉一张超限手牌）'
        user += '\n本阶段只输出：' + _allowed
        t0 = time.time()
        raw = ''
        try:
            max_predict = int(self._ai_cfg().get('planner_max_predict', 160) or 160)
            temp = float(self._ai_cfg().get('temperature', 0.25) or 0.25)
            raw = self.client.chat_text(system, user, max_predict=max_predict, temperature=temp)
            self.last_raw = raw
            act, how = parse_decision(raw)
            ok = False; why = ''
            norm = {}
            if isinstance(act, dict):
                ok, why, norm = validate_action(st_use, act, side=side)
                if ok:
                    norm['_elapsed'] = round(time.time() - t0, 2)
                    norm['_parser'] = how
                    norm['_raw'] = raw[:600]
                    norm['_dsl'] = format_action(norm)
                    self._remember_usage()
                    norm['_usage'] = dict(self.last_usage)
                    self.last_decision = norm; self.last_error = ''
                    return norm
                self.log(f'[护栏拒绝] {why}；原始输出={raw[:180]}')
            # 短指令失败 → 旧 JSON 兜底一次
            try:
                jsys = system + _JSON_HINT
                jusr = user + '\n请只输出 JSON 对象。'
                act2 = self.client.chat_json(jsys, jusr, max_predict=max(240, max_predict), fmt=True)
                ok2, why2, norm2 = validate_action(st_use, act2, side=side)
                if ok2:
                    norm2['_elapsed'] = round(time.time() - t0, 2)
                    norm2['_parser'] = 'json_fallback'
                    norm2['_raw'] = raw[:600]
                    norm2['_dsl'] = format_action(norm2)
                    self._remember_usage()
                    norm2['_usage'] = dict(self.last_usage)
                    self.last_decision = norm2; self.last_error = ''
                    self.log(f'[短指令未通过，已用 JSON 兜底] {why or why2}')
                    return norm2
                why = why2 or why
            except Exception as e2:
                self.log(f'[JSON 兜底失败] {e2}')
            self._remember_usage()
            fb = fallback_action(st_use, ps, side=side)
            fb['reason'] = '模型输出不符合当前阶段要求，已改用本地安全策略。'
            fb['_guard_message'] = why
            fb['_guard_rejected'] = True
            fb['_raw'] = raw[:600]
            fb['_model_raw'] = act
            fb['_dsl'] = format_action(fb)
            fb['_elapsed'] = round(time.time() - t0, 2)
            fb['_usage'] = dict(self.last_usage)
            self.last_decision = fb
            return fb
        except VLMError as e:
            self.last_error = str(e)
            self.log(f'[模型调用失败] {e}')
            self._remember_usage()
            fb = fallback_action(st_use, ps, side=side)
            fb['_error'] = str(e)
            fb['_dsl'] = format_action(fb)
            fb['_elapsed'] = round(time.time() - t0, 2)
            fb['_usage'] = dict(self.last_usage)
            self.last_decision = fb
            return fb
        except Exception as e:
            self.last_error = f'{e.__class__.__name__}: {e}'
            self.log(f'[规划异常] {self.last_error}')
            self._remember_usage()
            fb = fallback_action(st_use, ps, side=side)
            fb['_error'] = self.last_error
            fb['_dsl'] = format_action(fb)
            fb['_elapsed'] = round(time.time() - t0, 2)
            fb['_usage'] = dict(self.last_usage)
            self.last_decision = fb
            return fb

SYSTEM = build_system('player')
