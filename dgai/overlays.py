# -*- coding: utf-8 -*-
"""悬浮窗：玩家侧 AI 左下、女神侧 AI 右下（可拖动/吸附/记忆），可切换鼠标穿透。"""
from __future__ import annotations
import time
from PySide6.QtCore import Qt, QTimer, QObject, Signal, QPoint, QEvent
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QGraphicsDropShadowEffect, QSizePolicy, QApplication)
from PySide6.QtGui import QCursor
try:
    import win32gui
except Exception:  # pragma: no cover
    win32gui = None

SIDE_NAMES = {'player': '玩家侧 AI', 'goddess': '女神侧 AI'}
SIDE_COLORS = {'player': '#2FD3A2', 'goddess': '#F2B84B'}
SIDE_KEYS = {'player': 'peek_player', 'goddess': 'peek_goddess'}
GAME_TITLES = ('酒鬼女神的酒诡',)

OVERLAY_QSS = """
#ovCard { background-color: rgba(12, 22, 38, 238); border: 2px solid %s; border-radius: 14px; }
#ovHeader { background: transparent; }
#ovDot { color: %s; font-size: 15px; font-weight: 900; }
#ovTitle { color: #EAF2FF; font-size: 13px; font-weight: 800; }
#ovModel { color: #8FA5C4; font-size: 11px; }
#ovBadge { color: #0B1626; background-color: %s; border-radius: 8px; padding: 2px 7px; font-size: 10px; font-weight: 800; }
#ovBadgeWarn { color: #2A1600; background-color: #FFB020; border-radius: 8px; padding: 2px 7px; font-size: 10px; font-weight: 800; }
#ovAction { color: #FFFFFF; font-size: 14px; font-weight: 800; }
#ovSay { color: #DDE9FB; font-size: 12px; }
#ovReason { color: #A9BAD3; font-size: 11px; }
#ovFoot { color: #90A7C7; font-size: 11px; }
#ovLog { color: #8EA3C1; font-size: 10px; }
#ovCollapse { background: rgba(255,255,255,0.10); color: #EAF2FF; border: none; border-radius: 8px; padding: 2px 8px; font-size: 12px; font-weight: 800; }
#ovCollapse:hover { background: rgba(255,255,255,0.22); }
#ovBody { background: transparent; }
"""

