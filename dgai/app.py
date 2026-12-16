# -*- coding: utf-8 -*-
"""酒诡 AI 桥 · 独立桌面界面（单窗口、上下两个文本区）。
参考网易云音乐桌面端的红白紧凑风格：左侧导航、右侧内容，AI 输出与运行日志在同一窗口内上下分栏。
"""
from __future__ import annotations
import sys, threading, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QObject, Signal, QSize
from PySide6.QtGui import QFont, QFontDatabase, QShortcut, QKeySequence, QTextCursor
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QLabel, QPushButton, QTextEdit, QPlainTextEdit, QProgressBar, QComboBox,
                               QCheckBox, QDialog, QFormLayout, QLineEdit, QDoubleSpinBox, QSpinBox, QMessageBox,
                               QSizePolicy, QFrame, QSplitter, QButtonGroup)

from .bridge import load_config, save_config, GameBridge
from .controller import BridgeController
from .vision import ModelClient
from . import cards as card_db

APP_TITLE = '酒诡 AI 桥'

STYLE = """
QMainWindow { background: #F4F4F6; }
QWidget#root { background: #F4F4F6; }
QFrame#sidebar { background: #ECECEF; border-right: 1px solid #E2E2E6; }
QWidget#mainPane { background: #F5F5F7; }
QLabel#logoBadge { background: #C62F2F; color: #FFFFFF; border-radius: 10px; font-size: 18px; font-weight: 800; }
QLabel#appName { color: #1F1F1F; font-size: 16px; font-weight: 800; }
QLabel#appSub { color: #9B9BA2; font-size: 11px; }
QLabel#navSection { color: #9B9BA2; font-size: 11px; font-weight: 700; padding-left: 8px; letter-spacing: 1px; }
QPushButton#modeBtn { text-align: left; background: transparent; border: none; border-radius: 10px; padding: 11px 12px; color: #55555D; font-size: 14px; font-weight: 600; }
QPushButton#modeBtn:hover { background: #E2E2E7; }
QPushButton#modeBtn:checked { background: #FBE9E9; color: #C62F2F; font-weight: 800; border-left: 3px solid #C62F2F; padding-left: 9px; }
QPushButton#sideGhost { text-align: left; background: transparent; border: none; color: #6F6F77; padding: 7px 10px; font-size: 13px; border-radius: 8px; }
QPushButton#sideGhost:hover { background: #E2E2E7; color: #333333; }
QPushButton#sideGhost:disabled { color: #B8B8BF; }
QLabel#pageTitle { color: #1F1F1F; font-size: 23px; font-weight: 800; }
QLabel#pageSub { color: #9B9BA2; font-size: 12px; }
QLabel#statusRunning { color: #C62F2F; background: #FBE9E9; border-radius: 12px; padding: 5px 10px; font-size: 12px; font-weight: 700; }
QLabel#statusIdle { color: #77777F; background: #E9E9ED; border-radius: 12px; padding: 5px 10px; font-size: 12px; font-weight: 700; }
QLabel#pill { color: #66666E; background: #ECECF0; border-radius: 10px; padding: 4px 9px; font-size: 12px; }
QLabel#pillGood { color: #2F7D55; background: #E8F4EC; border-radius: 10px; padding: 4px 9px; font-size: 12px; }
QLabel#pillBad { color: #B5482A; background: #FCEDE8; border-radius: 10px; padding: 4px 9px; font-size: 12px; }
QFrame#card { background: #FFFFFF; border: 1px solid #E8E8EC; border-radius: 14px; }
QLabel#stage { color: #C62F2F; font-size: 13px; font-weight: 800; }
QLabel#turn { color: #1F1F1F; font-size: 20px; font-weight: 800; }
QLabel#coin { color: #6A6A72; background: #F4F4F6; border-radius: 10px; padding: 4px 9px; font-size: 12px; font-weight: 600; }
QLabel#scoreName { color: #8E8E96; font-size: 12px; font-weight: 700; }
QLabel#youScore { color: #C62F2F; font-size: 22px; font-weight: 800; }
QLabel#femScore { color: #4A4A52; font-size: 22px; font-weight: 800; }
QLabel#meta { color: #606068; font-size: 13px; }
QLabel#hand { color: #7C7C84; font-size: 13px; }
QProgressBar { background: #F0F0F3; border: none; border-radius: 4px; height: 7px; }
QProgressBar#youBar::chunk { background: #C62F2F; border-radius: 4px; }
QProgressBar#femBar::chunk { background: #9C9CA4; border-radius: 4px; }
QLabel#panelTitle { color: #33333B; font-weight: 800; font-size: 15px; }
QLabel#panelHint { color: #8A8A92; font-size: 12px; }
QTextEdit#aiView { background: #FFFFFF; color: #2C2C32; border: 1px solid #E8E8EC; border-radius: 12px; padding: 14px; font-size: 14px; selection-background-color: #F3C7C7; }
QPlainTextEdit#logView { background: #FAFAFB; color: #5A5A62; border: 1px solid #E8E8EC; border-radius: 12px; padding: 12px; font-size: 12px; selection-background-color: #E7E7EC; }
QPushButton#primary { background: #C62F2F; color: #FFFFFF; border: none; border-radius: 18px; padding: 10px 20px; font-size: 14px; font-weight: 800; }
QPushButton#primary:hover { background: #D43B3B; }
QPushButton#primary:pressed { background: #AE2525; }
QPushButton#ghost { background: #FFFFFF; color: #4B4B53; border: 1px solid #DEDEE3; border-radius: 16px; padding: 8px 14px; font-size: 13px; font-weight: 600; }
QPushButton#ghost:hover { border-color: #C62F2F; color: #C62F2F; }
QPushButton#ghost:pressed { background: #FBE9E9; }
QPushButton#ghost:disabled { color: #BDBDC4; border-color: #EAEAEE; background: #FAFAFB; }
QPushButton#micro { background: transparent; color: #8A8A92; border: none; border-radius: 6px; padding: 4px 8px; font-size: 12px; }
QPushButton#micro:hover { color: #C62F2F; background: #F9EFEF; }
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox { background: #FFFFFF; color: #33333B; border: 1px solid #DEDEE3; border-radius: 8px; padding: 7px 10px; font-size: 13px; }
QComboBox:hover, QLineEdit:hover { border-color: #C9C9D0; }
QComboBox:focus, QLineEdit:focus { border-color: #C62F2F; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #FFFFFF; color: #33333B; selection-background-color: #FBE9E9; selection-color: #C62F2F; border: 1px solid #DEDEE3; outline: 0; font-size: 13px; }
QCheckBox { color: #5A5A62; font-size: 13px; spacing: 7px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #CFCFD6; border-radius: 4px; background: #FFFFFF; }
QCheckBox::indicator:checked { background: #C62F2F; border-color: #C62F2F; }
QSplitter::handle { background: #F5F5F7; height: 12px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #D2D2DA; border-radius: 5px; min-height: 26px; }
QScrollBar::handle:vertical:hover { background: #B8B8C2; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #33333B; color: #FFFFFF; border: none; padding: 6px 9px; border-radius: 6px; font-size: 12px; }
QDialog { background: #F7F7F8; }
QDialog QLabel { color: #4A4A52; font-size: 13px; }
QLabel#dlgTitle { color: #1F1F1F; font-size: 20px; font-weight: 800; }
QLabel#hint { color: #8A8A92; font-size: 12px; }
QLabel#footerHint { color: #9B9BA2; font-size: 11px; }
"""
class EventBus(QObject):
    event = Signal(str, object)

