# -*- coding: utf-8 -*-
"""Short command DSL for AI decisions. Legacy JSON actions are still accepted."""
from __future__ import annotations
import json, re

COMMAND_HELP = (
    "lock_bottle / reroll_bottle / end_cards / accept_rule / reroll_rule / "
    "select_cup_<1-3> / play_card_<1-based hand index>[_target_<1-3>...] / "
    "rank_cups_<first>_<second>_<third> / discard_card_<1-based hand index> / "
    "skip_animation / advance_dialogue / choose_option_<1-based> / continue_explore / wait"
)

_ALIASES = {
    'lock': 'lock', 'lock_bottle': 'lock', 'keep_bottle': 'lock', 'keep_bottles': 'lock',
    'reroll': 'reroll', 'reroll_bottle': 'reroll', 'change_bottle': 'reroll',
    'end_cards': 'end_cards', 'duel': 'end_cards', 'end_card': 'end_cards',
    'accept_rule': 'accept_rule', 'accept': 'accept_rule',
    'reroll_rule': 'reroll_rule', 'change_rule': 'reroll_rule',
    'skip_animation': 'skip_animation', 'skip': 'skip_animation', 'skip_anim': 'skip_animation',
    'advance_dialogue': 'advance_dialogue', 'advance': 'advance_dialogue', 'dialogue': 'advance_dialogue',
    'continue_explore': 'continue_explore', 'explore': 'continue_explore',
    'confirm': 'confirm', 'wait': 'wait', 'none': 'wait',
}

def _strip_wrappers(line: str) -> str:
    s = str(line or '').strip()
    s = s.strip('`').strip()
    s = s.strip('。.;；,，!！')
    if s.startswith('{') and s.endswith('}'):
        return s
    s = s.replace('`', '')
    return s.strip()

def parse_dsl(text: str):
    """Parse short command text. Returns action dict or None. Reason is optional text after | or #, or a second line."""
    if not text:
        return None
    raw = str(text).strip()
    # fenced block
    raw = re.sub(r'^```[a-zA-Z0-9_-]*', '', raw).strip()
    raw = re.sub(r'```$', '', raw).strip()
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return None
    first = _strip_wrappers(lines[0])
    if not first or first.startswith('{'):
        return None
    reason = ''
    rest_lines = []
    # take command token line; optional pipe/hash reason
    body = first
    for sep in ('|', '#', '//'):
        if sep in body:
            parts = body.split(sep, 1)
            body = parts[0].strip()
            reason = parts[1].strip()
            break
    tokens = body.replace('，', ' ').replace(',', ' ').split()
    if not tokens:
        return None
    cmd = tokens[0].strip('`').strip('。.;；,，').lower()
    # If model wrote a short sentence like 'select_cup_2' plus explanation words, still parse first token.
    if len(lines) > 1:
        rest_lines = lines[1:]
    if not reason and rest_lines:
        reason = ' '.join(rest_lines)
    say = ''
    reason = reason.strip()[:300]
    if cmd in _ALIASES:
        return {'action': _ALIASES[cmd], 'say': say, 'reason': reason}
    m = re.fullmatch(r'(?:select_cup|choose_glass|choose_cup|cup)_(\d+)', cmd)
    if m:
        return {'action': 'choose_glass', 'cup': int(m.group(1)) - 1, 'say': say, 'reason': reason}
    m = re.fullmatch(r'play_card_(\d+)(?:_(.+))?', cmd)
    if m:
        idx = int(m.group(1)) - 1
        tail = m.group(2) or ''
        targets = []
        if tail:
            if tail.startswith('target_') or tail.startswith('targets_'):
                tail = tail.split('_', 1)[1]
            elif not tail.replace('_', '').isdigit():
                return None
            for piece in tail.split('_target_'):
                for t in piece.split('_'):
                    if t.strip().isdigit():
                        targets.append(int(t) - 1)
        return {'action': 'play_card', 'card_index': idx, 'targets': targets, 'say': say, 'reason': reason}
    m = re.fullmatch(r'(?:rank_cups|cup_order|goddess_rank)_(\d+)_(\d+)_(\d+)', cmd)
    if m:
        order = [int(m.group(i)) - 1 for i in (1, 2, 3)]
        return {'action': 'rank_cups', 'order': order, 'say': say, 'reason': reason}
    m = re.fullmatch(r'(?:discard_card|discard)_(\d+)', cmd)
    if m:
        return {'action': 'discard_card', 'card_index': int(m.group(1)) - 1, 'say': say, 'reason': reason}
    m = re.fullmatch(r'(?:choose_option|select_option|option)_(\d+)', cmd)
    if m:
        return {'action': 'choose_option', 'index': int(m.group(1)) - 1, 'say': say, 'reason': reason}
    return None

def parse_decision(text: str):
    """DSL first, JSON fallback. Returns (action_dict_or_None, parser_kind)."""
    a = parse_dsl(text)
    if a is not None:
        return a, 'dsl'
    t = str(text or '').strip()
    t = re.sub(r'^```(?:json)?\s*', '', t, flags=re.I)
    t = re.sub(r'\s*```$', '', t)
    try:
        obj = json.loads(t)
        if isinstance(obj, dict) and obj.get('action'):
            return obj, 'json'
    except Exception:
        pass
    i, j = t.find('{'), t.rfind('}')
    if i != -1 and j > i:
        try:
            obj = json.loads(t[i:j + 1])
            if isinstance(obj, dict) and obj.get('action'):
                return obj, 'json'
        except Exception:
            pass
    return None, 'none'