class FloatingOverlay(QWidget):
    moved = Signal(int, int)

    def __init__(self, side: str, cfg: dict, parent=None):
        super().__init__(parent)
        self.side = side
        self.cfg = cfg
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setStyleSheet(OVERLAY_QSS % (SIDE_COLORS.get(side, '#4C8DFF'), SIDE_COLORS.get(side, '#4C8DFF'), SIDE_COLORS.get(side, '#4C8DFF')))
        self.setWindowTitle(f'酒诡 AI 悬浮窗 · {SIDE_NAMES.get(side, side)}')
        self._drag = None
        self._clickable = False
        self._collapsed = False
        self._peek = False
        self._show_true = False
        self._width = 372
        self.setFixedWidth(self._width)
        outer = QVBoxLayout(self); outer.setContentsMargins(6, 6, 6, 6); outer.setSpacing(0)
        self.card = QFrame(); self.card.setObjectName('ovCard'); outer.addWidget(self.card)
        sh = QGraphicsDropShadowEffect(self.card); sh.setBlurRadius(24); sh.setOffset(0, 5); sh.setColor(Qt.black)
        self.card.setGraphicsEffect(sh)
        lay = QVBoxLayout(self.card); lay.setContentsMargins(14, 10, 12, 10); lay.setSpacing(4)
        # header (drag handle)
        self.header = QFrame(); self.header.setObjectName('ovHeader'); self.header.setCursor(Qt.SizeAllCursor)
        self.header.setFixedHeight(24)
        self.header.installEventFilter(self)
        hl = QHBoxLayout(self.header); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(6)
        self.dot = QLabel('●'); self.dot.setObjectName('ovDot'); self.dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.title = QLabel(SIDE_NAMES.get(side, side)); self.title.setObjectName('ovTitle'); self.title.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.model = QLabel(''); self.model.setObjectName('ovModel'); self.model.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._model_text = ''
        self.model.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.model.setMinimumWidth(0)
        self.badge = QLabel(''); self.badge.setObjectName('ovBadge'); self.badge.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.badge.hide()
        self.btn_col = QPushButton('−'); self.btn_col.setObjectName('ovCollapse'); self.btn_col.setFixedHeight(22)
        self.btn_col.setCursor(Qt.PointingHandCursor); self.btn_col.setToolTip('折叠 / 展开')
        self.btn_col.clicked.connect(self.toggle_collapse)
        hl.addWidget(self.dot); hl.addWidget(self.title); hl.addWidget(self.model, 1); hl.addWidget(self.badge); hl.addWidget(self.btn_col)
        lay.addWidget(self.header)
        # body
        self.body = QFrame(); self.body.setObjectName('ovBody')
        bl = QVBoxLayout(self.body); bl.setContentsMargins(0, 2, 0, 0); bl.setSpacing(3)
        self.lbl_action = QLabel('等待开局…'); self.lbl_action.setObjectName('ovAction'); self.lbl_action.setWordWrap(True)
        self.lbl_say = QLabel(''); self.lbl_say.setObjectName('ovSay'); self.lbl_say.setWordWrap(True); self.lbl_say.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_reason = QLabel(''); self.lbl_reason.setObjectName('ovReason'); self.lbl_reason.setWordWrap(True); self.lbl_reason.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_foot = QLabel('—'); self.lbl_foot.setObjectName('ovFoot'); self.lbl_foot.setWordWrap(True); self.lbl_foot.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_log = QLabel(''); self.lbl_log.setObjectName('ovLog'); self.lbl_log.setWordWrap(True); self.lbl_log.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bl.addWidget(self.lbl_action); bl.addWidget(self.lbl_say); bl.addWidget(self.lbl_reason); bl.addWidget(self.lbl_foot); bl.addWidget(self.lbl_log)
        lay.addWidget(self.body)
        lay.addStretch(1)
        self._recent_logs = []
        self.set_data({}, {}, '')
        self._apply_config()
        self._refresh_size()
        self.apply_clickable()

    # ---------- basic state ----------
    def _is_allowed_peek(self) -> bool:
        return bool(self._peek or self._show_true)

    def set_peek(self, flag: bool, show_true: bool = False):
        self._peek = bool(flag)
        self._show_true = bool(show_true)
        if flag:
            self.badge.setText('非公平透视')
            self.badge.setObjectName('ovBadgeWarn'); self.badge.style().unpolish(self.badge); self.badge.style().polish(self.badge)
            self.badge.show()
        else:
            self.badge.hide()

    def set_model(self, model: str):
        self._model_text = str(model or '')
        self._elide_model()
        self.model.setToolTip(self._model_text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide_model()

    def _elide_model(self):
        fm = self.model.fontMetrics()
        w = max(24, self.model.width() - 2)
        self.model.setText(fm.elidedText(self._model_text, Qt.ElideRight, w))

    def _apply_config(self):
        c = self.cfg or {}
        self._clickable = bool(c.get('clickable', False))
        try:
            op = float(c.get('opacity', 0.93))
        except Exception:
            op = 0.93
        op = max(0.35, min(1.0, op))
        self.setWindowOpacity(op)
        self._collapsed = bool(c.get('collapsed', False))
        self._sync_collapse()

    def apply_clickable(self):
        self._set_click_through(not self._clickable)
        self.btn_col.setVisible(self._clickable)
        self.body.setAttribute(Qt.WA_TransparentForMouseEvents, self._clickable is False)
        # when click-through, labels don't intercept; when clickable they can be selected
        self.header.setCursor(Qt.SizeAllCursor if self._clickable else Qt.ArrowCursor)

    def _set_click_through(self, on: bool):
        if win32gui is None: return
        try:
            hwnd = int(self.winId())
            ex = win32gui.GetWindowLong(hwnd, -20)
            if on:
                ex |= 0x00000020 | 0x00080000  # WS_EX_TRANSPARENT | WS_EX_LAYERED
            else:
                ex &= ~0x00000020
                ex |= 0x00080000
            win32gui.SetWindowLong(hwnd, -20, ex)
            win32gui.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0040)
        except Exception:
            pass

    def toggle_collapse(self):
        self._collapsed = not self._collapsed
        self.cfg['collapsed'] = self._collapsed
        self._sync_collapse()
        self._refresh_size()

    def _sync_collapse(self):
        self.body.setVisible(not self._collapsed)
        self.btn_col.setText('+' if self._collapsed else '−')
        if self._collapsed:
            self.setMinimumHeight(60); self.setMaximumHeight(60)
        else:
            self.setMinimumHeight(0); self.setMaximumHeight(16777215)

    def _refresh_size(self):
        if self._collapsed:
            self.resize(self._width, 60)
            return
        self.setFixedWidth(self._width)
        lay = self.layout()
        lay.activate()
        if lay.hasHeightForWidth():
            h = int(lay.heightForWidth(self._width))
        else:
            self.adjustSize()
            h = int(self.sizeHint().height())
        h = max(96, min(360, h))
        self.resize(self._width, h)

    def _schedule_refresh(self):
        # 文本/换行布局要等事件循环下一拍才稳定，立即和延后各刷新一次，避免文字重叠
        self._refresh_size()
        QTimer.singleShot(0, self._refresh_size)

    # ---------- content ----------
    def set_data(self, state: dict, action: dict | None, status: str = ''):
        st = state or {}; act = action or {}
        try:
            y = st.get('you') or {}; f = st.get('femme') or {}
            tno = int(st.get('turn_raw') or 0) + 1
            phase = {'bottle_draft': '审酒单', 'card_play': '出牌', 'glasses': '选杯', 'rule_screen': '梵诡规则'}.get(st.get('phase'), '等待画面')
            cups = []; peeked = False
            for g in (st.get('glasses') or []):
                if g.get('opened') and g.get('alcohol') is not None:
                    cups.append(_fmt_cup(g.get('alcohol')))
                elif self._is_allowed_peek() and g.get('true_alcohol') is not None:
                    cups.append('*' + _fmt_cup(g.get('true_alcohol'))); peeked = True
                else:
                    cups.append('?')
            cup_txt = ('  ·  杯 ' + '/'.join(cups) + ('（*透视）' if peeked else '')) if cups else ''
            hand = st.get('hand') or []
            hand_txt = ('  ·  手牌 ' + ' '.join(str(c.get('name', '?')) for c in hand[:4])) if hand else ''
            self.lbl_foot.setText(f'第{st.get("round", "—")}轮 T{tno} · {phase} · 你{y.get("alcohol", "—")}/{y.get("alcoholMax", "—")} · 梵{f.get("alcohol", "—")}/{f.get("alcoholMax", "—")}{cup_txt}{hand_txt}')
        except Exception:
            pass
        if act:
            self.set_action(act, st)
        elif status:
            self.lbl_action.setText(status)
        self._schedule_refresh()

    def set_action(self, action: dict, state: dict | None = None):
        from .dsl import describe_action
        try:
            line = describe_action(action, state)
        except Exception:
            line = str(action.get('action', '…'))
        self.lbl_action.setText(line if line else '等待下一步…')
        say = str(action.get('say') or '').strip()
        reason = str(action.get('reason') or '').strip()
        self.lbl_say.setText(('“' + say + '”') if say else '')
        self.lbl_say.setVisible(bool(say))
        self.lbl_reason.setText(reason)
        self.lbl_reason.setVisible(bool(reason))
        if action.get('_fallback'):
            self.lbl_log.setText('（本地安全策略）')
        self._schedule_refresh()

    def set_thinking(self, value: bool):
        if value:
            self.lbl_action.setText('AI 正在读取盘面、规划下一步…')
        elif self.lbl_action.text().startswith('AI 正在读取'):
            self.lbl_action.setText('等待下一步…')
            self._refresh_size()

    def add_log(self, text: str, level: str = 'info'):
        if level in ('debug',):
            return
        t = time.strftime('%H:%M:%S')
        text = str(text or '')
        if len(text) > 66:
            text = text[:64] + '…'
        self._recent_logs.append(f'{t}  {text}')
        self._recent_logs = self._recent_logs[-2:]
        self.lbl_log.setText('\n'.join(self._recent_logs))
        self._schedule_refresh()

    # ---------- events ----------
    def eventFilter(self, obj, ev):
        if obj is self.header:
            et = ev.type()
            if et == QEvent.Type.MouseButtonPress and ev.button() == Qt.LeftButton and self._clickable:
                self._drag = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
                ev.accept(); return True
            if et == QEvent.Type.MouseMove and self._drag is not None and self._clickable:
                self.move(ev.globalPosition().toPoint() - self._drag)
                ev.accept(); return True
            if et == QEvent.Type.MouseButtonRelease and self._drag is not None and self._clickable:
                self._drag = None
                self.moved.emit(self.x(), self.y())
                ev.accept(); return True
        return super().eventFilter(obj, ev)

    def showEvent(self, ev):
        super().showEvent(ev)
        if not hasattr(self, '_fade'):
            self.setWindowOpacity(0.0)
            self._fade_from = 0.0
            from PySide6.QtCore import QPropertyAnimation
            self._fade = QPropertyAnimation(self, b'windowOpacity', self)
            self._fade.setDuration(220)
        self._fade.stop()
        self._fade.setStartValue(0.0); self._fade.setEndValue(float((self.cfg or {}).get('opacity', 0.93)))
        self._fade.start()