class ModelSettingsDialog(QDialog):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle('模型设置')
        self.setMinimumWidth(430)
        self.setStyleSheet(STYLE)
        lay = QVBoxLayout(self); lay.setContentsMargins(22, 18, 22, 18); lay.setSpacing(10)
        title = QLabel('模型设置'); title.setObjectName('dlgTitle'); lay.addWidget(title)
        hint = QLabel('支持本地 Ollama 与任意 OpenAI 兼容接口。API Key 会明文保存在本机 config.json，请勿分享该文件。')
        hint.setObjectName('hint'); hint.setWordWrap(True); lay.addWidget(hint)
        form = QFormLayout(); form.setSpacing(9); form.setLabelAlignment(Qt.AlignRight)
        self.provider = QComboBox(); self.provider.addItem('本地 Ollama', 'ollama'); self.provider.addItem('OpenAI 兼容 API', 'openai')
        ai = cfg.get('ai', {})
        self.provider.setCurrentIndex(0 if str(ai.get('provider', 'ollama')) == 'ollama' else 1)
        self.base_url = QLineEdit(str(ai.get('base_url', 'http://127.0.0.1:19100')))
        self.model = QLineEdit(str(ai.get('model', 'qwen3.5:9b')))
        self.api_key = QLineEdit(str(ai.get('api_key', ''))); self.api_key.setEchoMode(QLineEdit.Password); self.api_key.setPlaceholderText('本地 Ollama 可留空')
        self.temp = QDoubleSpinBox(); self.temp.setRange(0.0, 2.0); self.temp.setSingleStep(0.1); self.temp.setValue(float(ai.get('temperature', 0.2)))
        self.timeout = QSpinBox(); self.timeout.setRange(10, 600); self.timeout.setSuffix(' 秒'); self.timeout.setValue(int(ai.get('timeout_seconds', 240)))
        form.addRow(QLabel('模型来源'), self.provider); form.addRow(QLabel('接口地址'), self.base_url)
        form.addRow(QLabel('模型名'), self.model); form.addRow(QLabel('API Key'), self.api_key)
        form.addRow(QLabel('温度'), self.temp); form.addRow(QLabel('超时'), self.timeout)
        lay.addLayout(form)
        row = QHBoxLayout(); row.addStretch(1)
        cancel = QPushButton('取消'); cancel.setObjectName('ghost'); cancel.clicked.connect(self.reject)
        save = QPushButton('保存并生效'); save.setObjectName('primary'); save.clicked.connect(self.accept)
        row.addWidget(cancel); row.addWidget(save); lay.addLayout(row)

    def values(self) -> dict:
        ai = dict(self.cfg.get('ai', {}))
        ai.update({'provider': self.provider.currentData(), 'base_url': self.base_url.text().strip(), 'model': self.model.text().strip(),
                   'api_key': self.api_key.text().strip(), 'temperature': float(self.temp.value()), 'timeout_seconds': int(self.timeout.value())})
        return ai

