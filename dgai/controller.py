# -*- coding: utf-8 -*-
"""内部桥控制器 v3：双 AI、短指令、记忆、透视、跳过与完全接管。不模拟前台键鼠。"""
from __future__ import annotations
import copy, queue, threading, time, traceback
from typing import Callable, Optional
from .bridge import GameBridge, BridgeError
from .planner2 import (Planner, fallback_action, visible_prompt_state, validate_action,
                       apply_peek, build_system, SYSTEM)
from .dsl import format_action, parse_decision
from .memory import MemoryStore
from . import cards as card_db
from . import deepseek as ds

MODE_LABELS = {
    'human': '人机参谋（你操作，AI 只建议）',
    'auto': '玩家 AI 代打（对抗内置女神）',
    'goddess': '本地女神接管（你 vs 本地女神 AI）',
    'ai_vs_ai': '本地 AI 对 AI（双 AI 接管）',
    'peek': '纯透视（只显示真实酒度，不启用 AI）',
}
BATTLE_PHASES = ('bottle_draft', 'card_play', 'glasses', 'rule_screen')
ACTION_LABEL = {
    'lock': '锁定三瓶', 'reroll': '更改酒单', 'play_card': '打出卡牌', 'end_cards': '结束出牌（对决）',
    'choose_glass': '选择酒杯', 'accept_rule': '接受规则', 'reroll_rule': '更换规则',
    'discard_card': '弃牌', 'rank_cups': '安排女神酒杯顺序', 'choose_option': '选择剧情选项',
    'skip_animation': '跳过演出', 'advance_dialogue': '推进对话', 'continue_explore': '继续探索', 'wait': '等待',
}

def mode_flags(mode: str) -> dict:
    return {
        'player_auto': mode in ('auto', 'ai_vs_ai'),
        'player_advice': mode == 'human',
        'goddess_auto': mode in ('goddess', 'ai_vs_ai'),
        'peek': mode == 'peek',
    }

def _default_context_limit(provider: str) -> int:
    if provider == 'deepseek':
        return 128000
    if provider == 'ollama':
        return 65536
    return 128000