def format_action(act: dict) -> str:
    if not isinstance(act, dict): return ''
    a = str(act.get('action') or '')
    if a == 'choose_glass':
        try: return f'select_cup_{int(act.get("cup", 0)) + 1}'
        except Exception: return 'select_cup_1'
    if a == 'play_card':
        s = f'play_card_{int(act.get("card_index", 0)) + 1}'
        for t in (act.get('targets') or []):
            s += f'_target_{int(t) + 1}'
        return s
    if a == 'choose_option':
        try: return f'choose_option_{int(act.get("index", 0)) + 1}'
        except Exception: return 'choose_option_1'
    if a == 'rank_cups':
        try: return 'rank_cups_' + '_'.join(str(int(i) + 1) for i in (act.get('order') or []))
        except Exception: return 'rank_cups_1_2_3'
    if a == 'discard_card':
        try: return f'discard_card_{int(act.get("card_index", 0)) + 1}'
        except Exception: return 'discard_card_1'
    return {'lock': 'lock_bottle', 'reroll': 'reroll_bottle', 'end_cards': 'end_cards',
            'accept_rule': 'accept_rule', 'reroll_rule': 'reroll_rule', 'skip': 'skip_animation',
            'advance': 'advance_dialogue', 'continue_explore': 'continue_explore', 'wait': 'wait'}.get(a, a)


def dsl_for_phase(st: dict, side: str = 'player') -> str:
    """One-line command hint for the current phase."""
    phase = st.get('phase')
    if phase == 'bottle_draft':
        return 'lock_bottle 或 reroll_bottle'
    if phase == 'card_play':
        if st.get('discard_mode') and (st.get('hand_count') or len(st.get('hand') or [])) > (st.get('hand_limit') or 0):
            return '弃牌：discard_card_<手牌1起>'
        return 'end_cards 或 play_card_<手牌1起>[_target_<杯1起>...]（不需要目标的牌不加 target）'
    if phase == 'glasses':
        if side == 'goddess':
            return 'rank_cups_<第一>_<第二>_<第三>（1-3 杯号，按最想喝到最不想喝排序，不重复）'
        return 'select_cup_<1-3>'
    if phase == 'rule_screen':
        return 'accept_rule 或 reroll_rule'
    if phase == 'rule_change' or phase == 'choice':
        n = len(st.get('choices') or [])
        return f'choose_option_<1-{max(1, n)}>' if n else 'wait'
    return 'wait / skip_animation / advance_dialogue / choose_option_<1起>'

def dsl_for_phase(phase: str) -> str:
    return {
        'bottle_draft': 'lock_bottle 或 reroll_bottle',
        'card_play': 'play_card_<手牌序号1起>[_target_<杯序号1起>...] 或 end_cards',
        'glasses': 'select_cup_<1|2|3>',
        'rule_screen': 'accept_rule 或 reroll_rule',
    }.get(phase, 'wait')


def describe_action(act: dict, state: dict | None = None) -> str:
    """Human-friendly Chinese title for an action (never exposes raw DSL to players)."""
    if not isinstance(act, dict):
        return ''
    a = str(act.get('action') or '')
    st = state or {}
    hand = st.get('hand') or []
    try:
        if a == 'lock':
            return '锁定三瓶（就是它了）'
        if a == 'reroll':
            return '更改酒单'
        if a == 'end_cards':
            return '不出牌，点「对决」'
        if a == 'accept_rule':
            return '接受这条规则'
        if a == 'reroll_rule':
            return '花金币更换规则'
        if a == 'discard_card':
            ci = int(act.get('card_index') or 0)
            nm = hand[ci].get('name', '') if 0 <= ci < len(hand) else ''
            return ('弃掉第 %d 张手牌' % (ci + 1)) + (('「%s」' % nm) if nm else '')
        if a == 'play_card':
            ci = int(act.get('card_index') or 0)
            nm = hand[ci].get('name', '手牌') if 0 <= ci < len(hand) else '手牌'
            s = '打出「%s」' % nm
            tg = act.get('targets') or []
            if tg:
                s += '，目标：' + '、'.join('第%d只杯' % (int(t) + 1) for t in tg)
            return s
        if a == 'choose_glass':
            return '选择第 %d 只杯' % (int(act.get('cup', 0)) + 1)
        if a == 'rank_cups':
            order = [int(x) + 1 for x in (act.get('order') or [])]
            return '女神选杯优先级：' + ' → '.join('第%d只' % x for x in order if 1 <= x <= 9)
        if a == 'choose_option':
            return '选择第 %d 个选项' % (int(act.get('index', 0)) + 1)
        if a == 'skip_animation':
            return '跳过当前演出'
        if a == 'advance_dialogue':
            return '推进对话'
        if a == 'continue_explore':
            return '继续探索'
        if a == 'wait':
            return '等待画面'
    except Exception:
        pass
    return str(a or '')