def _fmt_cup(v):
    try:
        v = float(v)
        return ('%g°' % v)
    except Exception:
        return str(v)


class OverlayManager(QObject):
    def __init__(self, cfg: dict, persist_cb=None):
        super().__init__()
        self.cfg = cfg
        self.persist = persist_cb or (lambda: None)
        self._active = set()
        self._last_state = {}
        self.overlays = {}
        for side in ('player', 'goddess'):
            c = cfg.setdefault('overlays', {}).setdefault(side, {})
            c.setdefault('enabled', side == 'player')
            c.setdefault('clickable', False)
            c.setdefault('pos', 'left_bottom' if side == 'player' else 'right_bottom')
            c.setdefault('opacity', 0.93)
            c.setdefault('collapsed', False)
            ov = FloatingOverlay(side, c)
            ov.moved.connect(lambda x, y, s=side: self._on_moved(s, x, y))
            self.overlays[side] = ov
        self._timer = QTimer(self); self._timer.setInterval(260); self._timer.timeout.connect(self.tick); self._timer.start()
        self.refresh_visibility()

    def _on_moved(self, side, x, y):
        c = self.cfg['overlays'].setdefault(side, {})
        c['pos'] = 'custom'; c['x'] = int(x); c['y'] = int(y)
        self.persist()

    def apply_config(self):
        for side, ov in self.overlays.items():
            ov._apply_config(); ov.apply_clickable()
        self.refresh_visibility()

    def _apply_peek_side(self, side):
        f = self.cfg.get('fairness') or {}
        ov = self.overlays.get(side)
        if ov is None: return
        ov.set_peek(bool(f.get(SIDE_KEYS.get(side), False)), bool(f.get('show_player', False)))

    def set_peek(self):
        for side, ov in self.overlays.items():
            self._apply_peek_side(side)
            try: ov.set_data(self._last_state, None, '')
            except Exception: pass

    def set_model(self, side, model):
        self.overlays[side].set_model(model)

    def set_data(self, st):
        self._last_state = st or {}
        for side, ov in self.overlays.items():
            self._apply_peek_side(side)
            try: ov.set_data(self._last_state, None, '')
            except Exception: pass

    def set_action(self, side, act, st=None):
        ov = self.overlays.get(side)
        if ov is not None:
            try: ov.set_action(act, st)
            except Exception: pass

    def set_thinking(self, side, on):
        ov = self.overlays.get(side)
        if ov is not None:
            try: ov.set_thinking(on)
            except Exception: pass

    def add_log(self, side, text):
        ov = self.overlays.get(side)
        if ov is not None:
            try: ov.add_log(text)
            except Exception: pass

    def set_active_sides(self, sides):
        self._active = set(sides)
        self.refresh_visibility()

    def refresh_visibility(self):
        for side, ov in self.overlays.items():
            enabled = bool((self.cfg.get('overlays') or {}).get(side, {}).get('enabled', side == 'player'))
            want = side in self._active and enabled
            if want:
                if not ov.isVisible():
                    ov.show()
                ov.raise_()
            elif ov.isVisible():
                ov.hide()

    def tick(self):
        # Self-heal: on some Windows/Qt combinations a parentless Qt.Tool window
        # can become visible when the main window shows. Re-assert visibility
        # every tick so disabled / inactive overlays never linger on screen.
        self.refresh_visibility()
        rect = self._game_rect()
        for side, ov in self.overlays.items():
            if not ov.isVisible(): continue
            c = self.cfg.get('overlays', {}).get(side, {})
            pos = c.get('pos') or ('left_bottom' if side == 'player' else 'right_bottom')
            gx, gy, gw, gh = rect
            w, h = ov.width(), ov.height()
            if pos == 'custom' and c.get('x') is not None and c.get('y') is not None:
                x, y = int(c.get('x', 0)), int(c.get('y', 0))
            elif pos == 'right_bottom':
                x, y = gx + gw - w - 20, gy + gh - h - 20
            elif pos == 'left_top':
                x, y = gx + 20, gy + 80
            elif pos == 'right_top':
                x, y = gx + gw - w - 20, gy + 80
            else:
                x, y = gx + 20, gy + gh - h - 20
            # 防止窗口跑出屏幕
            try:
                scr = QApplication.screenAt(QPoint(x + w // 2, y + h // 2)) or QApplication.primaryScreen()
                if scr:
                    r = scr.availableGeometry()
                    x = max(r.x(), min(x, r.x() + r.width() - w))
                    y = max(r.y(), min(y, r.y() + r.height() - h))
            except Exception:
                pass
            if ov.x() != x or ov.y() != y:
                ov.move(x, y)

    def _game_rect(self):
        if win32gui is not None:
            for title in GAME_TITLES:
                try:
                    h = win32gui.FindWindow(None, title)
                    if h and win32gui.IsWindowVisible(h):
                        l, t, r, b = win32gui.GetWindowRect(h)
                        if r - l > 300 and b - t > 200:
                            return int(l), int(t), int(r - l), int(b - t)
                except Exception:
                    pass
        scr = QApplication.primaryScreen()
        if scr:
            r = scr.availableGeometry(); return r.x(), r.y(), r.width(), r.height()
        return 0, 0, 1920, 1080