class BridgeController:
    def __init__(self, cfg: dict, emit: Callable[[str, object], None], logger=None):
        self.cfg = cfg
        self.emit = emit or (lambda k, d: None)
        self.logfn = logger or (lambda s: None)
        self.bridge = GameBridge()
        self.player_planner = Planner(cfg, self._log, side='player')
        self.goddess_planner = Planner(cfg, self._log, side='goddess')
        self.planner = self.player_planner
        self.memory_store = MemoryStore()
        self.mode = 'human'
        self.active = False
        self._thread = None
        self._gen = 0
        self._state = None
        self._memory = {}
        self._manual = queue.Queue()
        self._decide_now = threading.Event()
        self._lock = threading.RLock()
        self._last_game_over = None
        self._hook_active = False
        self._hook_order = None
        self._goddess_key = None
        self._goddess_planned = False
        self._last_skip = 0.0
        self._last_battle_ts = 0.0
        self.ctx = {'player': self._blank_ctx('player'), 'goddess': self._blank_ctx('goddess')}
        self.log_level = (cfg.get('logs') or {}).get('level', 'normal')
        self._tariff_decision = None
        self._tariff_confirm_sent = False
        self._tariff_wait_logged = False

    # ---------- 配置/上下文 ----------
    def _ai_cfg(self, side: str) -> dict:
        cfg = self.cfg or {}
        if side == 'goddess':
            g = cfg.get('ai_goddess') or {}
            if g.get('use_player'):
                return cfg.get('ai') or {}
            if g.get('model') or g.get('base_url'):
                return g
        return cfg.get('ai') or {}

    def _limited(self, side: str) -> int:
        ai = self._ai_cfg(side)
        try:
            lim = int(ai.get('context_limit') or 0)
        except Exception:
            lim = 0
        if lim <= 0:
            lim = _default_context_limit(str(ai.get('provider') or 'ollama'))
        return lim

    def _blank_ctx(self, side: str) -> dict:
        return {'limit': self._limited(side), 'input': 0, 'output': 0, 'total': 0, 'cached': 0,
                'ratio': 0.0, 'estimated': True, 'model': self._ai_cfg(side).get('model', ''),
                'provider': self._ai_cfg(side).get('provider', '')}

    def _emit_context(self, side: str):
        self.ctx[side]['limit'] = self._limited(side)
        self.ctx[side]['model'] = self._ai_cfg(side).get('model', '')
        self.ctx[side]['provider'] = self._ai_cfg(side).get('provider', '')
        lim = max(1, int(self.ctx[side].get('limit') or 1))
        self.ctx[side]['ratio'] = min(1.0, (int(self.ctx[side].get('total') or 0)) / lim)
        self.emit('context', {'side': side, 'ctx': dict(self.ctx[side])})

    def _emit_contexts(self):
        self._emit_context('player'); self._emit_context('goddess')

    def _update_ctx(self, side: str, action: Optional[dict] = None, planner=None):
        usage = {}
        if isinstance(action, dict):
            usage = action.get('_usage') or {}
        if not usage:
            planner = planner or (self.goddess_planner if side == 'goddess' else self.player_planner)
            try: usage = planner.client.last_usage or {}
            except Exception: usage = {}
        est = bool(usage.get('estimated')) if usage else True
        try: inp = int(usage.get('prompt_tokens') or 0)
        except Exception: inp = 0
        try: out = int(usage.get('completion_tokens') or 0)
        except Exception: out = 0
        try: cached = int(usage.get('cached_tokens') or 0)
        except Exception: cached = 0
        if inp <= 0:
            est = True
            try:
                ps_len = len(str((planner or (self.goddess_planner if side == 'goddess' else self.player_planner)).last_ps or ''))
            except Exception:
                ps_len = 0
            inp = max(64, int(ps_len / 3) + 700)
        if out <= 0 and isinstance(action, dict):
            out = max(1, int(len(str(action.get('_raw') or '')) / 2))
            est = True
        ctx = self.ctx[side]
        ctx['input'] = inp; ctx['output'] = out; ctx['total'] = inp + out; ctx['cached'] = cached; ctx['estimated'] = est
        self._emit_context(side)

    def _peek(self, side: str) -> bool:
        fair = self.cfg.get('fairness') or {}
        return bool(fair.get('peek_goddess' if side == 'goddess' else 'peek_player', False))

    def _tariff_gate(self, flags: dict) -> bool:
        sides = []
        if flags.get('player_advice') or flags.get('player_auto'):
            sides.append('player')
        if flags.get('goddess_auto'):
            sides.append('goddess')
        if not any(ds.is_deepseek_ai(self._ai_cfg(s)) for s in sides):
            return True
        d = self.cfg.get('deepseek') or {}
        policy = d.get('policy', 'display')
        if policy not in ('auto', 'confirm'):
            return True
        rules = ds.normalize_rules(d.get('rules') or {})
        st = ds.peak_status(rules, time.time())
        if not st.get('is_peak'):
            self._tariff_decision = None
            self._tariff_confirm_sent = False
            self._tariff_wait_logged = False
            return True
        if self._tariff_decision == 'continue':
            return True
        if policy == 'auto':
            if not self._tariff_wait_logged:
                self._tariff_wait_logged = True
                self._log('[计费] DeepSeek 高峰时段，已暂停；' + str(st.get('next_time') or '') + ' 转入闲时后自动继续。', 'info')
                self.emit('tariff_wait', {'reason': 'peak', 'status': st})
            return False
        if not self._tariff_confirm_sent:
            self._tariff_confirm_sent = True
            self.emit('deepseek_confirm', {'status': st})
            self._log('[计费] DeepSeek 高峰时段，等待你确认继续或暂停。', 'info')
        return self._tariff_decision == 'continue'

    def resolve_tariff_choice(self, choice: str):
        self._tariff_decision = 'continue' if choice == 'continue' else 'pause'
        # 高峰期间只询问一次：选择“暂停”后保持静默，直到闲时由 _tariff_gate 自动恢复
        self._tariff_confirm_sent = True
        self._log('[计费] 你选择了：' + ('继续执行' if choice == 'continue' else '暂停到闲时'), 'info')

    def _control(self) -> dict:
        return self.cfg.get('control') or {}

    def _full_story(self) -> bool:
        return self._control().get('takeover_scope') == 'full'

    def _mode_flags(self) -> dict:
        return mode_flags(self.mode)

    # ---------- 日志/事件 ----------
    def _log(self, text: str, level: str = 'info'):
        stamp = time.strftime('%H:%M:%S ')
        line = stamp + text
        self.emit('log', line)
        self.emit('log_item', {'level': level, 'text': line})
        try: self.logfn(line)
        except Exception: pass

    def info(self, text: str):
        self._log('[系统] ' + text, 'info')

    # ---------- 生命周期 ----------
    def start(self, mode: Optional[str] = None, gen_override: Optional[int] = None):
        if mode:
            self.mode = mode
        if self.active and self._thread and self._thread.is_alive() and gen_override is None:
            # 同模式重复 start 不重启；不同模式重启
            pass
        self.stop()
        flags = mode_flags(self.mode)
        self.active = True
        self._gen += 1
        self._goddess_key = None; self._goddess_planned = False
        self._manual = queue.Queue()
        self._last_game_over = None
        self._last_skip = 0.0; self._last_battle_ts = 0.0
        self._emit_contexts()
        self._thread = threading.Thread(target=self._loop, args=(self._gen,), daemon=True, name='dgai-controller')
        self._thread.start()

    def stop(self):
        self.active = False
        self._gen += 1
        try:
            if self._hook_active:
                self.bridge.send('godmode|0')
                self._hook_active = False
        except Exception:
            pass

    def set_mode(self, mode: str):
        self.mode = mode
        self._log('[模式] ' + MODE_LABELS.get(mode, mode), 'info')

    def set_config(self, cfg: dict):
        self.cfg = cfg
        self.log_level = (cfg.get('logs') or {}).get('level', 'normal')
        with self._lock:
            self.player_planner.set_config(cfg)
            self.goddess_planner.set_config(cfg)
        for side in ('player', 'goddess'):
            self.ctx[side]['limit'] = self._limited(side)
            self.ctx[side]['model'] = self._ai_cfg(side).get('model', '')
            self.ctx[side]['provider'] = self._ai_cfg(side).get('provider', '')
            self._emit_context(side)

    def request_analyze(self):
        self._decide_now.set()

    def request_execute_suggestion(self, action: dict):
        self._manual.put(copy.deepcopy(action))

    def emit_state(self, st: Optional[dict]):
        if st is not None:
            self._state = st
        self.emit('state', st if st is not None else {})

    # ---------- 女神接管钩子 ----------
    def _set_goddess_hook(self, order):
        if not order:
            return
        try:
            self.bridge.send('godmode|1')
            self.bridge.send('godorder|' + ','.join(str(int(x)) for x in order))
            self._hook_active = True; self._hook_order = list(order)
            self._log('[女神接管] 已锁定女神偏好顺序：' + ' → '.join('第%d杯' % (int(x)+1) for x in order), 'action')
        except BridgeError as e:
            self._log('[桥错误] 设置女神接管失败：' + str(e), 'error')

    def _clear_goddess_hook(self):
        if not self._hook_active:
            return
        try:
            self.bridge.send('godmode|0')
        except Exception:
            pass
        self._hook_active = False; self._hook_order = None

    def _ensure_goddess_hook_order(self, order):
        if not self._hook_active or self._hook_order != list(order):
            self._set_goddess_hook(order)

    # ---------- 主循环 ----------
    def _loop(self, gen: int):
        flags = mode_flags(self.mode)
        self._log('[系统] AI 桥已启动：' + MODE_LABELS.get(self.mode, self.mode), 'info')
        if flags['goddess_auto']:
            self.info('本地女神接管已启用：在选杯阶段会用内部 Glass.Select 钩子替换内置女神的选杯。')
        if flags['player_auto']:
            sc = self._control().get('takeover_scope', 'battle')
            if sc == 'full':
                self.info('完全接管模式：战斗全自动 + 自动跳过演出 + 剧情选项由玩家侧 AI 选择；探索移动仍需手动。')
            elif sc == 'battle_story':
                self.info('完全接管模式：战斗全自动 + 自动跳过演出；剧情选项/探索分支会停下等你。')
            else:
                self.info('战斗全自动 + 自动跳过战斗动画；剧情对话/过场由你推进。')
        last_phase = None
        stable_key = None; stable_since = 0.0
        decided_key = None
        consecutive_fail = 0
        last_unknown_since = None
        while self.active and gen == self._gen:
            try:
                st = self.bridge.read_state()
                if not st or not st.get('ok'):
                    time.sleep(0.35); continue
                if st.get('_age', 99) > 3.0:
                    time.sleep(0.35); continue
                st['_mode'] = self.mode
                self.emit_state(st)
                self._track_memory(st)
                phase = st.get('phase')
                if phase != last_phase:
                    self._log('[阶段] ' + self._describe_state(st), 'info')
                    last_phase = phase
                if self.mode == 'peek':
                    # 纯透视模式：只读盘，不调用任何模型、不执行任何动作、不跳过演出
                    time.sleep(0.25)
                    continue
                if phase in BATTLE_PHASES:
                    self._last_battle_ts = time.time()
                    last_unknown_since = None
                if phase in (None, 'unknown'):
                    if last_unknown_since is None: last_unknown_since = time.time()
                else:
                    last_unknown_since = None
                # 游戏结束
                you = st.get('you') or {}; fem = st.get('femme') or {}
                # 只在战斗中或战斗结束后短时间内判断胜负；避免过场/对话里残留的 busted 标记误报
                recent_battle = (time.time() - getattr(self, '_last_battle_ts', 0)) < 20
                if (you.get('busted') or fem.get('busted')) and (phase in BATTLE_PHASES or recent_battle):
                    over_key = (st.get('round'), st.get('turn_raw'), bool(you.get('busted')), bool(fem.get('busted')))
                    if over_key != self._last_game_over:
                        self._last_game_over = over_key
                        if fem.get('busted') and not you.get('busted'):
                            msg = '梵醉倒了——这一局你赢了！'; res = '胜利'
                        elif you.get('busted') and not fem.get('busted'):
                            msg = '你醉倒了——这一局输了。'; res = '失败'
                        else:
                            msg = '双方同时醉倒。'; res = '平局'
                        self._log('[对局结束] ' + msg, 'decision')
                        try:
                            summary = f'第{st.get("round")}轮 T{(st.get("turn_raw") or 0)+1} {res}；你 {you.get("alcohol")}/{you.get("alcoholMax")}，梵 {fem.get("alcohol")}/{fem.get("alcoholMax")}；模式 {self.mode}。'
                            self.memory_store.record_game(res, summary, {'round': st.get('round'), 'turn': st.get('turn_raw'), 'you': you, 'femme': fem, 'mode': self.mode}, side='both')
                            try:
                                if self.memory_store.maybe_compress(self.player_planner.client):
                                    self._log('[记忆] 已自动压缩长期记忆。', 'info')
                            except Exception:
                                pass
                        except Exception as e:
                            self._log('[记忆] 写入对局记录失败：' + str(e), 'error')
                        self.emit('game_over', {'message': msg, 'state': st})
                        self.emit('paused', {'reason': 'game_over'})
                    self._clear_goddess_hook()
                    self.active = False
                    break
                if not self._tariff_gate(flags):
                    time.sleep(0.4); continue
                # 自动跳过：有可跳过按钮时按频率请求
                self._maybe_auto_skip(st)
                # 离开选杯阶段后清理钩子
                if self._hook_active and phase in ('bottle_draft', 'card_play', 'rule_screen'):
                    self._clear_goddess_hook()
                if phase != 'glasses':
                    self._goddess_key = None; self._goddess_planned = False
                # 手动执行建议（人机参谋 F9）
                manual = None
                if flags['player_advice']:
                    try: manual = self._manual.get_nowait()
                    except queue.Empty: manual = None
                    if manual is not None:
                        with self._lock:
                            okv, whyv, normv = validate_action(st, manual, side='player')
                            if okv:
                                self._execute_action(st, normv, gen, side='player')
                            else:
                                self._log('[跳过] 这条建议已过期或对当前状态不安全：' + whyv, 'error')
                        decided_key = self._fp(st, self._memory)
                        time.sleep(0.25); continue
                # 非战斗阶段
                if phase in (None, 'unknown'):
                    self._maybe_auto_skip(st)
                    time.sleep(0.25); continue
                if phase == 'choice':
                    if flags['player_auto'] and self._full_story():
                        okdone = self._plan_choice(st, gen, decided_key)
                        if okdone:
                            decided_key = self._fp(st, self._memory)
                        time.sleep(0.2); continue
                    self._maybe_auto_skip(st)
                    time.sleep(0.3); continue
                # 稳定判断
                key = self._fp(st, self._memory)
                if key != stable_key:
                    stable_key = key; stable_since = time.time()
                if time.time() - stable_since < 0.9:
                    time.sleep(0.12); continue
                # ---- 女神侧规划（选杯阶段） ----
                if flags['goddess_auto'] and phase == 'glasses':
                    if self._goddess_key != key:
                        self._goddess_key = key; self._goddess_planned = False
                        try:
                            quick = fallback_action(st, visible_prompt_state(st, self._memory), side='goddess')
                            self._set_goddess_hook(quick.get('order') or list(range(len(st.get('glasses') or []))))
                        except Exception as e:
                            self._log('[女神接管] 快速顺序失败：' + str(e), 'error')
                    if not self._goddess_planned:
                        self._goddess_planned = True
                        okg = self._plan_goddess(st, gen)
                        # 模型可能过了数秒；重新读盘核对
                        st2 = self.bridge.read_state()
                        if not st2 or st2.get('_age', 99) > 2.5 or self._fp(st2, self._memory) != key:
                            self._log('[状态已变化] 女神思考期间盘面切换，丢弃过期排序，重新读盘。', 'info')
                            self._goddess_key = None; self._goddess_planned = False
                            decided_key = None; stable_key = None
                            time.sleep(0.2); continue
                        if not flags['player_auto']:
                            # 女神模式：人类操作；不自动执行玩家侧动作
                            time.sleep(0.2); continue
                    elif not flags['player_auto']:
                        time.sleep(0.25); continue
                # ---- 玩家侧规划 ----
                if flags['player_advice'] or flags['player_auto']:
                    need_analyze = self._decide_now.is_set()
                    if need_analyze:
                        self._decide_now.clear(); decided_key = None
                    if decided_key == key and not need_analyze:
                        time.sleep(0.15); continue
                    self.emit('thinking', {'side': 'player', 'value': True})
                    self._log('[读盘] ' + self._describe_state(st), 'info')
                    self.emit('ai_clear', {'side': 'player'})
                    action = self.player_planner.decide(st, self._memory, memory_text=self.memory_store.prompt_context(),
                                                        peek=self._peek('player'), side='player')
                    self.emit('thinking', {'side': 'player', 'value': False})
                    self._update_ctx('player', action, self.player_planner)
                    if action.get('_raw'):
                        self._log('[调试] 模型原始输出：' + str(action.get('_raw'))[:300], 'debug')
                    st_now = self.bridge.read_state()
                    if (not st_now) or st_now.get('_age', 99) > 2.5 or self._fp(st_now, self._memory) != key:
                        self._log('[状态已变化] 模型思考期间盘面已切换，丢弃过期决策，重新读盘。', 'info')
                        decided_key = None; stable_key = None
                        time.sleep(0.2); continue
                    okv, whyv, normv = validate_action(st_now, action, side='player')
                    if not okv:
                        self._log('[模型动作被护栏拒绝] ' + whyv, 'error')
                        if st_now.get('phase') in BATTLE_PHASES:
                            fb = fallback_action(st_now, visible_prompt_state(st_now, self._memory), side='player')
                            fb['reason'] = '模型输出不符合当前阶段要求，已改用本地安全策略。'
                            fb['_guard_message'] = whyv
                            action = fb
                        else:
                            decided_key = None; time.sleep(0.2); continue
                    else:
                        action = normv
                    decided_key = key
                    self.emit('suggestion', {'side': 'player', 'state': st_now, 'action': action})
                    self._log('[AI 决策] ' + self._describe_action(st_now, action) + ' — ' + str(action.get('reason', '')), 'decision')
                    if flags['player_auto'] and self.active and gen == self._gen:
                        ok = self._execute_action(st_now, action, gen, side='player')
                        if not ok:
                            consecutive_fail += 1
                            if consecutive_fail >= 3:
                                self._log('[暂停] 连续 3 次内部动作未生效，已停止自动对弈；请查看日志/确认游戏桥状态。', 'error')
                                self.active = False; self.emit('paused', {'reason': 'action_failed'}); break
                        else:
                            consecutive_fail = 0
                        time.sleep(0.3)
                    else:
                        time.sleep(0.2)
                else:
                    # 女神模式：玩家侧不规划，等人类操作
                    time.sleep(0.25)
            except Exception as e:
                self._log(f'[控制器异常] {e.__class__.__name__}: {e}', 'error')
                time.sleep(0.5)
        self.emit('thinking', {'side': 'player', 'value': False})
        self.emit('thinking', {'side': 'goddess', 'value': False})
        if gen == self._gen:
            self._log('[控制器] 已停止。', 'info')

    # ---------- 女神规划 ----------
    def _plan_goddess(self, st: dict, gen: int) -> bool:
        self.emit('thinking', {'side': 'goddess', 'value': True})
        self._log('[女神AI] 读取盘面，规划要喝的杯…', 'info')
        self.emit('ai_clear', {'side': 'goddess'})
        act = self.goddess_planner.decide(st, self._memory, memory_text=self.memory_store.prompt_context(),
                                          peek=self._peek('goddess'), side='goddess')
        self.emit('thinking', {'side': 'goddess', 'value': False})
        self._update_ctx('goddess', act, self.goddess_planner)
        if act.get('_raw'):
            self._log('[调试] 女神模型原始输出：' + str(act.get('_raw'))[:300], 'debug')
        st_now = self.bridge.read_state()
        if (not st_now) or st_now.get('_age', 99) > 2.5 or st_now.get('phase') != 'glasses':
            return False
        okv, whyv, norm = validate_action(st_now, act, side='goddess')
        if not okv:
            norm = fallback_action(st_now, visible_prompt_state(st_now, self._memory), side='goddess')
            norm['reason'] = '模型输出不符合当前阶段要求，已改用本地安全策略。'
            norm['_guard_message'] = whyv
        order = norm.get('order') or list(range(len(st_now.get('glasses') or [])))
        self._ensure_goddess_hook_order(order)
        self.emit('suggestion', {'side': 'goddess', 'state': st_now, 'action': norm})
        self._log('[女神 AI 决策] ' + self._describe_action(st_now, norm) + ' — ' + str(norm.get('reason', '')), 'decision')
        return True

    def _plan_choice(self, st: dict, gen: int, decided_key):
        key = self._fp(st, self._memory)
        if decided_key == key:
            return False
        self.emit('thinking', {'side': 'player', 'value': True})
        self._log('[剧情] 检测到剧情选项，交给玩家侧 AI 选择…', 'info')
        action = self.player_planner.decide(st, self._memory, memory_text=self.memory_store.prompt_context(),
                                            peek=False, side='player')
        self.emit('thinking', {'side': 'player', 'value': False})
        self._update_ctx('player', action, self.player_planner)
        st_now = self.bridge.read_state()
        if not st_now or st_now.get('_age', 99) > 2.5 or self._fp(st_now, self._memory) != key:
            return False
        okv, whyv, norm = validate_action(st_now, action, side='player')
        if not okv or norm.get('action') != 'choose_option':
            idx = 0
            norm = {'action': 'choose_option', 'index': idx, 'say': '选第一个选项。', 'reason': '模型未给出有效剧情选择，按本地策略选第一项。', '_fallback': True}
        self.emit('suggestion', {'side': 'player', 'state': st_now, 'action': norm})
        self._log('[AI 决策] ' + self._describe_action(st_now, norm) + ' — ' + str(norm.get('reason', '')), 'decision')
        ok = self._execute_action(st_now, norm, gen, side='player')
        time.sleep(0.3)
        return ok

    # ---------- 自动跳过 ----------
    def _automation_active(self, flags=None) -> bool:
        flags = flags or self._mode_flags()
        return bool(flags.get('player_auto') or flags.get('goddess_auto'))

    def _maybe_auto_skip(self, st: dict):
        ctl = self._control()
        if ctl.get('full_show') or not ctl.get('auto_skip', True):
            return
        if not self._automation_active():
            return
        scope = ctl.get('takeover_scope', 'battle_only_anim')
        now = time.time()
        recent_battle = (now - self._last_battle_ts) < 35
        choices = st.get('choices') or []
        can = False
        if scope in ('battle_story', 'full'):
            can = True
            if st.get('phase') == 'choice' and choices and not (scope == 'full' and self._mode_flags().get('player_auto')):
                can = False
        else:
            can = recent_battle and not choices
        if can and now - self._last_skip >= 2.0:
            self._last_skip = now
            try:
                self.bridge.send('skip')
                self._log('[自动跳过] 已请求跳过当前演出。', 'debug')
            except Exception as e:
                self._log('[自动跳过] 请求失败：' + str(e), 'debug')

    # ---------- 状态辅助 ----------
    def _fp(self, st: dict, mem: dict):
        gl = tuple((bool(g.get('opened')), g.get('alcohol'), g.get('mult'), bool(g.get('selected'))) for g in (st.get('glasses') or []))
        hand = tuple((c.get('name'), c.get('required'), c.get('level'), bool(c.get('sealed'))) for c in (st.get('hand') or []))
        draft = tuple(d.get('alcohol') for d in (st.get('draft') or []))
        you = st.get('you') or {}; fem = st.get('femme') or {}
        hc = st.get('handchoice') or {}
        choices = tuple(str(x) for x in (st.get('choices') or []))
        return (st.get('phase'), st.get('round'), st.get('turn_raw'), st.get('coins'), you.get('alcohol'), you.get('alcoholMax'),
                fem.get('alcohol'), fem.get('alcoholMax'), draft, gl, hand, hc.get('left'), hc.get('right'), hc.get('money_count'),
                bool(st.get('discard_mode')), st.get('discard_selected'), st.get('hand_count'), st.get('hand_limit'), choices)

    def _track_memory(self, st: dict):
        phase = st.get('phase')
        if phase == 'bottle_draft':
            d = [x.get('alcohol') for x in (st.get('draft') or []) if x.get('alcohol') is not None]
            if len(d) == 3:
                self._memory['cups_known'] = d
        if st.get('rule_name'):
            self._memory['rule_name'] = st.get('rule_name')
        if st.get('rule_desc'):
            self._memory['rule_desc'] = st.get('rule_desc')
        if phase == 'rule_screen':
            self._memory['rule_screen_seen'] = self._memory.get('rule_screen_seen', 0) + 1

    def _describe_state(self, st: dict) -> str:
        you = st.get('you') or {}; fem = st.get('femme') or {}
        phase = st.get('phase')
        if phase == 'bottle_draft':
            d = ' / '.join(str(x.get('alcohol')) for x in (st.get('draft') or []))
            return f'第{st.get("round")}轮 T{(st.get("turn_raw") or 0)+1} 草稿 [{d}] · 币{st.get("coins")} · 你{you.get("alcohol")}/{you.get("alcoholMax")} 梵{fem.get("alcohol")}/{fem.get("alcoholMax")}'
        if phase == 'card_play':
            hand = '、'.join(str(c.get('name')) for c in (st.get('hand') or [])) or '无'
            extra = f' · 需弃牌{st.get("discard_selected", 0)}' if st.get('discard_mode') and (st.get('hand_count') or 0) > (st.get('hand_limit') or 0) else ''
            return f'第{st.get("round")}轮 T{(st.get("turn_raw") or 0)+1} 出牌阶段 · 手牌[{hand}]{extra} · 你{you.get("alcohol")}/{you.get("alcoholMax")}'
        if phase == 'glasses':
            cups = []
            for g in st.get('glasses') or []:
                cups.append(f'{g.get("alcohol")}度' if g.get('opened') else '?')
            return f'第{st.get("round")}轮 T{(st.get("turn_raw") or 0)+1} 选杯 [{" | ".join(cups)}] · 你{you.get("alcohol")}/{you.get("alcoholMax")} 梵{fem.get("alcohol")}/{fem.get("alcoholMax")}'
        return f'阶段={phase} · 你{you.get("alcohol")}/{you.get("alcoholMax")} 梵{fem.get("alcohol")}/{fem.get("alcoholMax")}'

    def _describe_action(self, st: dict, action: dict) -> str:
        a = action.get('action')
        if a == 'play_card':
            hand = st.get('hand') or []
            ci = int(action.get('card_index', 0))
            nm = hand[ci].get('name') if 0 <= ci < len(hand) else (hand[0].get('name') if hand else '?')
            tg = action.get('targets') or []
            if tg:
                return f'使用卡牌「{nm}」→ 目标杯 ' + '、'.join('#' + str(int(t) + 1) for t in tg)
            return f'使用卡牌「{nm}」'
        if a == 'choose_glass':
            return f'选择第 {int(action.get("cup", 0))+1} 只酒杯'
        if a == 'rank_cups':
            order = action.get('order') or []
            return '女神选杯偏好：' + ' → '.join('第%d杯' % (int(x) + 1) for x in order)
        if a == 'discard_card':
            hand = st.get('hand') or []
            ci = int(action.get('card_index', 0))
            nm = hand[ci].get('name') if 0 <= ci < len(hand) else '?'
            return f'弃掉手牌第 {ci+1} 张「{nm}」'
        if a == 'choose_option':
            return f'选择第 {int(action.get("index", 0))+1} 个选项'
        return ACTION_LABEL.get(a, str(a))

    # ---------- 动作执行 ----------
    def _wait_until(self, pred, timeout=8.0, poll=0.12):
        end = time.time() + timeout
        while time.time() < end:
            try:
                s = self.bridge.read_state()
                if s and pred(s):
                    return True
                if s:
                    self._maybe_auto_skip(s)
            except Exception:
                pass
            time.sleep(poll)
        return False

    def _skip_now(self):
        if self._control().get('full_show') or not self._control().get('auto_skip', True) or not self._automation_active():
            return
        try:
            self.bridge.send('skip')
        except Exception:
            pass

    def _execute_action(self, st: dict, action: dict, gen: int = 0, side: str = 'player') -> bool:
        """执行已验证动作；返回是否向游戏桥成功提交命令。"""
        a = action.get('action')
        phase = st.get('phase')
        try:
            if a == 'lock':
                self.bridge.send('handbtn|right|onpressed')
                self._log('[内部] 草稿：确认「就是它了」', 'action')
                self._wait_until(lambda s: s.get('phase') != 'bottle_draft' or (s.get('handchoice') or {}).get('right') != '就是它了', timeout=4.0)
                return True
            if a == 'reroll':
                self.bridge.send('handbtn|left|onpressed')
                self._log('[内部] 草稿：触发「更改」', 'action')
                self._wait_until(lambda s: s.get('phase') != 'bottle_draft' or (s.get('handchoice') or {}).get('money_count') != (st.get('handchoice') or {}).get('money_count'), timeout=4.0)
                return True
            if a == 'end_cards':
                if st.get('discard_mode') and (st.get('hand_count') or 0) > (st.get('hand_limit') or 0):
                    self._log('[跳过] 请先弃牌', 'error'); return False
                self.bridge.send('end_cards|r')
                self._log('[内部] 出牌阶段：触发「对决」，结束出牌', 'action')
                self._wait_until(lambda s: s.get('phase') == 'glasses' or not s.get('handcards_visible'), timeout=5.0)
                time.sleep(0.4)
                return True
            if a == 'discard_card':
                hand = st.get('hand') or []
                ci = int(action.get('card_index', 0))
                if ci < 0 or ci >= len(hand):
                    self._log('[跳过] 弃牌下标越界', 'error'); return False
                nm = str(hand[ci].get('name') or '?')
                self.bridge.send(f'discard|{ci}')
                self._log(f'[内部] 弃牌选择：第 {ci+1} 张「{nm}」', 'action')
                # 等选中计数
                t_end = time.time() + 3.0
                while time.time() < t_end:
                    s = self.bridge.read_state()
                    if s and s.get('_age', 99) < 1.2 and (s.get('discard_selected') or 0) >= 1:
                        break
                    time.sleep(0.1)
                self.bridge.send('discard_confirm')
                self._log('[内部] 确认弃牌', 'action')
                self._wait_until(lambda s: (s.get('hand_count') or 0) < (st.get('hand_count') or len(hand)) or not s.get('discard_mode'), timeout=5.0)
                time.sleep(0.4)
                return True
            if a == 'play_card':
                if not (st.get('handcards_visible') and st.get('hand')):
                    self._log('[跳过] 当前不在可用手牌的出牌阶段', 'error'); return False
                hand = st.get('hand') or []
                ci = int(action.get('card_index', 0))
                if ci < 0 or ci >= len(hand):
                    self._log('[跳过] 手牌下标越界', 'error'); return False
                nm = str(hand[ci].get('name') or '?')
                targets = [int(x) for x in (action.get('targets') or [])]
                info = card_db.CARDS.get(nm) or {}
                need_n = int(info.get('targets', len(targets)))
                if len(targets) != need_n:
                    self._log(f'[跳过] 「{nm}」需要 {need_n} 个目标，实际 {len(targets)} 个', 'error'); return False
                old_hc = int(st.get('hand_count') or len(hand))
                old_hand_sig = tuple((c.get('name'), c.get('required'), c.get('level')) for c in hand)
                self.bridge.send(f'play_card|{ci}')
                self._log(f'[内部] 出牌：第 {ci+1} 张「{nm}」' + (('，目标杯 ' + '、'.join(str(t + 1) for t in targets)) if targets else ''), 'action')
                deadline = time.time() + 3.0
                activated = (need_n == 0)
                while time.time() < deadline and not activated:
                    s = self.bridge.read_state()
                    if s and s.get('_age', 99) < 1.5:
                        if (s.get('phase') != 'card_play' or s.get('hand_count') != old_hc
                                or tuple((c.get('name'), c.get('required'), c.get('level')) for c in (s.get('hand') or [])) != old_hand_sig):
                            activated = True; break
                    time.sleep(0.12)
                if targets:
                    if not activated:
                        self._log(f'[内部] 「{nm}」未进入目标选择，放弃后续选杯，避免误喝', 'error')
                        return False
                    for j, t in enumerate(targets):
                        s = self.bridge.read_state()
                        if s and (s.get('you') or {}).get('busted'):
                            break
                        self.bridge.send(f'select_glass|{t}')
                        self._log(f'[内部] 卡牌目标：第 {t+1} 只杯', 'action')
                        if j < len(targets) - 1:
                            deadline_t = time.time() + 4.0
                            registered = False
                            while time.time() < deadline_t:
                                s = self.bridge.read_state()
                                if s and s.get('_age', 99) < 1.0:
                                    gs = s.get('glasses') or []
                                    g = gs[t] if 0 <= t < len(gs) else None
                                    if (g and g.get('selected')) or (s.get('hand_count', 0) != old_hc) or s.get('phase') != 'glasses':
                                        registered = True; break
                                time.sleep(0.1)
                            time.sleep(0.25 if registered else 0.8)
                        else:
                            time.sleep(0.7)
                # 等效果结算
                deadline = time.time() + 14.0
                while time.time() < deadline:
                    s = self.bridge.read_state()
                    if s and s.get('_age', 99) < 1.0:
                        hand_sig = tuple((c.get('name'), c.get('required'), c.get('level')) for c in (s.get('hand') or []))
                        hc_now = int(s.get('hand_count') or 0)
                        resolved = (hc_now != old_hc) or (hand_sig != old_hand_sig)
                        if s.get('phase') in ('bottle_draft', 'rule_screen', 'glasses') and resolved:
                            break
                        if s.get('phase') == 'card_play' and resolved and s.get('handcards_visible'):
                            break
                        if (s.get('you') or {}).get('busted') or (s.get('femme') or {}).get('busted'):
                            break
                    time.sleep(0.18)
                # 稳住
                last = None; since = time.time(); deadline = time.time() + 8.0
                while time.time() < deadline:
                    s = self.bridge.read_state()
                    if s and s.get('_age', 99) < 1.0 and s.get('phase') in ('bottle_draft', 'card_play', 'glasses', 'rule_screen'):
                        key = (s.get('phase'), s.get('hand_count'), tuple(c.get('name') for c in (s.get('hand') or [])),
                               (s.get('you') or {}).get('alcohol'), (s.get('you') or {}).get('alcoholMax'),
                               (s.get('femme') or {}).get('alcohol'), tuple((g.get('opened'), g.get('alcohol'), g.get('mult')) for g in (s.get('glasses') or [])))
                        if key != last:
                            last = key; since = time.time()
                        elif time.time() - since >= 1.2:
                            break
                    time.sleep(0.15)
                return True
            if a == 'choose_glass':
                idx = int(action.get('cup', 0))
                if mode_flags(self.mode).get('goddess_auto') and self._hook_active:
                    self._ensure_goddess_hook_order(self._hook_order or [])
                self.bridge.send(f'select_glass|{idx}')
                self._log(f'[内部] 选杯：Glass.Select → 第 {idx+1} 只杯', 'action')
                self._wait_until(lambda s: s.get('turn_raw') != st.get('turn_raw') or (s.get('you') or {}).get('alcohol') != (st.get('you') or {}).get('alcohol') or s.get('phase') == 'rule_screen' or (s.get('you') or {}).get('busted') or (s.get('femme') or {}).get('busted'), timeout=12.0)
                time.sleep(0.5)
                return True
            if a == 'accept_rule':
                self.bridge.send('handbtn|right|onpressed')
                self._log('[内部] 规则页：接受规则', 'action')
                self._wait_until(lambda s: s.get('phase') != 'rule_screen', timeout=6.0)
                time.sleep(0.4)
                return True
            if a == 'reroll_rule':
                self.bridge.send('handbtn|left|onpressed')
                self._log('[内部] 规则页：更换规则', 'action')
                self._wait_until(lambda s: s.get('phase') != 'rule_screen' or (s.get('handchoice') or {}).get('money_count') != (st.get('handchoice') or {}).get('money_count'), timeout=6.0)
                time.sleep(0.4)
                return True
            if a == 'rank_cups':
                order = [int(x) for x in (action.get('order') or [])]
                if order:
                    self._ensure_goddess_hook_order(order)
                    return True
                return False
            if a == 'choose_option':
                idx = int(action.get('index', 0))
                self.bridge.send(f'choice|{idx}')
                self._log(f'[内部] 剧情选项：第 {idx+1} 项', 'action')
                self._wait_until(lambda s: s.get('phase') != 'choice', timeout=5.0)
                time.sleep(0.4)
                return True
            if a == 'skip_animation':
                self.bridge.send('skip')
                self._log('[内部] 跳过当前演出', 'action'); time.sleep(0.3); return True
            if a == 'advance_dialogue':
                self.bridge.send('uipress|继续')
                self._log('[内部] 推进对话', 'action'); time.sleep(0.3); return True
            if a == 'continue_explore':
                self.bridge.send('uipress|继续探索')
                self._log('[内部] 继续探索', 'action'); time.sleep(0.3); return True
            return False
        except BridgeError as e:
            self._log('[桥错误] ' + str(e), 'error')
            return False
        except Exception as e:
            self._log(f'[动作执行异常] {e.__class__.__name__}: {e}', 'error')
            return False
