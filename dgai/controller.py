# -*- coding: utf-8 -*-
"""内部桥控制器：读取文件状态 → AI 决策 → 写入内部动作命令。全程不模拟前台键鼠。"""
from __future__ import annotations
import copy, queue, threading, time, traceback
from typing import Callable, Optional
from .bridge import GameBridge, BridgeError
from .planner2 import Planner, fallback_action, visible_prompt_state, validate_action
from . import cards as card_db

ACTION_LABEL = {
    'lock': '锁定三瓶', 'reroll': '更改酒单', 'play_card': '打出卡牌', 'end_cards': '结束出牌（对决）',
    'choose_glass': '选择酒杯', 'accept_rule': '接受规则', 'wait': '等待',
}

class BridgeController:
    def __init__(self, cfg: dict, emit: Callable[[str, object], None], logger=None):
        self.cfg = cfg
        self.emit = emit or (lambda k, d: None)
        self.logfn = logger or (lambda s: None)
        self.bridge = GameBridge()
        self.planner = Planner(cfg, self._log)
        self.mode = 'human'  # human / auto
        self.active = False
        self._thread = None
        self._gen = 0
        self._state = None
        self._memory = {}
        self._manual = queue.Queue()
        self._decide_now = threading.Event()
        self._lock = threading.Lock()
        self._last_game_over = None

    # ---------- 日志/事件 ----------
    def _log(self, text: str):
        self.emit('log', time.strftime('%H:%M:%S ') + text)

    def info(self, text: str):
        self.emit('log', time.strftime('%H:%M:%S [系统] ') + text)

    # ---------- 生命周期 ----------
    def start(self, mode: str):
        if self.active and self.mode == mode:
            return
        self.stop()
        self.mode = mode
        self.active = True
        self._gen += 1
        gen = self._gen
        self._memory = {}
        self._last_game_over = None
        while not self._manual.empty():
            try: self._manual.get_nowait()
            except Exception: pass
        self._thread = threading.Thread(target=self._loop, args=(gen,), daemon=True, name='dgai-controller')
        self._thread.start()

    def stop(self):
        self.active = False
        self._gen += 1

    def set_mode(self, mode: str):
        self.mode = mode

    def set_config(self, cfg: dict):
        self.cfg = cfg
        with self._lock:
            self.planner.set_config(cfg)

    def request_analyze(self):
        self._decide_now.set()

    def request_execute_suggestion(self, action: dict):
        self._manual.put(copy.deepcopy(action))

    def emit_state(self, st: Optional[dict]):
        if st is not None:
            self._state = st
        self.emit('state', st if st is not None else {})

    # ---------- 主循环 ----------
    def _loop(self, gen: int):
        self.info('AI 桥已启动；模式：' + ('AI 自动对弈（内部直调）' if self.mode == 'auto' else '人机参谋（只给建议，不操作游戏）'))
        last_phase_unknown_since = None
        last_announced_unknown = False
        stable_key = None; stable_since = 0.0
        decided_key = None
        consecutive_fail = 0
        while self.active and gen == self._gen:
            try:
                st = self.bridge.read_state()
                if not st or not st.get('ok'):
                    time.sleep(0.35); continue
                if st.get('_age', 99) > 3.0:
                    if st.get('phase') == 'unknown' or True:
                        pass
                    time.sleep(0.35); continue
                st['_mode'] = self.mode
                self.emit_state(st)
                self._track_memory(st)
                # 游戏结束/醉倒
                you = st.get('you') or {}; fem = st.get('femme') or {}
                if you.get('busted') or fem.get('busted'):
                    over_key = (st.get('round'), st.get('turn_raw'), bool(you.get('busted')), bool(fem.get('busted')))
                    if over_key != self._last_game_over:
                        self._last_game_over = over_key
                        if fem.get('busted') and not you.get('busted'):
                            msg = '梵醉倒了——这一局你赢了！'
                        elif you.get('busted') and not fem.get('busted'):
                            msg = '你醉倒了——这一局输了。'
                        else:
                            msg = '双方同时醉倒。'
                        self._log('[对局结束] ' + msg)
                        self.emit('game_over', {'message': msg, 'state': st})
                    if self.active:
                        self.active = False
                    break
                phase = st.get('phase')
                if phase in ('unknown', None):
                    if last_phase_unknown_since is None:
                        last_phase_unknown_since = time.time()
                    elif time.time() - last_phase_unknown_since > 2.2 and not last_announced_unknown:
                        last_announced_unknown = True
                        self._log('[等待] 当前不在可操作的对局阶段（可能在过场动画/菜单）；请保持对局画面。')
                    time.sleep(0.3); continue
                else:
                    last_phase_unknown_since = None; last_announced_unknown = False
                # 手动动作优先（人机模式下点执行建议）
                try:
                    manual = self._manual.get_nowait()
                except queue.Empty:
                    manual = None
                if manual is not None:
                    with self._lock:
                        okv, whyv, normv = validate_action(st, manual)
                        if okv:
                            self._execute_action(st, normv, gen)
                        else:
                            self._log('[跳过] 这条建议已过期或对当前状态不安全：' + whyv)
                    decided_key = self._fp(st, self._memory)  # 避免紧接着重复建议旧状态
                    time.sleep(0.25); continue
                key = self._fp(st, self._memory)
                if key != stable_key:
                    stable_key = key; stable_since = time.time()
                stable = time.time() - stable_since >= 1.0
                need_analyze = self._decide_now.is_set()
                if need_analyze:
                    self._decide_now.clear(); decided_key = None
                if not stable:
                    time.sleep(0.15); continue
                if decided_key == key and not need_analyze:
                    time.sleep(0.15); continue
                decided_key = key
                # 规划（可能耗时长）
                self.emit('thinking', True)
                self._log('[读盘] ' + self._describe_state(st))
                # 人机模式下只有状态进入新的可决策点才自动给建议；通过 decided_key 控制
                def on_delta(piece: str):
                    self.emit('delta', piece)
                self.emit('ai_clear', None)
                action = self.planner.decide(st, self._memory, on_delta=on_delta)
                self.emit('thinking', False)
                # 模型思考 10~25 秒，期间游戏可能已经从草稿/出牌过渡到下一阶段；
                # 执行前必须重新读盘并核对决策点，绝不把过期动作发给内部桥。
                st_now = self.bridge.read_state()
                if (not st_now) or st_now.get('_age', 99) > 2.5 or self._fp(st_now, self._memory) != key:
                    self._log('[状态已变化] 模型思考期间盘面已切换，丢弃本回合的过期决策，重新读盘。')
                    decided_key = None
                    stable_key = None
                    time.sleep(0.2)
                    continue
                okv, whyv, normv = validate_action(st_now, action)
                if not okv:
                    self._log('[模型动作被护栏拒绝] ' + whyv)
                    if st_now.get('phase') in ('bottle_draft', 'card_play', 'glasses', 'rule_screen'):
                        action = fallback_action(st_now, visible_prompt_state(st_now, self._memory))
                        action['reason'] = '模型输出不符合当前阶段要求，已改用本地安全策略。'
                        action['_guard_message'] = whyv
                    else:
                        decided_key = None; continue
                else:
                    action = normv
                    if not action.get('_raw') and 'say' not in action:
                        action['say'] = str(action.get('say') or '')
                self.emit('suggestion', {'state': st_now, 'action': action})
                self._log('[AI 决策] ' + self._describe_action(st_now, action) + ' — ' + str(action.get('reason', '')))
                if self.mode == 'auto' and self.active and gen == self._gen:
                    ok = self._execute_action(st_now, action, gen)
                    if not ok:
                        consecutive_fail += 1
                        if consecutive_fail >= 3:
                            self._log('[暂停] 连续 3 次内部动作未生效，已停止自动对弈；请查看日志/确认游戏桥状态。')
                            self.active = False
                            self.emit('paused', {'reason': 'action_failed'})
                            break
                    else:
                        consecutive_fail = 0
                    # 给动画/状态切换留时间；若状态没变，外层会以同一个 key 判断已决策过，从而等待新状态
                    time.sleep(0.35)
                else:
                    time.sleep(0.2)
            except Exception as e:
                self._log(f'[控制器异常] {e.__class__.__name__}: {e}')
                time.sleep(0.5)
        self.emit('thinking', False)
        if gen == self._gen:
            self._log('[控制器] 已停止。')

    # ---------- 状态辅助 ----------
    def _fp(self, st: dict, mem: dict):
        gl = tuple((bool(g.get('opened')), g.get('alcohol')) for g in (st.get('glasses') or []))
        hand = tuple((c.get('name'), c.get('required')) for c in (st.get('hand') or []))
        draft = tuple(d.get('alcohol') for d in (st.get('draft') or []))
        you = st.get('you') or {}; fem = st.get('femme') or {}
        hc = st.get('handchoice') or {}
        return (st.get('phase'), st.get('round'), st.get('turn_raw'), st.get('coins'), you.get('alcohol'), you.get('alcoholMax'),
                fem.get('alcohol'), fem.get('alcoholMax'), draft, gl, hand, hc.get('left'), hc.get('right'), hc.get('money_count'))

    def _track_memory(self, st: dict):
        phase = st.get('phase')
        if phase == 'bottle_draft':
            d = [x.get('alcohol') for x in (st.get('draft') or []) if x.get('alcohol') is not None]
            if len(d) == 3:
                self._memory['cups_known'] = d
            # 规则名（若 Lua 将来提供）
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
            return f'第{st.get("round")}轮 T{(st.get("turn_raw") or 0)+1} 出牌阶段 · 手牌[{hand}] · 你{you.get("alcohol")}/{you.get("alcoholMax")}'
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
        return ACTION_LABEL.get(a, str(a))

    # ---------- 动作执行 ----------
    def _wait_until(self, pred, timeout=8.0, poll=0.12):
        return self.bridge.wait_state(pred, timeout=timeout, poll=poll)

    def _execute_action(self, st: dict, action: dict, gen: int) -> bool:
        """执行已验证动作，返回是否向游戏桥成功提交命令。"""
        a = action.get('action')
        phase = st.get('phase')
        try:
            if a == 'lock':
                self.bridge.send('handbtn|right|onpressed')
                self._log('[内部] 草稿：确认「就是它了」')
                self._wait_until(lambda s: s.get('phase') != 'bottle_draft' or (s.get('handchoice') or {}).get('right') != '就是它了', timeout=4.0)
                return True
            if a == 'reroll':
                self.bridge.send('handbtn|left|onpressed')
                self._log('[内部] 草稿：触发「更改」')
                self._wait_until(lambda s: s.get('phase') != 'bottle_draft' or (s.get('handchoice') or {}).get('money_count') != (st.get('handchoice') or {}).get('money_count'), timeout=4.0)
                return True
            if a == 'end_cards':
                self.bridge.send('end_cards|r')
                self._log('[内部] 出牌阶段：触发「对决」，结束出牌')
                self._wait_until(lambda s: s.get('phase') == 'glasses' or not s.get('handcards_visible'), timeout=5.0)
                time.sleep(0.5)
                return True
            if a == 'play_card':
                if not (st.get('handcards_visible') and st.get('hand')):
                    self._log('[跳过] 当前不在可用手牌的出牌阶段'); return False
                hand = st.get('hand') or []
                ci = int(action.get('card_index', 0))
                if ci < 0 or ci >= len(hand):
                    self._log('[跳过] 手牌下标越界'); return False
                nm = str(hand[ci].get('name') or '?')
                targets = [int(x) for x in (action.get('targets') or [])]
                info = card_db.CARDS.get(nm) or {}
                immediate = bool(info.get('immediate'))
                need_n = int(info.get('targets', len(targets)))
                if len(targets) != need_n:
                    self._log(f'[跳过] 「{nm}」需要 {need_n} 个目标，实际 {len(targets)} 个'); return False
                old_hc = int(st.get('hand_count') or len(hand))
                old_hand_sig = tuple((c.get('name'), c.get('required'), c.get('level')) for c in hand)
                # 1) 通过具体手牌控件自己的 OnSelected 委托出牌（多张手牌可指定下标）
                self.bridge.send(f'play_card|{ci}')
                self._log(f'[内部] 出牌：第 {ci+1} 张「{nm}」' + (('，目标杯 ' + '、'.join(str(t + 1) for t in targets)) if targets else ''))
                # 2) 等卡牌进入目标选择/结算（targeted 牌会先让 phase 离开 card_play；0 目标牌手牌会变化）
                deadline = time.time() + 3.0
                activated = False
                if need_n == 0:
                    activated = True
                while time.time() < deadline:
                    s = self.bridge.read_state()
                    if s and s.get('_age', 99) < 1.5:
                        if (s.get('phase') != 'card_play' or s.get('hand_count') != old_hc
                                or tuple((c.get('name'), c.get('required'), c.get('level')) for c in (s.get('hand') or [])) != old_hand_sig):
                            activated = True; break
                    time.sleep(0.12)
                if targets:
                    if not activated:
                        self._log(f'[内部] 「{nm}」未进入目标选择，放弃后续选杯，避免误喝')
                        return False
                    for j, t in enumerate(targets):
                        s = self.bridge.read_state()
                        if s and (s.get('you') or {}).get('busted'):
                            break
                        self.bridge.send(f'select_glass|{t}')
                        self._log(f'[内部] 卡牌目标：第 {t+1} 只杯')
                        if j < len(targets) - 1:
                            # 多目标牌（双杯双饮/错乱之钟）：先确认第一只杯已被选中，再发第二个目标，避免动画期间丢输入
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
                            if not registered:
                                time.sleep(0.8)
                            else:
                                time.sleep(0.25)
                        else:
                            time.sleep(0.7)
                # 3) 等效果结算：手牌变化/阶段变化，且卡牌动画结束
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
                # 4) 稳住：等动画结束后的状态连续稳定 1.2 秒，避免把过渡态当决策点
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
                self.bridge.send(f'select_glass|{idx}')
                self._log(f'[内部] 选杯：Glass.Select → 第 {idx+1} 只杯')
                self._wait_until(lambda s: s.get('turn_raw') != st.get('turn_raw') or (s.get('you') or {}).get('alcohol') != (st.get('you') or {}).get('alcohol') or s.get('phase') == 'rule_screen' or (s.get('you') or {}).get('busted') or (s.get('femme') or {}).get('busted'), timeout=10.0)
                # 等过场稳定一点
                time.sleep(0.6)
                return True
            if a == 'accept_rule':
                self.bridge.send('handbtn|right|onpressed')
                self._log('[内部] 规则页：接受规则')
                self._wait_until(lambda s: s.get('phase') != 'rule_screen', timeout=6.0)
                time.sleep(0.4)
                return True
            # wait / 未知动作：不做任何事
            return False
        except BridgeError as e:
            self._log('[桥错误] ' + str(e))
            return False
        except Exception as e:
            self._log(f'[动作执行异常] {e.__class__.__name__}: {e}')
            return False