class PlacementManager:
    """单窗口定位：独立（副屏居中）或跟随游戏左/右侧。"""
    def __init__(self, win: 'MainWindow'):
        self.win = win; self.last_key = None
    def _game_rect(self):
        try:
            import win32gui
            h = win32gui.FindWindow(None, '酒鬼女神的酒诡')
            if h and win32gui.IsWindowVisible(h):
                return win32gui.GetWindowRect(h)
        except Exception:
            pass
        return None
    def _tuck_game_into_primary(self):
        if not self.win.cfg.get('panel', {}).get('organize_game_window', True):
            return
        try:
            import win32gui, win32con
            h = win32gui.FindWindow(None, '酒鬼女神的酒诡')
            if not h or not win32gui.IsWindowVisible(h): return
            l, t, r, b = win32gui.GetWindowRect(h)
            prim = QApplication.primaryScreen(); sec = None
            for s in QApplication.screens():
                if s is not prim: sec = s; break
            if sec is None: return
            sg = sec.geometry()
            if r > sg.x() + 4:
                W, H = prim.geometry().width(), prim.geometry().height()
                win32gui.SetWindowPos(h, 0, 0, 0, min(W, max(1280, r - l) if (r - l) <= W else W), min(H, max(720, b - t) if (b - t) <= H else H), win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
        except Exception:
            pass
    def apply(self):
        cfg = self.win.cfg; p = cfg.get('panel', {})
        placement = p.get('placement', 'independent'); side = p.get('side', 'right')
        scr = QApplication.primaryScreen(); g = scr.availableGeometry() if scr else None
        screens = QApplication.screens(); sec = None
        for s in screens:
            if s is not scr:
                sec = s; break
        width = 660
        if placement == 'independent':
            if sec is not None:
                self._tuck_game_into_primary()
                sg = sec.availableGeometry()
                height = min(940, sg.height() - 80)
                x = sg.x() + (sg.width() - width) // 2
                y = sg.y() + max(16, (sg.height() - height) // 2 - 40)
                key = ('independent', sec.name(), x, y, width, height)
            else:
                gr = self._game_rect() or (g.x(), g.y(), g.width(), g.height())
                left, top, right, bottom = gr
                width = min(660, max(560, g.width() // 3))
                height = min(940, g.height() - 80)
                # 主屏无副屏时：优先放在游戏右侧空位，否则贴游戏右缘
                if g.x() + g.width() - right >= width + 8:
                    x = right + 8
                else:
                    x = max(g.x() + 8, right - width - 10)
                y = max(g.y() + 20, min(g.y() + 50, g.y() + g.height() - height - 10))
                key = ('independent_primary', x, y, width, height)
        else:
            gr = self._game_rect() or (g.x(), g.y(), g.width(), g.height())
            left, top, right, bottom = gr
            width = 600
            if side == 'right' and g.x() + g.width() - right >= width + 8:
                x = right + 8
            elif side == 'left' and left - g.x() >= width + 8:
                x = left - width - 8
            else:
                x = (right - width - 10) if side == 'right' else (left + 10)
            y = max(g.y() + 12, top + 24)
            height = min(920, g.y() + g.height() - y - 12)
            if height < 520:
                height = min(920, g.height() - 40); y = max(g.y() + 10, (g.y() + g.height() - height) // 2)
            key = ('follow', side, x, y, width, height, right, bottom)
        if key == self.last_key:
            return
        self.last_key = key
        self.win.setGeometry(x, y, width, height)
        self.win.raise_()

class MainWindow(QMainWindow):
    def __init__(self, cfg: dict, ctrl: BridgeController, bus: EventBus, initial_mode='human'):
        super().__init__()
        self.cfg = cfg; self.ctrl = ctrl; self.bus = bus
        self.setWindowTitle(APP_TITLE); self.setMinimumSize(560, 760); self.resize(660, 900)
        self.setStyleSheet(STYLE)
        self.running = False; self.mode = initial_mode if initial_mode in ('human', 'auto') else 'human'
        self.last_suggestion = None; self.ai_text = ''; self._dead_ticks = 0
        root = QWidget(); root.setObjectName('root'); self.setCentralWidget(root)
        outer = QHBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)

        # ---------------- 左侧栏 ----------------
        side = QFrame(); side.setObjectName('sidebar'); side.setFixedWidth(168)
        sl = QVBoxLayout(side); sl.setContentsMargins(12, 16, 10, 14); sl.setSpacing(5)
        brand = QHBoxLayout(); brand.setSpacing(9)
        badge = QLabel('酒'); badge.setObjectName('logoBadge'); badge.setFixedSize(36, 36); badge.setAlignment(Qt.AlignCenter); brand.addWidget(badge)
        btxt = QVBoxLayout(); btxt.setSpacing(0)
        nm = QLabel('酒诡 AI 桥'); nm.setObjectName('appName'); btxt.addWidget(nm)
        sb = QLabel('DGAIBridge'); sb.setObjectName('appSub'); btxt.addWidget(sb)
        brand.addLayout(btxt); sl.addLayout(brand); sl.addSpacing(16)
        sec1 = QLabel('对弈模式'); sec1.setObjectName('navSection'); sl.addWidget(sec1)
        self.btn_human = QPushButton('人机参谋'); self.btn_human.setObjectName('modeBtn'); self.btn_human.setCheckable(True); self.btn_human.setChecked(self.mode == 'human'); self.btn_human.setFixedHeight(44); self.btn_human.setToolTip('你操作游戏，AI 只给建议；F9 可代执行当前建议'); sl.addWidget(self.btn_human)
        self.btn_auto = QPushButton('AI 自动对弈'); self.btn_auto.setObjectName('modeBtn'); self.btn_auto.setCheckable(True); self.btn_auto.setChecked(self.mode == 'auto'); self.btn_auto.setFixedHeight(44); self.btn_auto.setToolTip('AI 代打玩家方，对抗内置梵'); sl.addWidget(self.btn_auto)
        self.mode_group = QButtonGroup(self); self.mode_group.setExclusive(True)
        self.mode_group.addButton(self.btn_human); self.mode_group.addButton(self.btn_auto)
        self.btn_human.clicked.connect(lambda checked=False: self.set_mode('human'))
        self.btn_auto.clicked.connect(lambda checked=False: self.set_mode('auto'))
        sl.addSpacing(14)
        sec2 = QLabel('界面位置'); sec2.setObjectName('navSection'); sl.addWidget(sec2)
        self.place_combo = QComboBox(); self.place_combo.addItem('独立窗口', 'independent'); self.place_combo.addItem('跟随游戏·右侧', 'follow_right'); self.place_combo.addItem('跟随游戏·左侧', 'follow_left'); sl.addWidget(self.place_combo)
        self.chk_top = QCheckBox('窗口置顶'); self.chk_top.setChecked(bool(cfg.get('panel', {}).get('topmost', True))); sl.addWidget(self.chk_top)
        sl.addSpacing(14)
        sec3 = QLabel('工具'); sec3.setObjectName('navSection'); sl.addWidget(sec3)
        self.btn_model = QPushButton('模型设置'); self.btn_model.setObjectName('sideGhost'); self.btn_model.clicked.connect(self.open_model_settings); sl.addWidget(self.btn_model)
        self.btn_ollama = QPushButton('启动本地模型'); self.btn_ollama.setObjectName('sideGhost'); self.btn_ollama.clicked.connect(self.start_local_model); sl.addWidget(self.btn_ollama)
        self.btn_reload = QPushButton('重载游戏桥'); self.btn_reload.setObjectName('sideGhost'); self.btn_reload.clicked.connect(self.reload_bridge); sl.addWidget(self.btn_reload)
        self.btn_launch = QPushButton('启动游戏'); self.btn_launch.setObjectName('sideGhost'); self.btn_launch.clicked.connect(self.launch_game); sl.addWidget(self.btn_launch)
        sl.addStretch(1)
        ver = QLabel('v2.2 · 内部直连'); ver.setObjectName('appSub'); sl.addWidget(ver)
        outer.addWidget(side)

        # ---------------- 右侧主区域 ----------------
        mainp = QWidget(); mainp.setObjectName('mainPane'); outer.addWidget(mainp, 1)
        ml = QVBoxLayout(mainp); ml.setContentsMargins(18, 14, 18, 12); ml.setSpacing(10)

        # header
        hrow = QHBoxLayout(); hrow.setSpacing(8)
        hcol = QVBoxLayout(); hcol.setSpacing(0)
        t = QLabel('对弈控制台'); t.setObjectName('pageTitle'); hcol.addWidget(t)
        sub = QLabel('内部直调 · 不模拟键鼠'); sub.setObjectName('pageSub'); hcol.addWidget(sub)
        hrow.addLayout(hcol, 1)
        self.status_pill = QLabel('● 等待启动'); self.status_pill.setObjectName('statusIdle'); hrow.addWidget(self.status_pill, 0, Qt.AlignTop)
        ml.addLayout(hrow)

        conn = QHBoxLayout(); conn.setSpacing(6)
        self.game_pill = QLabel('● 游戏桥：检查中'); self.game_pill.setObjectName('pill'); conn.addWidget(self.game_pill)
        self.model_pill = QLabel('模型'); self.model_pill.setObjectName('pill'); conn.addWidget(self.model_pill, 1)
        ml.addLayout(conn)

        # mode hint strip
        self.mode_hint = QLabel(''); self.mode_hint.setObjectName('panelHint'); self.mode_hint.setWordWrap(True); ml.addWidget(self.mode_hint)

        # state card
        sc = QFrame(); sc.setObjectName('card'); scl = QVBoxLayout(sc); scl.setContentsMargins(12, 10, 12, 10); scl.setSpacing(6)
        top = QHBoxLayout(); top.setSpacing(8)
        self.stage = QLabel('尚未读盘'); self.stage.setObjectName('stage'); top.addWidget(self.stage); top.addStretch(1)
        self.coin_lbl = QLabel('金币 —'); self.coin_lbl.setObjectName('coin'); top.addWidget(self.coin_lbl)
        scl.addLayout(top)
        self.turn_lbl = QLabel('—'); self.turn_lbl.setObjectName('turn'); scl.addWidget(self.turn_lbl)
        self.meta_lbl = QLabel('—'); self.meta_lbl.setObjectName('meta'); self.meta_lbl.setWordWrap(True); scl.addWidget(self.meta_lbl)
        sr = QHBoxLayout(); sr.setSpacing(12)
        yb = QVBoxLayout(); yb.setSpacing(3); yl = QHBoxLayout(); yl.setSpacing(6)
        yn = QLabel('你 YOU'); yn.setObjectName('scoreName'); self._lab_you = QLabel('— / —'); self._lab_you.setObjectName('youScore'); yl.addWidget(yn); yl.addStretch(1); yl.addWidget(self._lab_you); yb.addLayout(yl)
        self.you_bar = QProgressBar(); self.you_bar.setObjectName('youBar'); self.you_bar.setTextVisible(False); self.you_bar.setFixedHeight(6); yb.addWidget(self.you_bar); sr.addLayout(yb, 1)
        fb = QVBoxLayout(); fb.setSpacing(3); fl = QHBoxLayout(); fl.setSpacing(6)
        fn = QLabel('梵 FEMME'); fn.setObjectName('scoreName'); self._lab_fem = QLabel('— / —'); self._lab_fem.setObjectName('femScore'); fl.addWidget(fn); fl.addStretch(1); fl.addWidget(self._lab_fem); fb.addLayout(fl)
        self.fem_bar = QProgressBar(); self.fem_bar.setObjectName('femBar'); self.fem_bar.setTextVisible(False); self.fem_bar.setFixedHeight(6); fb.addWidget(self.fem_bar); sr.addLayout(fb, 1)
        scl.addLayout(sr)
        self.hand_lbl = QLabel('手牌：—'); self.hand_lbl.setObjectName('hand'); self.hand_lbl.setWordWrap(True); scl.addWidget(self.hand_lbl)
        ml.addWidget(sc)

        # splitter: AI output + log
        split = QSplitter(Qt.Vertical); split.setChildrenCollapsible(False); split.setHandleWidth(8)
        ai_panel = QWidget(); apl = QVBoxLayout(ai_panel); apl.setContentsMargins(0, 0, 0, 0); apl.setSpacing(5)
        ahr = QHBoxLayout(); ahr.setSpacing(6); at = QLabel('▍AI 输出'); at.setObjectName('panelTitle'); ahr.addWidget(at); ahr.addStretch(1); self.say_lbl = QLabel(''); self.say_lbl.setObjectName('panelHint'); ahr.addWidget(self.say_lbl); apl.addLayout(ahr)
        self.ai_view = QTextEdit(); self.ai_view.setObjectName('aiView'); self.ai_view.setReadOnly(True)
        self.ai_view.setPlaceholderText('启动后，AI 的建议与理由会显示在这里。\n人机参谋：你操作游戏，AI 只给建议；需要时按 F9 代你执行当前这一手。\nAI 自动对弈：AI 自动读盘、出牌、选杯，对抗内置梵。')
        self.ai_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); apl.addWidget(self.ai_view, 1); split.addWidget(ai_panel)
        log_panel = QWidget(); lpl = QVBoxLayout(log_panel); lpl.setContentsMargins(0, 0, 0, 0); lpl.setSpacing(5)
        lhr = QHBoxLayout(); lhr.setSpacing(4); lt = QLabel('▍运行日志'); lt.setObjectName('panelTitle'); lhr.addWidget(lt); lhr.addStretch(1)
        self.btn_clear_log = QPushButton('清空'); self.btn_clear_log.setObjectName('micro'); self.btn_clear_log.clicked.connect(self.clear_log); lhr.addWidget(self.btn_clear_log)
        self.btn_export_log = QPushButton('导出'); self.btn_export_log.setObjectName('micro'); self.btn_export_log.clicked.connect(self.export_log); lhr.addWidget(self.btn_export_log); lpl.addLayout(lhr)
        self.log_view = QPlainTextEdit(); self.log_view.setObjectName('logView'); self.log_view.setReadOnly(True); self.log_view.setMaximumBlockCount(3000); self.log_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); lpl.addWidget(self.log_view, 1); split.addWidget(log_panel)
        split.setStretchFactor(0, 5); split.setStretchFactor(1, 4); split.setSizes([300, 240])
        ml.addWidget(split, 1)

        # actions
        ar = QHBoxLayout(); ar.setSpacing(7)
        self.btn_start = QPushButton('▶ 启动 AI 桥 (F8)'); self.btn_start.setObjectName('primary'); self.btn_start.clicked.connect(self.toggle_start); ar.addWidget(self.btn_start)
        self.btn_analyze = QPushButton('立即分析'); self.btn_analyze.setObjectName('ghost'); self.btn_analyze.setToolTip('F10'); self.btn_analyze.clicked.connect(self.analyze_now); ar.addWidget(self.btn_analyze)
        self.btn_exec = QPushButton('执行建议'); self.btn_exec.setObjectName('ghost'); self.btn_exec.setToolTip('F9 · 人机模式'); self.btn_exec.clicked.connect(self.execute_suggestion); self.btn_exec.setEnabled(False); ar.addWidget(self.btn_exec)
        ar.addStretch(1)
        ml.addLayout(ar)
        keys = QLabel('F8 启停 · F10 分析 · F9 执行建议  |  不移动真实鼠标、不发送真实按键到游戏'); keys.setObjectName('footerHint'); ml.addWidget(keys)

        self.bus.event.connect(self.on_event)
        self.place = PlacementManager(self)
        self.place_combo.blockSignals(True)
        p = cfg.get('panel', {}); pl = p.get('placement', 'independent')
        self.place_combo.setCurrentIndex(1 if pl in ('follow', 'follow_right') else (2 if pl == 'follow_left' else 0))
        self._refresh_place_label()
        self.place_combo.blockSignals(False)
        self.place_combo.currentIndexChanged.connect(self.on_place_change)
        self.chk_top.stateChanged.connect(self.on_topmost_change)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)
        self.place_timer = QTimer(self); self.place_timer.timeout.connect(self.place.apply); self.place_timer.start(700)
        QShortcut(QKeySequence('F8'), self, activated=self.toggle_start)
        QShortcut(QKeySequence('F9'), self, activated=self.execute_suggestion)
        QShortcut(QKeySequence('F10'), self, activated=self.analyze_now)
        self.ctrl.set_mode(self.mode)
        self._sync_mode_buttons(); self._update_mode_hint(); self.place.apply(); self.refresh_status(); self.check_health()
        QTimer.singleShot(0, self._apply_topmost)

    # ---------- 基础 ----------
    def _refresh_place_label(self):
        v = self.place_combo.currentData()
        self.place_combo.setToolTip('独立：优先放在副屏，窗口更小；跟随：贴在游戏窗口右侧/左侧')
        if v == 'follow': pass

    def _update_mode_hint(self):
        if self.mode == 'human':
            self.mode_hint.setText('人机参谋：你亲自操作游戏对抗内置梵；AI 只读盘并给建议，按 F9 才代你执行当前这一手。')
        else:
            self.mode_hint.setText('AI 自动对弈：AI 自动读盘、出牌、选杯，代你对抗内置梵；任何时刻可按 F8 暂停。')

    def _style_status(self, text: str, running: bool):
        self.status_pill.setText(text); self.status_pill.setObjectName('statusRunning' if running else 'statusIdle'); self._restyle(self.status_pill)

    def _restyle(self, w):
        w.style().unpolish(w); w.style().polish(w)

    def _model_text(self) -> str:
        ai = self.cfg.get('ai', {}); prov = 'Ollama' if str(ai.get('provider', 'ollama')) == 'ollama' else 'API'
        return f"{prov} · {ai.get('model', '')}"

    def refresh_status(self):
        self.model_pill.setText(self._model_text() + '  ·  ' + str(self.cfg.get('ai', {}).get('base_url', '')))
        ai = self.cfg.get('ai', {})
        is_oll = str(ai.get('provider', 'ollama')) == 'ollama'
        self.btn_ollama.setEnabled(is_oll)
        self.btn_ollama.setToolTip('运行 config.json 中的 ollama_launcher（仅本地 Ollama 模式）' if is_oll else '当前为 API 模式；如改回 Ollama 即可使用')
        self.place_combo.blockSignals(True)
        p = self.cfg.get('panel', {}); pl = p.get('placement', 'independent')
        self.place_combo.setCurrentIndex(1 if pl in ('follow', 'follow_right') else (2 if pl == 'follow_left' else 0))
        self.place_combo.blockSignals(False)

    def open_model_settings(self):
        dlg = ModelSettingsDialog(self.cfg, self)
        if dlg.exec() == QDialog.Accepted:
            self.cfg['ai'].update(dlg.values()); save_config(self.cfg)
            self.ctrl.set_config(self.cfg); self.refresh_status(); self.check_health()
            self.append_log(time.strftime('%H:%M:%S [系统] 模型设置已保存：') + self._model_text())

    def check_health(self):
        def work():
            try:
                h = ModelClient(self.cfg['ai']).health()
                self.bus.event.emit('health', h)
            except Exception as e:
                self.bus.event.emit('health', {'ok': False, 'error': str(e)})
        threading.Thread(target=work, daemon=True).start()

    # ---------- 位置/窗口 ----------
    def _apply_topmost(self):
        on = bool(self.cfg.get('panel', {}).get('topmost', True))
        try:
            import win32gui, win32con
            hwnd = int(self.winId())
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST,
                                  0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        except Exception:
            # 兜底：不销毁重建原生窗口；仅在非 Windows 或 win32 不可用时调整 Qt 标志
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
            self.show()

    def on_topmost_change(self, *args):
        self.cfg.setdefault('panel', {})['topmost'] = bool(self.chk_top.isChecked()); save_config(self.cfg); self._apply_topmost()

    def on_place_change(self):
        v = self.place_combo.currentData(); p = self.cfg['panel']
        if v == 'follow_right': p['placement'] = 'follow'; p['side'] = 'right'
        elif v == 'follow_left': p['placement'] = 'follow'; p['side'] = 'left'
        else: p['placement'] = 'independent'
        save_config(self.cfg); self.place.last_key = None; self.place.apply()

    # ---------- 模式/启动 ----------
    def _sync_mode_buttons(self):
        self.btn_human.setChecked(self.mode == 'human'); self.btn_auto.setChecked(self.mode == 'auto')

    def set_mode(self, mode: str):
        if mode not in ('human', 'auto'): return
        if mode == self.mode and getattr(self.ctrl, 'mode', None) == mode:
            self._sync_mode_buttons(); return
        self.mode = mode
        self._sync_mode_buttons()
        self._update_mode_hint(); self.ctrl.set_mode(mode)
        self.cfg.setdefault('ui', {})['default_mode'] = mode; save_config(self.cfg)
        self.last_suggestion = None; self.btn_exec.setEnabled(False)
        self.append_log(time.strftime('%H:%M:%S [系统] 切换模式 → ') + ('AI 自动对弈' if mode == 'auto' else '人机参谋'))
        if self.running:
            self.ctrl.start(mode)
            self.append_log(time.strftime('%H:%M:%S [系统] 已按新模式重启 AI 桥。'))
            self._style_status('● AI 正在读盘…' if mode == 'auto' else '● 参谋待命', True)

    def toggle_start(self):
        if self.running:
            self.running = False; self.ctrl.stop(); self._set_start_button(False); self._style_status('● 已暂停', False)
            self.append_log(time.strftime('%H:%M:%S [系统] AI 桥已暂停。'))
        else:
            self.running = True; self.last_suggestion = None; self.btn_exec.setEnabled(False)
            self.ctrl.start(self.mode); self._set_start_button(True); self._style_status('● 等待对局盘面…', True)
            self.append_log(time.strftime('%H:%M:%S [系统] AI 桥已启动，当前模式：') + ('AI 自动对弈' if self.mode == 'auto' else '人机参谋'))

    def _set_start_button(self, running: bool):
        self.btn_start.setText('■ 暂停 AI 桥 (F8)' if running else '▶ 启动 AI 桥 (F8)')

    def analyze_now(self):
        if not self.running:
            self.append_log(time.strftime('%H:%M:%S [系统] 请先启动 AI 桥，再立即分析。')); return
        self.ctrl.request_analyze()

    def execute_suggestion(self):
        if not self.running or self.mode != 'human' or not self.last_suggestion: return
        action = self.last_suggestion
        if action.get('action') in (None, 'wait'): return
        self.last_suggestion = None; self.btn_exec.setEnabled(False)
        self.ctrl.request_execute_suggestion(action)

    # ---------- 日志/输出 ----------
    def append_log(self, text: str):
        self.log_view.appendPlainText(str(text))
        sb = self.log_view.verticalScrollBar(); sb.setValue(sb.maximum())

    def clear_log(self):
        self.log_view.clear()

    def export_log(self):
        try:
            d = Path(__file__).resolve().parent.parent / 'logs'; d.mkdir(exist_ok=True)
            p = d / time.strftime('dgai_log_%Y%m%d_%H%M%S.txt')
            p.write_text(self.log_view.toPlainText(), encoding='utf-8')
            QMessageBox.information(self, '导出日志', '已保存到：\n' + str(p))
        except Exception as e:
            QMessageBox.warning(self, '导出失败', str(e))

    def clear_ai(self):
        self.ai_text = ''; self.ai_view.clear(); self.say_lbl.setText(''); self.btn_exec.setEnabled(False); self.last_suggestion = None

    def reload_bridge(self):
        try:
            from .installer import ensure_mod
            res = ensure_mod(self.cfg, force=True)
            self.append_log(time.strftime('%H:%M:%S [系统] 已同步 Lua mod：') + res['mod_dst'])
            if res.get('restart_needed'):
                self.append_log('[系统] 已开启 UE4SS 热重载设置，请重启一次游戏后生效。')
            else:
                self.append_log('[系统] 等待热重载（约 2-4 秒）；若游戏正在对局画面，桥会自动恢复连接。')
        except Exception as e:
            self.append_log(time.strftime('%H:%M:%S [系统] 同步失败：') + str(e))

    def launch_game(self):
        try:
            from .installer import launch_game
            launch_game(self.cfg); self.append_log(time.strftime('%H:%M:%S [系统] 已通过 Steam 请求启动游戏。'))
        except Exception as e:
            self.append_log(time.strftime('%H:%M:%S [系统] 启动失败：') + str(e))

    def start_local_model(self):
        launcher = str(self.cfg.get('ollama_launcher') or '')
        if not launcher:
            self.append_log(time.strftime('%H:%M:%S [系统] 未配置本地模型启动脚本（config.json → ollama_launcher）。')); return
        try:
            import subprocess
            subprocess.Popen(['cmd', '/c', 'start', '', launcher], shell=False)
            self.append_log(time.strftime('%H:%M:%S [系统] 已请求启动本地模型脚本：') + launcher)
            QTimer.singleShot(5000, self.check_health)
        except Exception as e:
            self.append_log(time.strftime('%H:%M:%S [系统] 启动本地模型失败：') + str(e))

    # ---------- 定时 ----------
    def tick(self):
        bridge = self.ctrl.bridge
        alive = bridge.is_alive(3.0); st = bridge.read_state()
        if alive: self._dead_ticks = 0
        else: self._dead_ticks += 1
        shown_alive = self._dead_ticks < 3
        self.game_pill.setText('● 游戏桥已连接' if shown_alive else '● 游戏桥未连接')
        self.game_pill.setObjectName('pillGood' if shown_alive else 'pill'); self._restyle(self.game_pill)
        if not self.running and st and st.get('ok') and st.get('_age', 99) < 3 and st.get('phase') != 'unknown':
            self.update_state(st)
        elif not self.running and (not st or not st.get('ok')):
            self.stage.setText('等待游戏桥'); self.turn_lbl.setText('—')
        if self.running and self._dead_ticks >= 4:
            self._style_status('● 等待游戏桥恢复…', True)

    # ---------- 事件 ----------
    def on_event(self, kind: str, data):
        if kind == 'log':
            self.append_log(str(data)); return
        if kind == 'state':
            self.update_state(data or {}); return
        if kind == 'thinking':
            if data: self._style_status('● AI 正在思考…', True)
            return
        if kind == 'ai_clear':
            self.ai_text = ''; self.ai_view.setPlainText('AI 正在读取盘面、规划下一步…'); self.say_lbl.setText('正在思考'); return
        if kind == 'delta':
            return
        if kind == 'suggestion':
            self.show_suggestion(data or {}); return
        if kind == 'health':
            ok = bool(data.get('ok')); err = data.get('error') or ''
            self.model_pill.setText(('● ' if ok else '● 未就绪 · ') + self._model_text() + ('' if ok else (' — ' + err[:50])))
            self.model_pill.setObjectName('pillGood' if ok else 'pillBad'); self._restyle(self.model_pill)
            if not ok: self.append_log(time.strftime('%H:%M:%S [模型] 健康检查：') + err)
            return
        if kind == 'game_over':
            msg = (data or {}).get('message', '对局结束')
            self.running = False; self.last_suggestion = None; self.btn_exec.setEnabled(False); self._set_start_button(False); self._style_status('● 对局结束', False)
            self.ai_text = '🏁 ' + msg + '\n\n点击“启动 AI 桥”可在下一局继续。'
            self.ai_view.setPlainText(self.ai_text); self.say_lbl.setText('对局结束')
            self.append_log(time.strftime('%H:%M:%S [对局结束] ') + msg)
            return
        if kind == 'paused':
            self.running = False; self._set_start_button(False); self._style_status('● 已自动暂停', False); return

    def show_suggestion(self, data):
        st = data.get('state') or {}; act = data.get('action') or {}; name = act.get('action')
        if name == 'play_card':
            hand = st.get('hand') or []; nm = hand[0].get('name') if hand else '卡牌'
            text = f'🃏 建议：打出「{nm}」 → 第 {int(act.get("target", 0))+1} 只杯'
        elif name == 'choose_glass': text = f'🥃 建议：选择第 {int(act.get("cup", 0))+1} 只酒杯'
        elif name == 'lock': text = '🍾 建议：锁定这三瓶（就是它了）'
        elif name == 'reroll': text = '🔄 建议：更改酒单'
        elif name == 'end_cards': text = '⚔ 建议：不出牌，点「对决」'
        elif name == 'accept_rule': text = '📜 建议：接受这条规则'
        else: text = '… 等待 / 暂无建议'
        say = str(act.get('say') or ''); reason = str(act.get('reason') or '')
        lines = [text]
        if say: lines += ['', '“' + say + '”']
        if reason: lines += ['', '理由：' + reason]
        if act.get('_fallback'): lines += ['', '（模型未通过校验，本条为本地安全保底策略）']
        self.ai_text = '\n'.join(lines); self.ai_view.setPlainText(self.ai_text); self.say_lbl.setText('AI 建议')
        if self.mode == 'human' and self.running and name not in (None, 'wait'):
            self.last_suggestion = act; self.btn_exec.setEnabled(True); self._style_status('● 建议已就绪 · F9 执行', True)
        else:
            self.last_suggestion = None; self.btn_exec.setEnabled(False)
            if self.mode == 'auto': self._style_status('● AI 自动对弈中…', True)
            elif self.mode == 'human': self._style_status('● 等待对局盘面…', False)

    def update_state(self, st: dict):
        if not st or not st.get('ok'): return
        you = st.get('you') or {}; fem = st.get('femme') or {}
        phase_names = {'bottle_draft': '审阅酒单', 'card_play': '出牌阶段', 'glasses': '选择酒杯', 'rule_screen': '梵诡规则', 'choice': '选择', 'unknown': '等待画面'}
        ph = st.get('phase'); phn = phase_names.get(ph, ph or '—')
        tno = (st.get('turn_raw') or 0) + 1
        self.stage.setText('阶段 · ' + phn)
        self.coin_lbl.setText('金币 ' + str(st.get('coins', '—')))
        self.turn_lbl.setText(f'轮 {st.get("round", "—")}  ·  TURN {tno}' + (f'   ·   手牌上限 {st.get("hand_limit")}' if st.get('hand_limit') else ''))
        parts = []
        if ph == 'bottle_draft':
            d = ' / '.join(str(x.get('alcohol')) for x in (st.get('draft') or []))
            parts.append('酒单：' + (d if d else '—'))
        elif st.get('glasses'):
            cups = [((str(g.get('alcohol')) + '度') if g.get('opened') else '？') for g in (st.get('glasses') or [])]
            parts.append('酒杯：' + '  |  '.join(cups))
        hc = st.get('handchoice')
        if hc:
            parts.append(f'选项：{hc.get("left")} / {hc.get("right")}')
        if st.get('rule_name'):
            parts.append('梵诡：' + str(st.get('rule_name')))
        self.meta_lbl.setText('   ·   '.join(parts) if parts else '—')
        yc, ym = int(you.get('alcohol') or 0), max(1, int(you.get('alcoholMax') or 1))
        fc, fm = int(fem.get('alcohol') or 0), max(1, int(fem.get('alcoholMax') or 1))
        self._lab_you.setText(f'{yc} / {ym}'); self._lab_fem.setText(f'{fc} / {fm}')
        self.you_bar.setRange(0, ym); self.you_bar.setValue(min(yc, ym)); self.fem_bar.setRange(0, fm); self.fem_bar.setValue(min(fc, fm))
        hand = st.get('hand') or []
        if hand:
            segs = []
            for c in hand:
                nm = c.get('name', '?'); segs.append(f'{nm} Lv.{c.get("level", 1)}（需醉度{c.get("required", 0)}）')
            self.hand_lbl.setText('手牌：' + '   ·   '.join(segs))
        else:
            self.hand_lbl.setText('手牌：无' if ph in ('bottle_draft', 'card_play', 'glasses') else '手牌：—')

def _pick_font() -> str:
    try:
        fams = set(QFontDatabase.families())
        for f in ('Noto Sans SC', 'HarmonyOS Sans SC', 'Microsoft YaHei UI', 'Microsoft YaHei', 'DengXian'):
            if f in fams: return f
    except Exception:
        pass
    return 'Microsoft YaHei UI'

def main():
    import argparse
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--mode', choices=['human', 'auto'], default=None)
    parser.add_argument('--start', action='store_true')
    args, _ = parser.parse_known_args()
    cfg = load_config()
    if args.mode: cfg.setdefault('ui', {})['default_mode'] = args.mode
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    family = _pick_font()
    app.setFont(QFont(family, 11))
    app.setStyleSheet(STYLE)
    bus = EventBus()
    ctrl = BridgeController(cfg, lambda k, d: bus.event.emit(k, d))
    mode = args.mode or cfg.get('ui', {}).get('default_mode', 'human')
    win = MainWindow(cfg, ctrl, bus, initial_mode=mode)
    win.show(); win.place.apply(); win._apply_topmost()
    if args.start:
        QTimer.singleShot(700, win.toggle_start)
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
