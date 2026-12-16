# -*- coding: utf-8 -*-
"""可选 MCP (Model Context Protocol) stdio 服务：把酒诡内部桥暴露成工具。
启动：python -m dgai.mcp_server
运行期间不依赖 GUI；游戏需已用 UE4SS 加载 DGAIBridge mod。"""
from __future__ import annotations
import json, sys, time
from typing import Any
from .bridge import load_config, GameBridge
from .planner2 import Planner, visible_prompt_state, validate_action, fallback_action
from . import cards as card_db

SERVER_INFO = {'name': 'dgai-bridge', 'version': '2.0.0'}

TOOLS = [
    {
        'name': 'get_game_state',
        'description': '读取《酒鬼女神的酒诡》当前内部盘面（只返回玩家可见信息：未揭示的酒杯值显示为 "?"）。返回 phase、回合、醉度、酒杯、手牌、草稿等。',
        'inputSchema': {'type': 'object', 'properties': {
            'cups_known': {'type': 'array', 'items': {'type': 'integer'}, 'description': '可选：本回合草稿三瓶的酒度多重集合（打乱前），帮助推断未知杯。'}},
            'additionalProperties': False},
    },
    {
        'name': 'ai_decide',
        'description': '用当前配置的模型（本地 Ollama 或 OpenAI 兼容 API）分析盘面，返回下一步建议动作 JSON（不会执行）。',
        'inputSchema': {'type': 'object', 'properties': {
            'cups_known': {'type': 'array', 'items': {'type': 'integer'}, 'description': '可选：本回合草稿三瓶的酒度多重集合。'}},
            'additionalProperties': False},
    },
    {
        'name': 'execute_action',
        'description': '执行一个 canonical 动作（来自 ai_decide 的返回）。支持 lock、reroll、play_card(仅查验)、end_cards、choose_glass、accept_rule。内部通过 UE4SS 直调，不模拟鼠标键盘。',
        'inputSchema': {'type': 'object', 'properties': {
            'action': {'type': 'object', 'description': '动作 JSON，例如 {"action":"choose_glass","cup":0}；需与当前阶段匹配并合法。'}},
            'required': ['action'], 'additionalProperties': False},
    },
    {
        'name': 'get_rulebook',
        'description': '返回内置的酒诡卡牌与梵诡规则知识库，便于外部 AI 做策略推理。',
        'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False},
    },
]

def _json_result(obj: Any, is_error: bool = False) -> dict:
    return {'content': [{'type': 'text', 'text': json.dumps(obj, ensure_ascii=False, indent=2)}], 'isError': is_error}

def _text_result(text: str, is_error: bool = False) -> dict:
    return {'content': [{'type': 'text', 'text': text}], 'isError': is_error}

def call_tool(name: str, args: dict) -> dict:
    bridge = GameBridge()
    cfg = load_config()
    if name == 'get_rulebook':
        return _json_result({'cards': card_db.CARDS, 'rules': card_db.RULES, 'immediate_cards': sorted(card_db.IMMEDIATE_CARDS), 'cup_target_cards': sorted(card_db.CUP_TARGET_CARDS)})
    if name == 'get_game_state':
        st = bridge.read_state()
        if not st or not st.get('ok'):
            return _text_result('游戏桥未连接：请确认游戏已启动、已进入对局、UE4SS 已加载 DGAIBridge。', True)
        if st.get('_age', 99) > 4.0:
            return _text_result(f'状态已过期 {st.get("_age")} 秒：请保持对局画面并确认 mod 在运行。', True)
        ps = visible_prompt_state(st, {'cups_known': args.get('cups_known')})
        ps['state_age_seconds'] = st.get('_age')
        return _json_result(ps)
    if name == 'ai_decide':
        st = bridge.read_state()
        if not st or not st.get('ok') or st.get('_age', 99) > 4.0:
            return _text_result('游戏桥未连接或状态过期。', True)
        planner = Planner(cfg)
        action = planner.decide(st, {'cups_known': args.get('cups_known')})
        return _json_result({'action': action, 'visible_state': visible_prompt_state(st, {'cups_known': args.get('cups_known')})})
    if name == 'execute_action':
        st = bridge.read_state()
        if not st or not st.get('ok') or st.get('_age', 99) > 4.0:
            return _text_result('游戏桥未连接或状态过期。', True)
        act = args.get('action')
        ok, why, norm = validate_action(st, act)
        if not ok:
            return _text_result('动作被护栏拒绝：' + why, True)
        logs = []
        from .controller import BridgeController
        ctrl = BridgeController(cfg, lambda k, d: logs.append(str(d)) if k == 'log' else None)
        ok_exec = ctrl._execute_action(st, norm, 0)
        return _json_result({'executed': bool(ok_exec), 'action': norm, 'log': logs})
    return _text_result('未知工具：' + name, True)

def handle(req: dict):
    method = req.get('method'); rid = req.get('id'); params = req.get('params') or {}
    if rid is None:
        return None  # notification
    if method == 'initialize':
        ver = params.get('protocolVersion') or '2024-11-05'
        return {'jsonrpc': '2.0', 'id': rid, 'result': {
            'protocolVersion': ver,
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': SERVER_INFO}}
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': rid, 'result': {}}
    if method == 'tools/list':
        return {'jsonrpc': '2.0', 'id': rid, 'result': {'tools': TOOLS}}
    if method == 'tools/call':
        name = params.get('name'); args = params.get('arguments') or {}
        try:
            result = call_tool(str(name), args if isinstance(args, dict) else {})
            return {'jsonrpc': '2.0', 'id': rid, 'result': result}
        except Exception as e:
            return {'jsonrpc': '2.0', 'id': rid, 'result': _text_result(f'工具执行失败：{type(e).__name__}: {e}', True)}
    return {'jsonrpc': '2.0', 'id': rid, 'error': {'code': -32601, 'message': 'Method not found: ' + str(method)}}

def main():
    try:
        sys.stdin.reconfigure(encoding='utf-8')
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        resp = handle(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + '\n'); sys.stdout.flush()

if __name__ == '__main__':
    main()
