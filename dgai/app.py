"""酒诡 AI 桥 v3.0.4 —— 横版 PCL 风格单窗口控制台。"""
from __future__ import annotations

import copy
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QSize, Qt, QTimer, QUrl, Signal, QObject
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QKeySequence, QPixmap, QShortcut, QTextCursor
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
                               QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QRadioButton, QScrollArea, QSlider, QSpinBox, QSplitter,
                               QStackedWidget, QTextBrowser, QTextEdit, QVBoxLayout, QWidget, QGraphicsOpacityEffect)

from .bridge import load_config, save_config, app_root
from .controller import BridgeController, MODE_LABELS, mode_flags
from .dsl import describe_action
from .overlays import OverlayManager
from .ui_theme import PALETTES, make_qss
from .ui_widgets import HoverCard, SideContextCard, DecorWidget, ModelSidePanel, OnboardingDialog, fmt_tokens
from .memory import MemoryStore
from . import deepseek as ds
from . import installer
from .vision import ModelClient

APP_TITLE = '酒诡 AI 桥'
APP_VERSION = 'v3.0.4'
GITHUB_URL = 'https://github.com/ChenyangLT/DrunkenGoddess-AI-Bridge'

MODE_TITLES = {
    'human': '人机参谋 · 我来操作',
    'auto': '玩家 AI 代打 · 对手为内置梵',
    'goddess': '本地女神 AI 接管 · 我打本地梵',
    'ai_vs_ai': '本地 AI 对 AI · 双侧接管',
    'peek': '纯透视 · 不启用 AI',
}
MODE_DESCS = {
    'human': '你亲自操作游戏，玩家侧 AI 只读盘给建议；需要时按 F9 让 AI 代执行当前这一手。',
    'auto': '玩家侧 AI 自动锁瓶、出牌、选杯、接受规则，对手仍是内置女神；剧情与对话仍由你推进。',
    'goddess': '你操作玩家侧，本地女神 AI 接管内置女神的选杯与策略；公平模式只看你能看到的信息。',
    'ai_vs_ai': '玩家侧和女神侧都由本地 AI 接管，两个悬浮窗分别贴在游戏窗口左右下角；剧情与对话由你推进。',
    'peek': '只读取并显示杯中真实酒精度，不调用任何模型、不自动操作、不走 AI 建议；正常游戏玩法由你自己来。',
}
NAV = [
    ('play', '对弈', '对弈控制台'),
    ('models', '模型与计费', '模型与计费'),
    ('memory', '记忆', '跨对局记忆'),
    ('overlays', '悬浮窗与公平', '悬浮窗与公平性'),
    ('settings', '设置', '接管与界面设置'),
    ('guide', '教程与帮助', '使用教程'),
]


def _pick_font() -> str:
    fams = set(QFontDatabase.families())
    for name in ('Noto Sans SC', 'Noto Sans CJK SC', 'Microsoft YaHei UI', 'Microsoft YaHei', 'Segoe UI'):
        if name in fams:
            return name
    return 'Microsoft YaHei'


def _save_json_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def _cup_tile(text: str, revealed: bool, peek: bool = False, is_target: bool = False) -> QLabel:
    lab = QLabel(text)
    lab.setAlignment(Qt.AlignCenter)
    lab.setFixedSize(72, 58)
    lab.setProperty('revealed', 'true' if revealed else 'false')
    lab.setProperty('peek', 'true' if peek else 'false')
    lab.setProperty('target', 'true' if is_target else 'false')
    lab.style().unpolish(lab); lab.style().polish(lab)
    return lab


class EventBus(QObject):
    event = Signal(str, object)

    def emit(self, kind, data):
        self.event.emit(kind, data)


class MainWindow(QMainWindow):
    def __init__(self, cfg, ctrl: BridgeController, bus: EventBus, initial_mode: str | None = None, no_wizard: bool = False):
        super().__init__()
        self.cfg = cfg
        self.ctrl = ctrl
        self.bus = bus
        self.font_family = _pick_font()
        self.mode = initial_mode or (cfg.get('ui') or {}).get('default_mode', 'human')
        if self.mode not in MODE_TITLES:
            self.mode = 'human'
        self.theme = (cfg.get('ui') or {}).get('theme', 'light')
        self.pal = PALETTES.get(self.theme, PALETTES['light'])
        self._loading = True
        self._suppress_ui = True
        self._no_wizard = no_wizard
        self._ai_tab = 'player'
        self._suggestions = {}
        self._suggestion_actions = {}
        self._thinking = {'player': False, 'goddess': False}
        self._ctx = {'player': {}, 'goddess': {}}
        self._state = {}
        self._log_items = []
        self._log_level = (cfg.get('logs') or {}).get('level', 'normal')
        self._last_ds_query = 0.0
        self._pending_confirm = False
        self.setWindowTitle(APP_TITLE + ' · 对弈控制台')
        self.setWindowIcon(QIcon(str(app_root() / 'docs' / 'app_icon.ico')))
        self.setMinimumSize(1020, 680)
        self._build_ui()
        self.bus.event.connect(self._on_event)
        self.overlay_mgr = OverlayManager(self.cfg, persist_cb=self._save_config)
        self._apply_theme(self.theme, initial=True)
        self._select_mode(self.mode, manual=False)
        self._load_all()
        self._setup_shortcuts()
        self._sync_start_ui()
        self._loading = False
        self._suppress_ui = False
        self._ds_timer = QTimer(self); self._ds_timer.timeout.connect(self._tick_deepseek); self._ds_timer.start(1000)
        self._tick_deepseek()
        self._mem_timer = QTimer(self); self._mem_timer.timeout.connect(self._tick_memory); self._mem_timer.start(1000)
        QTimer.singleShot(0, self._place_window)
        QTimer.singleShot(30, self._apply_topmost)
        if not (self.cfg.get('ui') or {}).get('guide_seen', False) and not no_wizard:
            QTimer.singleShot(350, self._show_wizard)

    # ---------- UI skeleton ----------
    def _build_ui(self):
        root = QWidget(); root.setObjectName('root'); self.setCentralWidget(root)
        outer = QHBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        # sidebar
        side = QFrame(); side.setObjectName('sidebar'); side.setFixedWidth(204)
        sl = QVBoxLayout(side); sl.setContentsMargins(14, 16, 14, 12); sl.setSpacing(8)
        brand = QHBoxLayout(); brand.setSpacing(10)
        logo = QLabel('酒'); logo.setObjectName('logoBadge'); logo.setFixedSize(42, 42); logo.setAlignment(Qt.AlignCenter)
        bv = QVBoxLayout(); bv.setSpacing(0)
        bn = QLabel(APP_TITLE); bn.setObjectName('brandName'); bs = QLabel('DGAIBridge'); bs.setObjectName('brandSub')
        bv.addWidget(bn); bv.addWidget(bs); brand.addWidget(logo); brand.addLayout(bv); brand.addStretch(1)
        sl.addLayout(brand); sl.addSpacing(10)
        sec = QLabel('导航'); sec.setObjectName('navSection'); sl.addWidget(sec)
        self.nav_group = QButtonGroup(self); self.nav_group.setExclusive(True)
        self.nav_btns = {}
        for key, label, _ in NAV:
            b = QPushButton(label); b.setObjectName('navBtn'); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(36); b.clicked.connect(lambda checked=False, k=key: self._go(k))
            self.nav_group.addButton(b); self.nav_btns[key] = b; sl.addWidget(b)
        sl.addStretch(1)
        if (self.cfg.get('ui') or {}).get('gif_enabled', True):
            gif = app_root() / 'assets' / 'decor.png'
            if gif.exists():
                dec = DecorWidget(str(gif)); dec.setToolTip('点一下小女仆'); sl.addWidget(dec)
        hint = QLabel('内部直读 · 不模拟键鼠'); hint.setObjectName('meta'); hint.setAlignment(Qt.AlignCenter); sl.addWidget(hint)
        outer.addWidget(side)
        # content column
        right = QWidget(); right.setObjectName('content'); rl = QVBoxLayout(right); rl.setContentsMargins(22, 14, 18, 12); rl.setSpacing(10)
        top = QFrame(); top.setObjectName('topbar'); tl = QVBoxLayout(top); tl.setContentsMargins(0, 0, 0, 6); tl.setSpacing(8)
        row = QHBoxLayout(); row.setSpacing(10)
        tv = QVBoxLayout(); tv.setSpacing(0)
        self.page_title = QLabel('对弈控制台'); self.page_title.setObjectName('pageTitle')
        self.page_sub = QLabel('内部直读 · 不模拟键鼠'); self.page_sub.setObjectName('pageSub')
        tv.addWidget(self.page_title); tv.addWidget(self.page_sub); row.addLayout(tv); row.addStretch(1)
        self.pill_bridge = QLabel('● 等待启动'); self.pill_bridge.setObjectName('pill')
        self.pill_mode = QLabel('● 未启动'); self.pill_mode.setObjectName('pill')
        self.start_btn = QPushButton('▶ 启动 AI 桥 (F8)'); self.start_btn.setObjectName('primary'); self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setMinimumHeight(34); self.start_btn.clicked.connect(self._toggle_start)
        row.addWidget(self.pill_bridge); row.addWidget(self.pill_mode); row.addWidget(self.start_btn); tl.addLayout(row)
        mrow = QHBoxLayout(); mrow.setSpacing(8)
        ml = QLabel('对弈模式'); ml.setObjectName('meta'); mrow.addWidget(ml)
        self.mode_group = QButtonGroup(self); self.mode_group.setExclusive(True); self.mode_btns = {}
        for m in ('human', 'auto', 'goddess', 'ai_vs_ai', 'peek'):
            b = QPushButton(MODE_TITLES[m].split(' · ')[0]); b.setObjectName('modeBtn'); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(32); b.setToolTip(MODE_DESCS[m]); b.clicked.connect(lambda checked=False, mm=m: self._select_mode(mm, manual=True))
            self.mode_group.addButton(b); self.mode_btns[m] = b; mrow.addWidget(b)
        mrow.addStretch(1)
        self.skip_btn = QPushButton('跳过演出'); self.skip_btn.setObjectName('ghost'); self.skip_btn.setToolTip('接管时主动跳过当前动画/过场（无自动化时不生效）'); self.skip_btn.clicked.connect(self._skip_now)
        self.analyze_btn = QPushButton('立即分析'); self.analyze_btn.setObjectName('ghost'); self.analyze_btn.setToolTip('F10：立即读盘并让玩家侧 AI 重新规划'); self.analyze_btn.clicked.connect(self._analyze_now)
        self.exec_btn = QPushButton('执行建议'); self.exec_btn.setObjectName('ghost'); self.exec_btn.setToolTip('F9：让 AI 代执行当前建议（人机参谋模式）'); self.exec_btn.clicked.connect(self._exec_now)
        tl.addLayout(mrow)
        self.mode_desc = QLabel(MODE_DESCS[self.mode]); self.mode_desc.setObjectName('meta'); self.mode_desc.setWordWrap(True)
        trow = QHBoxLayout(); trow.setSpacing(8); trow.addWidget(self.mode_desc, 1)
        for b in (self.skip_btn, self.analyze_btn, self.exec_btn): trow.addWidget(b)
        tl.addLayout(trow)
        rl.addWidget(top)
        self.stack = QStackedWidget(); rl.addWidget(self.stack, 1)
        self.pages = {}
        self.page_widgets = {}
        for key, label, title in NAV:
            w, box = self._scroll_page()
            self.pages[key] = box
            self.page_widgets[key] = w
            self.stack.addWidget(w)
        self._build_dashboard(self.pages['play'])
        self._build_models(self.pages['models'])
        self._build_memory(self.pages['memory'])
        self._build_overlays(self.pages['overlays'])
        self._build_settings(self.pages['settings'])
        self._build_guide(self.pages['guide'])
        for box in self.pages.values():
            box.addStretch(1)
        outer.addWidget(right, 1)
        self._go('play')

    def _scroll_page(self):
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.setFrameShape(QFrame.NoFrame); sc.setObjectName('pageScroll')
        boxw = QWidget(); boxw.setObjectName('page'); box = QVBoxLayout(boxw); box.setContentsMargins(0, 2, 8, 8); box.setSpacing(12)
        sc.setWidget(boxw); return sc, box

    def _section_title(self, title: str, hint: str = ''):
        row = QHBoxLayout(); row.setSpacing(8)
        lab = QLabel(title); lab.setObjectName('sectionTitle'); row.addWidget(lab)
        if hint:
            h = QLabel(hint); h.setObjectName('meta'); h.setWordWrap(True); row.addWidget(h, 1)
        else: row.addStretch(1)
        return row

    # ---------- dashboard ----------
    def _build_dashboard(self, box: QVBoxLayout):
        cr = QHBoxLayout(); cr.setSpacing(12)
        self.ctx_cards = {'player': SideContextCard('player'), 'goddess': SideContextCard('goddess')}
        for s in ('player', 'goddess'):
            self.ctx_cards[s].setMinimumHeight(140); cr.addWidget(self.ctx_cards[s], 1)
        box.addLayout(cr)
        card = HoverCard(); v = QVBoxLayout(card); v.setContentsMargins(16, 12, 16, 14); v.setSpacing(8)
        top = QHBoxLayout()
        self.stage_lbl = QLabel('阶段 · 等待游戏桥'); self.stage_lbl.setObjectName('stage')
        self.rule_lbl = QLabel(''); self.rule_lbl.setObjectName('meta')
        self.coin_lbl = QLabel('金币 —'); self.coin_lbl.setObjectName('coin')
        top.addWidget(self.stage_lbl); top.addWidget(self.rule_lbl, 1); top.addWidget(self.coin_lbl); v.addLayout(top)
        self.turn_lbl = QLabel('等待对局…'); self.turn_lbl.setObjectName('turn'); v.addWidget(self.turn_lbl)
        sc = QHBoxLayout(); sc.setSpacing(18)
        ycol = QVBoxLayout(); yl = QHBoxLayout(); yn = QLabel('你 YOU'); yn.setObjectName('scoreName'); self.you_score = QLabel('— / —'); self.you_score.setObjectName('youScore'); yl.addWidget(yn); yl.addStretch(1); yl.addWidget(self.you_score); ycol.addLayout(yl)
        self.you_bar = QProgressBar(); self.you_bar.setObjectName('youBar'); self.you_bar.setTextVisible(False); self.you_bar.setRange(0, 1); self.you_bar.setValue(0); ycol.addWidget(self.you_bar)
        fcol = QVBoxLayout(); fl = QHBoxLayout(); fn = QLabel('梵 FEMME'); fn.setObjectName('scoreName'); self.fem_score = QLabel('— / —'); self.fem_score.setObjectName('femScore'); fl.addWidget(fn); fl.addStretch(1); fl.addWidget(self.fem_score); fcol.addLayout(fl)
        self.fem_bar = QProgressBar(); self.fem_bar.setObjectName('femBar'); self.fem_bar.setTextVisible(False); self.fem_bar.setRange(0, 1); self.fem_bar.setValue(0); fcol.addWidget(self.fem_bar)
        sc.addLayout(ycol, 1); sc.addLayout(fcol, 1); v.addLayout(sc)
        cups_row = QHBoxLayout(); cups_row.setSpacing(8); cl = QLabel('酒杯'); cl.setObjectName('scoreName'); cups_row.addWidget(cl)
        self.cups_host = QWidget(); self.cups_row = QHBoxLayout(self.cups_host); self.cups_row.setContentsMargins(4, 0, 0, 0); self.cups_row.setSpacing(8); cups_row.addWidget(self.cups_host); cups_row.addStretch(1); v.addLayout(cups_row)
        self.banner = QLabel(''); self.banner.setObjectName('bannerWarn'); self.banner.setWordWrap(True); self.banner.hide(); v.addWidget(self.banner)
        self.meta_lbl = QLabel(''); self.meta_lbl.setObjectName('meta'); self.meta_lbl.setWordWrap(True); v.addWidget(self.meta_lbl)
        self.hand_lbl = QLabel('手牌：—'); self.hand_lbl.setObjectName('handLabel'); self.hand_lbl.setTextFormat(Qt.RichText); self.hand_lbl.setWordWrap(True); v.addWidget(self.hand_lbl)
        box.addWidget(card)
        # AI output
        ac = HoverCard(); av = QVBoxLayout(ac); av.setContentsMargins(16, 10, 16, 12); av.setSpacing(8)
        ahead = QHBoxLayout(); ahead.setSpacing(8); at = QLabel('AI 输出'); at.setObjectName('sectionTitle'); ah = QLabel('决策 · 理由'); ah.setObjectName('meta'); ahead.addWidget(at); ahead.addWidget(ah); ahead.addStretch(1)
        self.ai_tab_group = QButtonGroup(self); self.ai_tab_group.setExclusive(True); self.ai_tabs = {}
        for s, nm in (('player', '玩家侧 AI'), ('goddess', '女神侧 AI')):
            b = QPushButton(nm); b.setObjectName('chipBtn'); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(26); b.clicked.connect(lambda checked=False, side=s: self._select_ai_tab(side, manual=True))
            self.ai_tab_group.addButton(b); self.ai_tabs[s] = b; ahead.addWidget(b)
        av.addLayout(ahead)
        self.ai_view = QTextEdit(); self.ai_view.setObjectName('aiView'); self.ai_view.setReadOnly(True); self.ai_view.setMinimumHeight(136); self.ai_view.setMaximumHeight(230)
        self.ai_view.setHtml('<span class="muted">启动后，AI 的建议、指令与理由会显示在这里。</span>')
        av.addWidget(self.ai_view); box.addWidget(ac)
        # log
        lc = HoverCard(); lv = QVBoxLayout(lc); lv.setContentsMargins(16, 10, 16, 12); lv.setSpacing(8)
        lhead = QHBoxLayout(); lt = QLabel('运行日志'); lt.setObjectName('sectionTitle'); lh = QLabel('精简日志可切换'); lh.setObjectName('meta'); lhead.addWidget(lt); lhead.addWidget(lh); lhead.addStretch(1)
        self.log_group = QButtonGroup(self); self.log_group.setExclusive(True); self.log_btns = {}
        for key, label in (('concise', '精简'), ('normal', '标准'), ('debug', '调试')):
            b = QPushButton(label); b.setObjectName('chipBtn'); b.setCheckable(True); b.clicked.connect(lambda checked=False, k=key: self._set_log_level(k))
            self.log_group.addButton(b); self.log_btns[key] = b; lhead.addWidget(b)
        self.log_clear_btn = QPushButton('清空'); self.log_clear_btn.setObjectName('micro'); self.log_clear_btn.clicked.connect(self._clear_logs); lhead.addWidget(self.log_clear_btn)
        self.log_export_btn = QPushButton('导出'); self.log_export_btn.setObjectName('micro'); self.log_export_btn.clicked.connect(self._export_logs); lhead.addWidget(self.log_export_btn)
        lv.addLayout(lhead)
        self.log_view = QPlainTextEdit(); self.log_view.setObjectName('logView'); self.log_view.setReadOnly(True); self.log_view.setMinimumHeight(86); self.log_view.setMaximumHeight(150)
        lv.addWidget(self.log_view); box.addWidget(lc)
        foot = QLabel('F8 启停 · F10 立即分析 · F9 代执行（人机参谋） · 内部读取，不向游戏发送前台键鼠事件'); foot.setObjectName('meta'); foot.setWordWrap(True); box.addWidget(foot)

    # ---------- models ----------
    def _build_models(self, box: QVBoxLayout):
        box.addLayout(self._section_title('模型配置', '两个 AI 可以各用各的模型；女神侧留空时会自动沿用玩家侧。模型列表会同步到上下文条。'))
        row = QHBoxLayout(); row.setSpacing(12)
        self.model_panels = {
            'player': ModelSidePanel('player', dict(self.cfg.get('ai') or {})),
            'goddess': ModelSidePanel('goddess', dict(self.cfg.get('ai_goddess') or {}), goddess_mode=True),
        }
        for s in ('player', 'goddess'):
            self.model_panels[s].setMinimumWidth(360); row.addWidget(self.model_panels[s], 1)
        box.addLayout(row)
        srow = QHBoxLayout(); self.models_status = QLabel(''); self.models_status.setObjectName('meta'); srow.addWidget(self.models_status, 1)
        self.ollama_btn = QPushButton('启动本地模型'); self.ollama_btn.setObjectName('ghost'); self.ollama_btn.clicked.connect(self._launch_ollama); srow.addWidget(self.ollama_btn)
        self.models_save_btn = QPushButton('保存模型设置并应用'); self.models_save_btn.setObjectName('primary'); self.models_save_btn.clicked.connect(self._save_models); srow.addWidget(self.models_save_btn)
        box.addLayout(srow)
        # DeepSeek card
        dc = HoverCard(); dv = QVBoxLayout(dc); dv.setContentsMargins(16, 12, 16, 14); dv.setSpacing(10)
        dh = QHBoxLayout(); dt = QLabel('DeepSeek 余额与峰谷时段'); dt.setObjectName('sectionTitle'); dh.addWidget(dt); dh.addStretch(1)
        self.ds_badge = QLabel('仅 DeepSeek 模型生效'); self.ds_badge.setObjectName('pill'); dh.addWidget(self.ds_badge); dv.addLayout(dh)
        info = QHBoxLayout(); info.setSpacing(22)
        iv = QVBoxLayout(); self.ds_peak_label = QLabel('—'); self.ds_peak_label.setObjectName('ctxBig'); self.ds_countdown = QLabel(''); self.ds_countdown.setObjectName('ctxSub'); iv.addWidget(self.ds_peak_label); iv.addWidget(self.ds_countdown); info.addLayout(iv)
        iv2 = QVBoxLayout(); self.ds_balance = QLabel('余额：未查询'); self.ds_balance.setObjectName('ctxStat'); self.ds_balance.setWordWrap(True); iv2.addWidget(self.ds_balance); info.addLayout(iv2, 1); dv.addLayout(info)
        ctl = QHBoxLayout(); ctl.setSpacing(10)
        ctl.addWidget(self._meta_label('高峰时策略'))
        self.ds_policy = QComboBox(); self.ds_policy.addItem('只展示，不暂停', 'display'); self.ds_policy.addItem('高峰自动暂停，闲时自动继续', 'auto'); self.ds_policy.addItem('高峰时弹窗询问我', 'confirm'); ctl.addWidget(self.ds_policy)
        self.ds_auto_balance = QCheckBox('自动查询余额'); ctl.addWidget(self.ds_auto_balance)
        self.ds_show_balance = QCheckBox('显示余额'); ctl.addWidget(self.ds_show_balance)
        ctl.addStretch(1)
        self.ds_query_btn = QPushButton('查询余额'); self.ds_query_btn.setObjectName('ghost'); self.ds_query_btn.clicked.connect(lambda: self._query_balance(force=True)); ctl.addWidget(self.ds_query_btn); dv.addLayout(ctl)
        rr = QHBoxLayout(); rr.setSpacing(6); rr.addWidget(self._meta_label('工作日'))
        self.ds_week = []
        for i, nm in enumerate(('一', '二', '三', '四', '五', '六', '日')):
            cb = QCheckBox(nm); cb.setToolTip(f'周{nm}是否按高峰时段计费'); self.ds_week.append(cb); rr.addWidget(cb)
        rr.addSpacing(10); rr.addWidget(self._meta_label('高峰时段')); self.ds_windows = QLineEdit(); self.ds_windows.setPlaceholderText('09:00-12:00,14:00-18:00'); self.ds_windows.setMinimumWidth(180); rr.addWidget(self.ds_windows)
        dv.addLayout(rr)
        hr = QHBoxLayout(); hr.setSpacing(6); hr.addWidget(self._meta_label('节假日'))
        self.ds_holidays = QLineEdit(); self.ds_holidays.setPlaceholderText('2026-01-01,2026-02-17 （逗号分隔，留空=无）'); hr.addWidget(self.ds_holidays, 1)
        self.ds_save_rules = QPushButton('更新规则'); self.ds_save_rules.setObjectName('ghost'); self.ds_save_rules.clicked.connect(self._save_ds_rules); hr.addWidget(self.ds_save_rules); dv.addLayout(hr)
        dnote = QLabel('余额查询会把 API Key 直接发送到 DeepSeek 官方接口（本地保存，不上传第三方）；模型返回的用量字段不完整时会标“估算”。'); dnote.setObjectName('meta'); dnote.setWordWrap(True); dv.addWidget(dnote)
        box.addWidget(dc)
        self.ds_policy.currentIndexChanged.connect(self._ds_policy_changed)
        self.ds_auto_balance.toggled.connect(self._ds_misc_changed); self.ds_show_balance.toggled.connect(self._ds_misc_changed)

    def _meta_label(self, text):
        l = QLabel(text); l.setObjectName('meta'); return l

    # ---------- memory ----------
    def _build_memory(self, box: QVBoxLayout):
        box.addLayout(self._section_title('跨对局记忆', 'AI 会记住你固定的偏好和最近战绩；未固定的旧事实会自动压缩。'))
        mc = HoverCard(); mv = QVBoxLayout(mc); mv.setContentsMargins(16, 12, 16, 14); mv.setSpacing(8)
        top = QHBoxLayout(); top.addWidget(QLabel('摘要')); top.addStretch(1)
        self.mem_auto = QCheckBox('自动压缩旧事实'); top.addWidget(self.mem_auto)
        self.mem_save_summary = QPushButton('保存摘要'); self.mem_save_summary.setObjectName('ghost'); self.mem_save_summary.clicked.connect(self._mem_save_summary); top.addWidget(self.mem_save_summary); mv.addLayout(top)
        self.mem_summary = QTextEdit(); self.mem_summary.setObjectName('edit'); self.mem_summary.setFixedHeight(78); mv.addWidget(self.mem_summary)
        box.addWidget(mc)
        fc = HoverCard(); fv = QVBoxLayout(fc); fv.setContentsMargins(16, 12, 16, 14); fv.setSpacing(8)
        fh = QHBoxLayout(); fh.addWidget(QLabel('记忆条目')); fh.addStretch(1)
        for label, fn in (('压缩', self._mem_compress), ('清空未固定', self._mem_clear_unpinned), ('全部清空', self._mem_clear_all), ('刷新', self._refresh_memory)):
            b = QPushButton(label); b.setObjectName('ghost'); b.clicked.connect(fn); fh.addWidget(b)
        fv.addLayout(fh)
        self.mem_list = QListWidget(); self.mem_list.setMinimumHeight(150); self.mem_list.setObjectName('memList'); fv.addWidget(self.mem_list)
        addrow = QHBoxLayout(); self.mem_input = QLineEdit(); self.mem_input.setPlaceholderText('添加一条记忆，例如：我讨厌在 14/15 时冒险喝未知杯'); addrow.addWidget(self.mem_input, 1)
        self.mem_pin = QCheckBox('固定'); addrow.addWidget(self.mem_pin); self.mem_add_btn = QPushButton('添加'); self.mem_add_btn.setObjectName('primary'); self.mem_add_btn.clicked.connect(self._mem_add); addrow.addWidget(self.mem_add_btn); fv.addLayout(addrow)
        arow = QHBoxLayout(); self.mem_toggle_pin = QPushButton('固定/取消固定'); self.mem_toggle_pin.setObjectName('ghost'); self.mem_toggle_pin.clicked.connect(self._mem_toggle_pin); self.mem_del_btn = QPushButton('删除选中'); self.mem_del_btn.setObjectName('ghost'); self.mem_del_btn.clicked.connect(self._mem_delete); arow.addWidget(self.mem_toggle_pin); arow.addWidget(self.mem_del_btn); arow.addStretch(1); self.mem_status = QLabel(''); self.mem_status.setObjectName('meta'); arow.addWidget(self.mem_status); fv.addLayout(arow)
        self.mem_games = QLabel(''); self.mem_games.setObjectName('meta'); self.mem_games.setWordWrap(True); fv.addWidget(self.mem_games)
        box.addWidget(fc)

    # ---------- overlays & fairness ----------
    def _build_overlays(self, box: QVBoxLayout):
        box.addLayout(self._section_title('悬浮窗', '游戏中显示 AI 的当前思考、建议与最近事件；设为“鼠标穿透”后不会挡住选杯。'))
        row = QHBoxLayout(); row.setSpacing(12); self.ov_panels = {}
        for s in ('player', 'goddess'):
            card = HoverCard(); v = QVBoxLayout(card); v.setContentsMargins(16, 12, 16, 14); v.setSpacing(8)
            t = QLabel(('玩家侧 AI（左下）' if s == 'player' else '女神侧 AI（右下）')); t.setObjectName('sectionTitle'); v.addWidget(t)
            en = QCheckBox('启用悬浮窗'); v.addWidget(en)
            ck = QComboBox(); ck.addItem('鼠标穿透（推荐）', False); ck.addItem('可点击（滚动/复制/折叠）', True); v.addWidget(ck)
            pr = QComboBox(); pr.addItem('左下角', 'left_bottom'); pr.addItem('右下角', 'right_bottom'); pr.addItem('左上角', 'left_top'); pr.addItem('右上角', 'right_top'); pr.addItem('自定义位置', 'custom'); v.addWidget(pr)
            op = QSlider(Qt.Horizontal); op.setRange(35, 100); op.setValue(92); v.addWidget(op)
            rst = QPushButton('重置位置/透明度'); rst.setObjectName('ghost'); v.addWidget(rst)
            self.ov_panels[s] = {'enabled': en, 'clickable': ck, 'pos': pr, 'opacity': op, 'reset': rst, 'card': card}
            en.toggled.connect(lambda checked=False, side=s: self._overlay_panel_changed(side))
            ck.currentIndexChanged.connect(lambda i=0, side=s: self._overlay_panel_changed(side))
            pr.currentIndexChanged.connect(lambda i=0, side=s: self._overlay_panel_changed(side))
            op.valueChanged.connect(lambda val=0, side=s: self._overlay_panel_changed(side))
            rst.clicked.connect(lambda checked=False, side=s: self._overlay_reset(side))
            row.addWidget(card, 1)
        box.addLayout(row)
        fc = HoverCard(); fv = QVBoxLayout(fc); fv.setContentsMargins(16, 12, 16, 14); fv.setSpacing(8)
        fv.addLayout(self._section_title('信息与公平性', '默认双方公平：只使用玩家在游戏里能看到的信息。'))
        self.f_show_player = QCheckBox('在控制台里显示杯中真实酒精度（只给你看）')
        self.f_peek_player = QCheckBox('允许玩家侧 AI 看穿未知杯（非公平 · 会标记）')
        self.f_peek_goddess = QCheckBox('允许女神侧 AI 看穿未知杯（非公平 · 会标记）')
        for w in (self.f_show_player, self.f_peek_player, self.f_peek_goddess): fv.addWidget(w)
        self.fair_warn = QLabel('提示：开启任意一侧“透视”后，该侧 AI 会看到未揭示杯的真实酒度，悬浮窗与控制台会显示“非公平”标记。'); self.fair_warn.setObjectName('meta'); self.fair_warn.setWordWrap(True); fv.addWidget(self.fair_warn)
        self.f_show_player.toggled.connect(self._fairness_changed); self.f_peek_player.toggled.connect(self._fairness_changed); self.f_peek_goddess.toggled.connect(self._fairness_changed)
        box.addWidget(fc)

    # ---------- settings ----------
    def _build_settings(self, box: QVBoxLayout):
        tc = HoverCard(); tv = QVBoxLayout(tc); tv.setContentsMargins(16, 12, 16, 14); tv.setSpacing(8)
        tv.addLayout(self._section_title('完全接管范围', '无论选哪个，AI 都没法替你“选剧情/探索分支”除非你开启全剧情接管。'))
        self.scope_group = QButtonGroup(self); self.scope_group.setExclusive(True); self.scope_btns = {}
        for key, label in (('battle_only_anim', '战斗全自动 + 跳过战斗动画；剧情/对话由我推进'), ('battle_story', '战斗全自动 + 自动跳过剧情选项/过场动画与对话'), ('full', '全托管：连剧情选项、探索路线都交给 AI')):
            rb = QRadioButton(label); rb.setObjectName('radio'); self.scope_group.addButton(rb); self.scope_btns[key] = rb; tv.addWidget(rb)
            rb.toggled.connect(self._control_changed)
        box.addWidget(tc)
        sc = HoverCard(); sv = QVBoxLayout(sc); sv.setContentsMargins(16, 12, 16, 14); sv.setSpacing(8)
        sv.addLayout(self._section_title('演出与跳过', '默认跳过所有非必要动画；随时可以切回完整演出。'))
        self.auto_skip = QCheckBox('跳过战斗动画与过场（锁瓶/出牌/选杯加速）'); self.full_show = QCheckBox('完整演出（关闭所有跳过）')
        sv.addWidget(self.auto_skip); sv.addWidget(self.full_show)
        self.auto_skip.toggled.connect(self._control_changed); self.full_show.toggled.connect(self._control_changed)
        box.addWidget(sc)
        uc = HoverCard(); uv = QVBoxLayout(uc); uv.setContentsMargins(16, 12, 16, 14); uv.setSpacing(8)
        uv.addLayout(self._section_title('界面'))
        r1 = QHBoxLayout(); r1.addWidget(self._meta_label('主题')); self.theme_combo = QComboBox(); self.theme_combo.addItem('亮色 · 天空蓝白', 'light'); self.theme_combo.addItem('暗色 · 夜蓝', 'dark'); r1.addWidget(self.theme_combo)
        self.topmost_cb = QCheckBox('窗口置顶'); r1.addWidget(self.topmost_cb); r1.addStretch(1); self.wizard_btn = QPushButton('重新显示首次向导'); self.wizard_btn.setObjectName('ghost'); self.wizard_btn.clicked.connect(self._show_wizard); r1.addWidget(self.wizard_btn); uv.addLayout(r1)
        box.addWidget(uc)
        gc = HoverCard(); gv = QVBoxLayout(gc); gv.setContentsMargins(16, 12, 16, 14); gv.setSpacing(8)
        gv.addLayout(self._section_title('游戏与桥'))
        r2 = QHBoxLayout(); self.game_status = QLabel(''); self.game_status.setObjectName('meta'); r2.addWidget(self.game_status, 1)
        self.reload_bridge_btn = QPushButton('重载游戏桥'); self.reload_bridge_btn.setObjectName('ghost'); self.reload_bridge_btn.clicked.connect(self._reload_bridge); r2.addWidget(self.reload_bridge_btn)
        self.launch_game_btn = QPushButton('启动游戏'); self.launch_game_btn.setObjectName('ghost'); self.launch_game_btn.clicked.connect(self._launch_game); r2.addWidget(self.launch_game_btn); gv.addLayout(r2)
        box.addWidget(gc)
        mc = HoverCard(); mv = QVBoxLayout(mc); mv.setContentsMargins(16, 12, 16, 14); mv.setSpacing(8)
        mv.addLayout(self._section_title('MCP 服务', '外部 AI 也可以通过 stdio MCP 服务器读取桥状态与发指令。'))
        self.mcp_cmd = QLineEdit('python -m dgai.mcp_server'); self.mcp_cmd.setReadOnly(True); mv.addWidget(self.mcp_cmd)
        r3 = QHBoxLayout(); r3.addStretch(1); self.mcp_copy = QPushButton('复制 MCP 启动命令'); self.mcp_copy.setObjectName('ghost'); self.mcp_copy.clicked.connect(self._copy_mcp); r3.addWidget(self.mcp_copy); mv.addLayout(r3)
        box.addWidget(mc)
        self.theme_combo.currentIndexChanged.connect(self._theme_changed); self.topmost_cb.toggled.connect(self._topmost_changed)

    # ---------- guide ----------
    def _build_guide(self, box: QVBoxLayout):
        gc = HoverCard(); v = QVBoxLayout(gc); v.setContentsMargins(16, 12, 16, 14); v.setSpacing(8)
        v.addLayout(self._section_title('使用教程', '从进入一场对局到完成 AI 自动接管，大约三分钟。'))
        self.guide_view = QTextBrowser(); self.guide_view.setObjectName('guideView'); self.guide_view.setOpenExternalLinks(True); self.guide_view.setMinimumHeight(380); v.addWidget(self.guide_view)
        row = QHBoxLayout(); self.guide_wizard_btn = QPushButton('重新打开向导'); self.guide_wizard_btn.setObjectName('ghost'); self.guide_wizard_btn.clicked.connect(self._show_wizard)
        self.guide_readme_btn = QPushButton('打开 README'); self.guide_readme_btn.setObjectName('ghost'); self.guide_readme_btn.clicked.connect(self._open_readme)
        row.addWidget(self.guide_wizard_btn); row.addWidget(self.guide_readme_btn); row.addStretch(1); v.addLayout(row); box.addWidget(gc)
        self._refresh_guide_html()

    # ---------- load values ----------
    def _load_all(self):
        ui = self.cfg.get('ui') or {}
        self.nav_btns[self._page_from_title()].setChecked(True) if False else None
        self.f_show_player.setChecked(bool((self.cfg.get('fairness') or {}).get('show_player', False)))
        self.f_peek_player.setChecked(bool((self.cfg.get('fairness') or {}).get('peek_player', False)))
        self.f_peek_goddess.setChecked(bool((self.cfg.get('fairness') or {}).get('peek_goddess', False)))
        self.theme_combo.setCurrentIndex(0 if self.theme == 'light' else 1)
        self.topmost_cb.setChecked(bool((self.cfg.get('panel') or {}).get('topmost', True)))
        for s in ('player', 'goddess'):
            ov = (self.cfg.get('overlays') or {}).get(s, {})
            p = self.ov_panels[s]
            p['enabled'].setChecked(bool(ov.get('enabled', s == 'player')))
            p['clickable'].setCurrentIndex(1 if ov.get('clickable') else 0)
            pos = ov.get('pos', 'left_bottom' if s == 'player' else 'right_bottom')
            idx = p['pos'].findData(pos); p['pos'].setCurrentIndex(idx if idx >= 0 else (0 if s == 'player' else 1))
            p['opacity'].setValue(int(round(float(ov.get('opacity', 0.92)) * 100)))
        ctl = self.cfg.get('control') or {}
        sc = ctl.get('takeover_scope', 'battle_only_anim')
        if sc not in self.scope_btns: sc = 'battle_only_anim'
        self.scope_btns[sc].setChecked(True)
        self.auto_skip.setChecked(bool(ctl.get('auto_skip', True))); self.full_show.setChecked(bool(ctl.get('full_show', False)))
        self._load_ds()
        self.mem_auto.setChecked(bool((self.cfg.get('memory') or {}).get('auto_compress', True)))
        self.log_btns.get(self._log_level, self.log_btns['normal']).setChecked(True)
        ls = self.cfg.get('logs') or {}; ls['level'] = self._log_level
        self.models_status.setText('')
        self._refresh_memory()
        self._update_ctx_cards()
        self.game_status.setText('游戏桥：从游戏目录同步 mod 后重启游戏生效')
        self._update_policy_buttons()

    def _page_from_title(self): return 'play'

    def _select_ai_tab(self, side, manual=False):
        if side not in ('player', 'goddess'): return
        self._ai_tab = side
        for s, b in self.ai_tabs.items(): b.setChecked(s == side)
        self._render_ai_view(side)

    def _render_ai_view(self, side=None):
        side = side or self._ai_tab
        txt = self._suggestions.get(side)
        if not txt:
            if self.mode == 'peek':
                txt = '纯透视模式：不调用任何 AI，也不会自动操作；只显示每只杯子的真实酒精度，正常游玩由你自己完成。'
            elif self._thinking.get(side): txt = 'AI 正在读取盘面、规划下一步…'
            else: txt = '启动后，AI 的建议、指令与理由会显示在这里。'
        self.ai_view.setHtml(txt)

    def _select_mode(self, mode, manual=False):
        if mode not in MODE_TITLES: mode = 'human'
        self.mode = mode
        for m, b in self.mode_btns.items(): b.setChecked(m == mode)
        self.mode_desc.setText(MODE_DESCS[mode])
        self.ctrl.set_mode(mode)
        self.pill_mode.setText('● ' + MODE_TITLES[mode].split(' · ')[0])
        self.pill_mode.setProperty('good', 'false'); self.pill_mode.setProperty('accent', 'true'); self._repolish(self.pill_mode)
        self.cfg.setdefault('ui', {})['default_mode'] = mode
        if manual:
            self._log_ui(f'[模式] 已切换 → {MODE_TITLES[mode]}', 'info')
            self._save_config()
        active = getattr(self.ctrl, 'active', False)
        if active and mode != 'peek':
            self.overlay_mgr.set_active_sides(self._active_sides()); self.overlay_mgr.set_peek()
        else:
            self.overlay_mgr.set_active_sides([])
        self._update_ai_tabs_enabled()
        self._update_policy_buttons()
        self._update_ctx_cards()
        self._render_ai_view()
        self._sync_start_ui()
        if self._state:
            self._apply_state(self._state)

    def _active_sides(self):
        return {'human': ['player'], 'auto': ['player'], 'goddess': ['goddess'], 'ai_vs_ai': ['player', 'goddess'], 'peek': []}.get(self.mode, ['player'])

    def _update_ai_tabs_enabled(self):
        # In human/auto mode the goddess tab stays selectable for history, but is marked inactive visually.
        auto_g = self.mode in ('goddess', 'ai_vs_ai')
        if not auto_g and self._ai_tab == 'goddess': self._select_ai_tab('player')
        self.ai_tabs['goddess'].setToolTip('女神侧 AI 仅在“本地女神 AI 接管”或“本地 AI 对 AI”模式下运行')

    def _go(self, key):
        if key not in self.pages: return
        self.stack.setCurrentWidget(self.page_widgets[key])
        for k, b in self.nav_btns.items(): b.setChecked(k == key)
        title = dict((k, t) for k, _, t in NAV).get(key, '对弈控制台')
        self.page_title.setText(title)
        subs = {'play': '内部直读 · 不模拟键鼠', 'models': '玩家侧与女神侧独立配置 · 余额/峰谷', 'memory': '跨对局记住你的偏好与战绩', 'overlays': '跟随游戏窗口 · 可拖动/吸附 · 默认公平', 'settings': '接管范围 · 跳过演出 · 主题与桥', 'guide': '三分钟上手与常见问题'}
        self.page_sub.setText(subs.get(key, ''))
        if key == 'memory': self._refresh_memory()
        if key == 'overlays': self._load_overlay_panels()

    # ---------- theme/topmost/placement ----------
    def _apply_theme(self, theme, initial=False):
        if theme not in PALETTES: theme = 'light'
        self.theme = theme; self.pal = PALETTES[theme]
        app = QApplication.instance()
        if app is not None: app.setStyleSheet(make_qss(self.pal))
        self.cfg.setdefault('ui', {})['theme'] = theme
        if not initial:
            self._refresh_guide_html()
            self._refresh_memory()
            self._update_ctx_cards(); self._update_all_cups() if hasattr(self, '_update_all_cups') else None
    def _theme_changed(self):
        if getattr(self, '_suppress_ui', False): return
        theme = self.theme_combo.currentData() or 'light'
        if theme != self.theme:
            self._apply_theme(theme); self._save_config(); self._log_ui(f'[系统] 主题 → {theme}', 'info')
    def _topmost_changed(self, checked):
        if getattr(self, '_suppress_ui', False): return
        self.cfg.setdefault('panel', {})['topmost'] = bool(checked); self._apply_topmost(); self._save_config()
    def _apply_topmost(self):
        on = bool((self.cfg.get('panel') or {}).get('topmost', True))
        if sys.platform == 'win32':
            try:
                import win32con, win32gui
                hwnd = int(self.winId()); flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
                win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
            except Exception as e:
                self._log_ui(f'[系统] 置顶切换失败：{e}', 'error')
    def _place_window(self):
        app = QApplication.instance(); scr = app.primaryScreen(); target = None
        if app is not None:
            for s in app.screens():
                if s is not scr and s.availableGeometry().width() >= 1000:
                    target = s; break
        if target is None: target = scr
        g = target.availableGeometry(); ui = self.cfg.get('ui') or {}
        w = min(int(ui.get('width', 1180) or 1180), max(1020, g.width() - 36))
        h = min(int(ui.get('height', 760) or 760), max(680, g.height() - 60))
        self.resize(w, h); self.move(g.x() + (g.width() - w) // 2, g.y() + (g.height() - h) // 2)

    # ---------- start/stop & actions ----------
    def _setup_shortcuts(self):
        QShortcut(QKeySequence('F8'), self, activated=self._toggle_start)
        QShortcut(QKeySequence('F10'), self, activated=self._analyze_now)
        QShortcut(QKeySequence('F9'), self, activated=self._exec_now)
    def _sync_start_ui(self):
        active = getattr(self.ctrl, 'active', False)
        if self.mode == 'peek':
            self.start_btn.setText('■ 暂停透视读取 (F8)' if active else '▶ 开始透视读取 (F8)')
        else:
            self.start_btn.setText('■ 暂停 AI 桥 (F8)' if active else '▶ 启动 AI 桥 (F8)')
        if active:
            self._set_pill(self.pill_bridge, '● 游戏桥运行中', 'good')
        self._update_policy_buttons()
    def _set_pill(self, lab, text, kind=''):
        lab.setText(text); lab.setProperty('good', 'true' if kind == 'good' else 'false'); lab.setProperty('warn', 'true' if kind == 'warn' else 'false'); self._repolish(lab)
    def _repolish(self, w):
        w.style().unpolish(w); w.style().polish(w); w.update()
    def _toggle_start(self):
        if getattr(self.ctrl, 'active', False):
            self.ctrl.stop(); self.overlay_mgr.set_active_sides([]); self._log_ui('[系统] 透视读取已暂停' if self.mode == 'peek' else '[系统] AI 桥已暂停', 'info'); self._sync_start_ui(); return
        self.cfg.setdefault('ui', {})['default_mode'] = self.mode
        self.ctrl.set_config(self.cfg); self.ctrl.set_mode(self.mode)
        self.overlay_mgr.apply_config(); self.overlay_mgr.set_active_sides(self._active_sides()); self.overlay_mgr.set_peek()
        self.overlay_mgr.set_model('player', (self.ctrl._ai_cfg('player') if hasattr(self.ctrl, '_ai_cfg') else {}).get('model', '') if False else (self.cfg.get('ai') or {}).get('model', ''))
        self.overlay_mgr.set_model('goddess', (self.cfg.get('ai_goddess') or {}).get('model', '') or (self.cfg.get('ai') or {}).get('model', ''))
        self.ctrl.start(); self._sync_start_ui()
        if self.mode == 'peek':
            self._log_ui('[系统] 纯透视读取已启动：只显示真实酒度，不调用 AI、不会自动操作。', 'info')
        else:
            self._log_ui(f'[系统] AI 桥已启动 · 当前模式：{MODE_TITLES[self.mode]}', 'info')
        for s in ('player', 'goddess'): self._select_ai_tab('player' if s == 'player' else self._ai_tab)
    def _analyze_now(self):
        if self.mode == 'peek':
            self._log_ui('[系统] 纯透视模式不调用 AI；直接看酒杯上的真实度数即可。', 'info'); return
        try: self.ctrl.request_analyze()
        except Exception as e: self._log_ui(f'[错误] {e}', 'error')
        if not getattr(self.ctrl, 'active', False): self._log_ui('[系统] 请先启动 AI 桥再分析', 'info')
    def _exec_now(self):
        if self.mode == 'peek':
            self._log_ui('[系统] 纯透视模式不启用 AI，没有可执行的建议。', 'info'); return
        if not getattr(self.ctrl, 'active', False):
            self._log_ui('[系统] 请先启动 AI 桥再执行建议', 'info'); return
        act = self._suggestion_actions.get('player')
        if not act:
            self._log_ui('[系统] 暂无玩家侧 AI 建议；等“立即分析”给出建议后再执行。', 'info'); return
        try: self.ctrl.request_execute_suggestion(copy.deepcopy(act))
        except Exception as e: self._log_ui(f'[错误] {e}', 'error')
    def _skip_now(self):
        try:
            gb = getattr(self.ctrl, 'bridge', None) or getattr(self.ctrl, 'gb', None)
            if gb is not None:
                if not getattr(self.ctrl, 'active', False): self._log_ui('[系统] 启动 AI 桥后才能跳过当前演出', 'info'); return
                gb.send('skip'); self._log_ui('[内部] 请求跳过当前演出', 'action')
            else: self._log_ui('[系统] 游戏桥尚未就绪', 'info')
        except Exception as e: self._log_ui(f'[错误] 跳过失败：{e}', 'error')
    def _update_policy_buttons(self):
        active = getattr(self.ctrl, 'active', False)
        for b in (self.analyze_btn, self.exec_btn):
            b.setEnabled((active or b is self.analyze_btn) and self.mode != 'peek')
        self.exec_btn.setToolTip('F9：让 AI 代执行当前建议（仅在“人机参谋”模式可用）' if self.mode == 'human' else 'F9：立即让 AI 执行它当前给出的建议')

    # ---------- events ----------
    def _on_event(self, kind, data):
        if kind == 'log_item':
            self._append_log_item(data.get('level', 'info'), data.get('text', '')); return
        if kind == 'state':
            self._state = data or {}; self._apply_state(self._state); return
        if kind == 'context':
            side = data.get('side'); ctx = data.get('ctx') or {}
            if side in self._ctx:
                self._ctx[side] = ctx; self._update_ctx_cards()
                self._sync_overlay_context(side)
            return
        if kind == 'thinking':
            side = data.get('side'); on = bool(data.get('value'))
            if side in self._thinking: self._thinking[side] = on; self.overlay_mgr.set_thinking(side, on)
            if on: self._suggestions.pop(side, None); self._suggestion_actions.pop(side, None); self.ai_view.setHtml('AI 正在读取盘面、规划下一步…')
            elif not self._suggestions.get(side): self._render_ai_view(side)
            return
        if kind == 'ai_clear':
            side = data.get('side'); self._suggestions.pop(side, None); self._suggestion_actions.pop(side, None); self._render_ai_view(side); return
        if kind == 'suggestion':
            side = data.get('side', 'player'); st = data.get('state') or self._state; act = data.get('action') or {}
            self._suggestion_actions[side] = act
            html = self._format_suggestion(st, act)
            self._suggestions[side] = html
            if side == self._ai_tab: self.ai_view.setHtml(html)
            self.overlay_mgr.set_action(side, act, st); self._sync_overlay_context(side)
            return
        if kind == 'game_over':
            self._log_ui('[对局结束] ' + str(data.get('message', '')), 'info')
            self._show_banner(str(data.get('message', '')), 'warn'); return
        if kind == 'paused':
            reason = data.get('reason', '')
            self._log_ui(f'[系统] AI 桥已暂停：{reason}', 'info'); self._sync_start_ui(); self.overlay_mgr.set_active_sides([]); return
        if kind == 'deepseek_confirm':
            self._pending_confirm = True; self._on_tariff_confirm(data or {}); return
        if kind == 'log': return

    def _apply_state(self, st):
        connected = bool(st.get('ok')) and (time.time() - float(st.get('ts') or 0) < 15)
        self._set_pill(self.pill_bridge, '● 游戏桥已连接' if connected else '● 等待对局', 'good' if connected else 'warn')
        if not st or not st.get('ok'):
            self.stage_lbl.setText('阶段 · 等待对局'); self.turn_lbl.setText('启动游戏并进入一场对局'); self.meta_lbl.setText('游戏桥尚未连接。请进入对局后再点“启动 AI 桥”。'); self._clear_cups(); self._show_banner('', ''); return
        phase = st.get('phase') or 'unknown'
        phase_cn = {'bottle_draft':'审阅酒单','card_play':'出牌阶段','glasses':'选择酒杯','rule_screen':'梵诡规则','pause_menu':'暂停菜单','title':'标题画面','choice':'剧情选项','unknown':'等待画面'}.get(phase, phase)
        rnd = st.get('round', '—'); turn = st.get('turn_raw', 0); turn_disp = int(turn) + 1 if isinstance(turn, (int, float)) else '—'
        self.stage_lbl.setText(f'阶段 · {phase_cn}')
        self.coin_lbl.setText(f'金币 {st.get("coins", "—")}')
        self.turn_lbl.setText(f'轮 {rnd} · TURN {turn_disp} · 手牌上限 {st.get("hand_limit", "—")}')
        rule = st.get('rule_name') or ''; self.rule_lbl.setText(('梵诡：' + str(rule)) if rule else '')
        yc = st.get('you') or {}; fc = st.get('femme') or {}
        ym = yc.get('alcoholMax', 0) or 0; ycur = yc.get('alcohol', 0) or 0; fm = fc.get('alcoholMax', 0) or 0; fcur = fc.get('alcohol', 0) or 0
        self.you_score.setText(f'{ycur} / {ym}'); self.fem_score.setText(f'{fcur} / {fm}')
        for bar, cur, mx, busted in ((self.you_bar, ycur, ym, yc.get('busted')), (self.fem_bar, fcur, fm, fc.get('busted'))):
            bar.setRange(0, max(1, int(mx))); bar.setValue(max(0, min(int(cur), int(mx)))); bar.setProperty('danger', 'true' if (busted or (mx and cur >= mx)) else 'false'); self._repolish(bar)
        self._update_cups(st)
        hc = st.get('handchoice')
        if phase == 'rule_screen':
            txt = ''
            if isinstance(hc, dict): txt = f'选项：{hc.get("left", "")} / {hc.get("right", "")}'
            if st.get('rule_desc'): txt += ('（' + str(st.get('rule_desc'))[:120] + '）')
            self.meta_lbl.setText(txt or '规则页：等待 AI 或你选择“接受/更改规则”。')
        elif yc.get('busted') or fc.get('busted'):
            who = []
            if yc.get('busted'): who.append('你（玩家）')
            if fc.get('busted'): who.append('梵（女神）')
            self.meta_lbl.setText('醉倒：' + '、'.join(who))
        else:
            self.meta_lbl.setText('')
        if self.mode == 'peek' and phase not in ('rule_screen',) and not (yc.get('busted') or fc.get('busted')):
            self.meta_lbl.setText('纯透视开启：显示杯中真实度数，不调用 AI，不自动操作。')
        hand = st.get('hand') or []; hc_count = st.get('hand_count', len(hand))
        if hand:
            parts = []
            for i, h in enumerate(hand):
                nm = h.get('name', '?'); lv = h.get('level', 1); req = h.get('required', 0); tg = h.get('targets');
                tgt = {0:'',1:'·目标1杯',2:'·目标2杯'}.get(tg, '') if isinstance(tg, int) else ''
                parts.append(f'<b>{i+1}.</b> {nm} Lv.{lv} <span style="color:#8a94a6">(需醉酒度 {req}{tgt})</span>')
            self.hand_lbl.setText('手牌：' + ' ｜ '.join(parts))
        else:
            self.hand_lbl.setText('手牌：—')
        if st.get('discard_mode') and hc_count and st.get('hand_limit') and hc_count > st.get('hand_limit'):
            self._show_banner(f'超出 {hc_count - st.get("hand_limit")} 张手牌上限：等待 AI 选择弃牌。', 'warn')
        elif not (yc.get('busted') or fc.get('busted')) and phase not in ('rule_screen',):
            self._show_banner('', '')
        self.overlay_mgr.set_data(st)

    def _show_banner(self, text, kind=''):
        if not text: self.banner.hide(); return
        self.banner.setText(text); self.banner.setProperty('kind', kind or 'warn'); self._repolish(self.banner); self.banner.show()

    def _clear_cups(self):
        while self.cups_row.count():
            it = self.cups_row.takeAt(0); w = it.widget();
            if w is not None: w.deleteLater()
    def _update_cups(self, st):
        self._clear_cups(); cups = st.get('glasses') or []
        show = bool((self.cfg.get('fairness') or {}).get('show_player', False)) or self.mode == 'peek'
        if not cups:
            lab = QLabel('等待发牌'); lab.setObjectName('meta'); self.cups_row.addWidget(lab); return
        for i, g in enumerate(cups[:5]):
            opened = bool(g.get('opened'))
            val = g.get('alcohol'); mult = g.get('mult') or 1
            if opened and val is not None:
                # Lua glass_list 的 alcohol 已是含倍率后的最终值，这里不要再乘一次
                deg = float(val); txt = ('%g°' % deg)
                if mult and float(mult) != 1.0: txt += ' ×%g' % float(mult)
                tile = _cup_tile(txt + ('\n' + str(g.get('name') or ''))[:0], True, False, bool(g.get('selected')))
                tile.setToolTip(str(g.get('name') or '') + f' · 当前 {val}°' + (f'（加成 ×{mult}）' if mult and float(mult) != 1.0 else ''))
            elif show and g.get('true_alcohol') is not None:
                deg = float(g.get('true_alcohol') or 0); txt = '👁 %g°' % deg
                tile = _cup_tile(txt, False, True, bool(g.get('selected'))); tile.setToolTip('透视（仅显示给你，不影响 AI）：' + str(g.get('true_name') or ''))
            else:
                txt = '已选' if g.get('selected') else '?'; tile = _cup_tile(txt, False, False, bool(g.get('selected')))
                tile.setToolTip('第 %d 只杯' % (i + 1))
            self.cups_row.addWidget(tile)
        self.cups_row.addStretch(1)

    # ---------- contexts & overlays sync ----------
    def _default_ctx(self, side):
        ai = (self.cfg.get('ai_goddess') if side == 'goddess' else self.cfg.get('ai')) or {}
        if side == 'goddess' and (ai.get('use_player', True) or not ai.get('model')): ai = self.cfg.get('ai') or {}
        model = ai.get('model', '') or '—'; prov = ai.get('provider', 'ollama')
        lim = int(ai.get('context_limit', 0) or 0)
        if lim <= 0: lim = 65536 if prov == 'ollama' else (128000 if prov == 'deepseek' else 128000)
        return {'limit': lim, 'input': 0, 'output': 0, 'total': 0, 'cached': 0, 'ratio': 0.0, 'estimated': True, 'model': model, 'provider': prov}
    def _update_ctx_cards(self):
        for s in ('player', 'goddess'):
            ctx = self._ctx.get(s) or self._default_ctx(s)
            card = self.ctx_cards[s]; card.update_ctx(ctx, ctx.get('provider'))
            card.set_model(ctx.get('model'), ctx.get('provider'))
            if self._thinking.get(s): card.set_status('思考中…', 'accent')
            elif self.mode == 'peek': card.set_status('未启用（纯透视）', '')
            elif s == 'goddess' and not (self.mode in ('goddess', 'ai_vs_ai')): card.set_status('未启用', '')
            elif self._suggestions.get(s): card.set_status('建议已就绪', 'good')
            else: card.set_status('待机', '')
    def _format_suggestion(self, st, act):
        name = act.get('action'); hand = st.get('hand') or []
        say = (act.get('say') or '').strip(); reason = (act.get('reason') or '').strip()
        title = describe_action(act, st) or '等待'
        side = act.get('_side') or ('goddess' if act.get('order') and name == 'rank_cups' else 'player')
        model = ''; elapsed = act.get('_elapsed'); usage = act.get('_usage') or {}; parser = act.get('_parser') or ''
        ai = self.cfg.get('ai') or {}
        if side == 'goddess':
            g = self.cfg.get('ai_goddess') or {}; model = (g.get('model') if not g.get('use_player', True) else ai.get('model')) or ''
        else: model = ai.get('model') or ''
        badges = []
        if elapsed: badges.append(f'{elapsed:.1f}s')
        if usage.get('total_tokens') or (usage.get('prompt_tokens') if isinstance(usage, dict) else None): badges.append(f'{fmt_tokens(usage.get("total_tokens") or 0)} tok')
        if act.get('_fallback'): badges.append('保底')
        if side == 'goddess' and self._peek_enabled('goddess'): badges.append('非公平透视')
        head = f'<div class="sugHead">◆ {title}</div>'
        say_html = f'<div class="sugSay">“{say}”</div>' if say else ''
        reason_html = f'<div class="sugReason">理由：{reason}</div>' if reason else ''
        badge_html = '<div class="badgeRow">' + ''.join(f'<span class="miniBadge">{b}</span>' for b in badges) + '</div>' if badges else ''
        return head + say_html + reason_html + badge_html
    def _peek_enabled(self, side):
        return bool((self.cfg.get('fairness') or {}).get('peek_' + side, False))
    def _sync_overlay_context(self, side):
        if not hasattr(self, 'overlay_mgr'): return
        ctx = self._ctx.get(side) or self._default_ctx(side)
        self.overlay_mgr.set_model(side, ctx.get('model', '') or '—')
        self.overlay_mgr.set_peek()

    # ---------- log UI ----------
    def _append_log_item(self, level, text):
        try: self._log_items.append((level, text))
        except Exception: pass
        if len(self._log_items) > 1200: self._log_items = self._log_items[-900:]
        if self._log_item_visible(level, text):
            self.log_view.appendPlainText(text); self.log_view.moveCursor(QTextCursor.End)
    def _log_item_visible(self, level, text):
        lv = self._log_level
        if lv == 'debug': return True
        if lv == 'normal': return level != 'debug'
        if level in ('action', 'decision', 'error') or any(text.startswith('[系统]') or '阶段' in text or text.startswith('[对局结束]') for _ in (0,)): return True
        return level in ('action', 'decision', 'error') or text.startswith('[系统]') or '[阶段' in text or text.startswith('[对局结束]') or text.startswith('[模式]')
    def _log_ui(self, text, level='info'):
        line = f'{time.strftime("%H:%M:%S")} {text}' if not str(text).startswith(time.strftime('%H:%M')) else str(text)
        self._append_log_item(level, line)
    def _clear_logs(self):
        self._log_items = []; self.log_view.clear()
    def _export_logs(self):
        path, _ = QFileDialog.getSaveFileName(self, '导出运行日志', f'酒诡AI桥-日志-{time.strftime("%Y%m%d-%H%M")}.txt', '文本 (*.txt)')
        if not path: return
        try:
            with open(path, 'w', encoding='utf-8') as f: f.write('\n'.join(t for l, t in self._log_items if self._log_item_visible(l, t)))
            self._log_ui('[系统] 日志已导出：' + path, 'info')
        except Exception as e: self._log_ui(f'[错误] 导出日志失败：{e}', 'error')
    def _set_log_level(self, level):
        self._log_level = level; self.cfg.setdefault('logs', {})['level'] = level
        for k, b in self.log_btns.items(): b.setChecked(k == level)
        self.log_view.clear()
        for lv, t in self._log_items:
            if self._log_item_visible(lv, t): self.log_view.appendPlainText(t)
        self.ctrl.log_level = level if hasattr(self.ctrl, 'log_level') else None
        self._save_config()

    # ---------- models / tariffs ----------
    def _save_models(self):
        p = self.model_panels['player']; g = self.model_panels['goddess']
        self.cfg['ai'] = p.values()
        gv = g.values(); use_player = bool(g.use_player.isChecked()) if getattr(g, 'use_player', None) is not None else True
        gv['use_player'] = use_player; self.cfg['ai_goddess'] = gv
        # init context model/provider/limit for both
        for s in ('player', 'goddess'):
            d = self._default_ctx(s); cur = dict(self._ctx.get(s) or {}); cur.update({'model': d['model'], 'provider': d['provider'], 'limit': d['limit']})
            total = cur.get('total', 0) or 0; cur['ratio'] = min(1.0, float(total) / max(1, cur.get('limit', 1))) if total else 0.0; self._ctx[s] = cur
        self.ctrl.set_config(self.cfg); self._save_config(); self._update_ctx_cards(); self.ctrl.emit('state', self._state) if hasattr(self.ctrl, 'emit') and False else None
        self.overlay_mgr.set_model('player', self.cfg['ai'].get('model', '')); self.overlay_mgr.set_model('goddess', self.cfg['ai_goddess'].get('model', '') if not use_player else self.cfg['ai'].get('model', ''))
        self.models_status.setText('已保存并应用到两侧 AI' + ('（女神侧沿用玩家模型）' if use_player else ''))
        self._log_ui('[系统] 模型设置已保存', 'info')
    def _launch_ollama(self):
        path = self.cfg.get('ollama_launcher') or ''
        if not path: self.models_status.setText('未配置本地模型启动脚本（config.json → ollama_launcher）'); return
        try:
            if os.name == 'nt':
                os.startfile(path)
            else: subprocess.Popen([path])
            self.models_status.setText('已请求启动本地模型，请稍候刷新连接测试'); self._log_ui('[系统] 已启动本地模型', 'info')
        except Exception as e: self.models_status.setText(f'启动失败：{e}')
    def _ds_cfg(self):
        return self.cfg.setdefault('deepseek', {})
    def _load_ds(self):
        d = self._ds_cfg(); rules = ds.normalize_rules(d.get('rules') or {})
        pol = d.get('policy', 'display'); idx = self.ds_policy.findData(pol); self.ds_policy.setCurrentIndex(idx if idx >= 0 else 0)
        self.ds_auto_balance.setChecked(bool(d.get('auto_balance', True) or rules.get('auto_query_balance', True)))
        self.ds_show_balance.setChecked(bool(d.get('show_balance', True)))
        for i, cb in enumerate(self.ds_week, start=1): cb.setChecked(i in set(rules.get('peak_weekdays') or []))
        self.ds_windows.setText(','.join(f'{a}-{b}' for a, b in (rules.get('peak_windows') or [])))
        self.ds_holidays.setText(','.join(rules.get('holidays') or []))
    def _save_ds_rules(self):
        d = self._ds_cfg(); rules = ds.normalize_rules(d.get('rules') or {})
        rules['peak_weekdays'] = [i for i, cb in enumerate(self.ds_week, start=1) if cb.isChecked()]
        wins = []
        for part in self.ds_windows.text().replace('，', ',').split(','):
            part = part.strip()
            if not part: continue
            if '-' in part:
                a, b = part.split('-', 1); a = a.strip(); b = b.strip()
                if a and b: wins.append([a, b])
        rules['peak_windows'] = wins or rules.get('peak_windows') or []
        hols = [p.strip() for p in self.ds_holidays.text().replace('，', ',').split(',') if p.strip()]
        rules['holidays'] = hols
        rules['auto_query_balance'] = bool(self.ds_auto_balance.isChecked())
        d['rules'] = rules; d['auto_balance'] = bool(self.ds_auto_balance.isChecked()); self._save_config(); self._log_ui('[系统] DeepSeek 峰谷规则已更新', 'info'); self._tick_deepseek()
    def _ds_policy_changed(self):
        if getattr(self, '_suppress_ui', False): return
        d = self._ds_cfg(); d['policy'] = self.ds_policy.currentData() or 'display'; self._save_config(); self._tick_deepseek()
    def _ds_misc_changed(self, checked=False):
        if getattr(self, '_suppress_ui', False): return
        d = self._ds_cfg(); d['auto_balance'] = bool(self.ds_auto_balance.isChecked()); d['show_balance'] = bool(self.ds_show_balance.isChecked()); self._save_config()
    def _deepseek_side_cfg(self):
        # use player DeepSeek config first, else goddess if explicitly DeepSeek
        for key in ('ai', 'ai_goddess'):
            ai = self.cfg.get(key) or {}
            if ds.is_deepseek_ai(ai): return ai
        return self.cfg.get('ai') or {}
    def _deepseek_active(self):
        return ds.is_deepseek_ai(self.cfg.get('ai') or {}) or (self.mode in ('goddess', 'ai_vs_ai') and ds.is_deepseek_ai(self.cfg.get('ai_goddess') or {}))
    def _tick_deepseek(self):
        try:
            if getattr(self, '_bal_result', None) is not None:
                self.ds_balance.setText('余额：' + str(self._bal_result)); self._bal_result = None
            d = self._ds_cfg(); rules = ds.normalize_rules(d.get('rules') or {})
            active = self._deepseek_active() or ds.is_deepseek_ai(self._deepseek_side_cfg())
            self._set_pill(self.ds_badge, 'DeepSeek 生效' if active else '仅 DeepSeek 模型生效', 'good' if active else '')
            rules['policy'] = d.get('policy', 'display')
            st = ds.peak_status(rules, time.time())
            self.ds_peak_label.setText(('高峰时段' if st.get('is_peak') else '闲时 · 五折') if active else '非 DeepSeek 模型')
            self.ds_peak_label.setProperty('accent', 'true' if st.get('is_peak') else 'false'); self._repolish(self.ds_peak_label)
            self.ds_countdown.setText(('距 ' + str(st.get('next_time') or '') + ' ' + str(st.get('next_label') or '') + ' 还有 ' + str(st.get('countdown') or '') + ' · 当前策略：' + {'display':'只展示','auto':'自动暂停/继续','confirm':'高峰前询问'}.get(rules['policy'], rules['policy'])) if active else '切换到 DeepSeek 模型后启用余额与峰谷计时')
            if active and d.get('show_balance', True):
                ai = self._deepseek_side_cfg(); key = (ai.get('api_key') or '').strip(); base = ai.get('base_url') or 'https://api.deepseek.com'
                if key and (d.get('auto_balance', True) and not d.get('_last_query') or d.get('_last_query', 0) < time.time() - 300) and time.time() - self._last_ds_query > 20:
                    self._last_ds_query = time.time(); self._query_balance(force=False)
                elif not key: self.ds_balance.setText('余额：请在模型设置里填入 DeepSeek API Key')
            else: self.ds_balance.setText('余额：已隐藏' if active else '余额：— 仅 DeepSeek 模型可用')
            self.ds_query_btn.setEnabled(bool(active and (self._deepseek_side_cfg().get('api_key') or '').strip()))
            # tariff confirm handling if pending and now off-peak
            if self._pending_confirm and not st.get('is_peak'):
                self._pending_confirm = False; self._on_tariff_confirm({'is_peak': False})
        except Exception:
            pass
    def _query_balance(self, force=False):
        d = self._ds_cfg(); ai = self._deepseek_side_cfg(); key = (ai.get('api_key') or '').strip()
        if not key: self.ds_balance.setText('余额：未配置 API Key'); return
        self.ds_balance.setText('余额：查询中…')
        def run():
            try:
                r = ds.fetch_balance(key, ai.get('base_url') or 'https://api.deepseek.com')
                self._bal_result = ds.format_balance(r) if r.get('ok') else ('余额查询失败：' + str(r.get('error') or '未知错误'))
            except Exception as e:
                self._bal_result = '余额查询失败：' + str(e)
            d['_last_query'] = time.time()
        threading.Thread(target=run, daemon=True).start()
    def _on_tariff_confirm(self, data):
        box = QMessageBox(self); box.setWindowTitle('DeepSeek 高峰时段'); box.setIcon(QMessageBox.Question); box.setText('现在是 DeepSeek 高峰时段（价格较高）。'); box.setInformativeText('继续执行 AI，还是暂停等到闲时？'); b1 = box.addButton('继续', QMessageBox.AcceptRole); b2 = box.addButton('暂停到闲时', QMessageBox.RejectRole); box.exec()
        choice = 'continue' if box.clickedButton() is b1 else 'pause'
        self._pending_confirm = False
        if hasattr(self.ctrl, 'resolve_tariff_choice'): self.ctrl.resolve_tariff_choice(choice)
        self._log_ui(f'[系统] DeepSeek 高峰策略：{"继续" if choice == "continue" else "暂停到闲时"}', 'info')

    # ---------- memory ----------
    def _tick_memory(self):
        mem = getattr(self.ctrl, 'memory_store', None)
        if mem is None: return
        # nothing heavy; placeholder for future auto-refresh triggers
    def _refresh_memory(self):
        mem = getattr(self.ctrl, 'memory_store', None)
        if mem is None: return
        try:
            self.mem_summary.setPlainText(mem.data.get('summary', '') if hasattr(mem, 'data') else '')
            self.mem_list.clear()
            for f in mem.data.get('facts', []) if hasattr(mem, 'data') else []:
                label = ('📌 ' if f.get('pinned') else '') + f.get('text', '') + (f'  [{f.get("side")}]' if f.get('side') else '')
                it = QListWidgetItem(label); it.setData(Qt.UserRole, f.get('id')); self.mem_list.addItem(it)
            games = mem.data.get('games', []) if hasattr(mem, 'data') else []
            if games:
                self.mem_games.setText('最近战绩：' + ' ｜ '.join(f'{g.get("result", "")} ({g.get("time", "")[:16]})' for g in games[-4:]))
            else: self.mem_games.setText('最近战绩：暂无')
            self.mem_status.setText(f'{len(mem.data.get("facts", [])) if hasattr(mem, "data") else 0} 条记忆')
        except Exception as e: self.mem_status.setText(f'读取记忆失败：{e}')
    def _mem_add(self):
        mem = getattr(self.ctrl, 'memory_store', None); txt = self.mem_input.text().strip()
        if not txt or mem is None: return
        mem.add_fact(txt, pinned=bool(self.mem_pin.isChecked()), side='user'); self.mem_input.clear(); self._refresh_memory(); self._log_ui('[记忆] 已添加一条记忆', 'info')
    def _mem_toggle_pin(self):
        mem = getattr(self.ctrl, 'memory_store', None); it = self.mem_list.currentItem()
        if not it or mem is None: return
        fid = it.data(Qt.UserRole); f = next((x for x in mem.data.get('facts', []) if x.get('id') == fid), None) if hasattr(mem, 'data') else None
        if f: mem.update_fact(fid, f.get('text', ''), not f.get('pinned', False)); self._refresh_memory()
    def _mem_delete(self):
        mem = getattr(self.ctrl, 'memory_store', None); it = self.mem_list.currentItem()
        if not it or mem is None: return
        mem.delete_fact(it.data(Qt.UserRole)); self._refresh_memory()
    def _mem_clear_unpinned(self):
        mem = getattr(self.ctrl, 'memory_store', None)
        if mem is not None: mem.clear(keep_pinned=True); self._refresh_memory()
    def _mem_clear_all(self):
        mem = getattr(self.ctrl, 'memory_store', None)
        if mem is not None: mem.clear(keep_pinned=False); self._refresh_memory()
    def _mem_save_summary(self):
        mem = getattr(self.ctrl, 'memory_store', None)
        if mem is not None: mem.set_summary(self.mem_summary.toPlainText().strip()); self._refresh_memory()
    def _mem_compress(self):
        mem = getattr(self.ctrl, 'memory_store', None)
        if mem is None: return
        try:
            client = self.model_panels['player']._build_client() if hasattr(self.model_panels['player'], '_build_client') else None
            mem.maybe_compress(client); self._refresh_memory(); self._log_ui('[记忆] 已压缩旧事实', 'info')
        except Exception as e: self._log_ui(f'[错误] 压缩记忆失败：{e}', 'error')

    # ---------- overlays & fairness UI ----------
    def _load_overlay_panels(self):
        self._suppress_ui = True
        try:
            for s in ('player', 'goddess'):
                ov = (self.cfg.get('overlays') or {}).get(s, {}); p = self.ov_panels[s]
                p['enabled'].setChecked(bool(ov.get('enabled', s == 'player'))); p['clickable'].setCurrentIndex(1 if ov.get('clickable') else 0)
                pos = ov.get('pos', 'left_bottom' if s == 'player' else 'right_bottom'); idx = p['pos'].findData(pos); p['pos'].setCurrentIndex(idx if idx >= 0 else (0 if s == 'player' else 1)); p['opacity'].setValue(int(round(float(ov.get('opacity', 0.92)) * 100)))
            f = self.cfg.get('fairness') or {}; self.f_show_player.setChecked(bool(f.get('show_player', False))); self.f_peek_player.setChecked(bool(f.get('peek_player', False))); self.f_peek_goddess.setChecked(bool(f.get('peek_goddess', False)))
        finally: self._suppress_ui = False
    def _overlay_panel_changed(self, side):
        if getattr(self, '_suppress_ui', False): return
        p = self.ov_panels[side]; ov = self.cfg.setdefault('overlays', {}).setdefault(side, {})
        ov['enabled'] = bool(p['enabled'].isChecked()); ov['clickable'] = bool(p['clickable'].currentData()); ov['pos'] = p['pos'].currentData() or ('left_bottom' if side == 'player' else 'right_bottom'); ov['opacity'] = round(p['opacity'].value() / 100.0, 2)
        self.overlay_mgr.apply_config(); self._save_config()
    def _overlay_reset(self, side):
        ov = self.cfg.setdefault('overlays', {}).setdefault(side, {}); ov['pos'] = 'left_bottom' if side == 'player' else 'right_bottom'; ov['opacity'] = 0.92; ov['x'] = None; ov['y'] = None
        self._load_overlay_panels(); self.overlay_mgr.apply_config(); self._save_config()
    def _fairness_changed(self, checked=False):
        if getattr(self, '_suppress_ui', False): return
        f = self.cfg.setdefault('fairness', {}); f['show_player'] = bool(self.f_show_player.isChecked()); f['peek_player'] = bool(self.f_peek_player.isChecked()); f['peek_goddess'] = bool(self.f_peek_goddess.isChecked())
        self.overlay_mgr.set_peek(); self._update_cups(self._state) if self._state else None; self._save_config()
        self._log_ui('[系统] 透视设置已更新' + ('（非公平）' if f['peek_player'] or f['peek_goddess'] else ''), 'info')

    # ---------- control settings ----------
    def _control_changed(self, checked=False):
        if getattr(self, '_suppress_ui', False): return
        ctl = self.cfg.setdefault('control', {})
        for k, rb in self.scope_btns.items():
            if rb.isChecked(): ctl['takeover_scope'] = k; break
        ctl['auto_skip'] = bool(self.auto_skip.isChecked()); ctl['full_show'] = bool(self.full_show.isChecked())
        self.ctrl.set_config(self.cfg); self._save_config()
    def _reload_bridge(self):
        try:
            r = installer.ensure_mod()
            msg = '游戏桥 mod 已同步；若游戏正在运行会自动重载。'; self.game_status.setText(msg); self._log_ui('[系统] ' + msg + f' ({r})', 'info')
        except Exception as e:
            self.game_status.setText('同步失败：' + str(e)); self._log_ui(f'[错误] 同步游戏桥失败：{e}', 'error')
    def _launch_game(self):
        try: installer.launch_game(); self.game_status.setText('已请求启动游戏，请等待进入对局'); self._log_ui('[系统] 已请求启动游戏', 'info')
        except Exception as e: self.game_status.setText('启动失败：' + str(e))
    def _copy_mcp(self):
        QApplication.clipboard().setText(self.mcp_cmd.text()); self._log_ui('[系统] MCP 启动命令已复制', 'info')
    def _open_readme(self):
        p = app_root() / 'README.md'
        if p.exists(): QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
    def _save_config(self):
        try: save_config(self.cfg)
        except Exception as e: self._log_ui(f'[错误] 保存配置失败：{e}', 'error')

    # ---------- wizard/guide ----------
    def _show_wizard(self):
        dlg = OnboardingDialog(self.cfg, self); dlg.exec(); self.cfg.setdefault('ui', {})['guide_seen'] = True
        mode = dlg.selected_mode()
        if mode and mode != self.mode: self._select_mode(mode, manual=True)
        self._save_config()
    def _refresh_guide_html(self):
        if not hasattr(self, 'guide_view'): return
        p = self.pal; txt = p.get('text', '#222'); muted = p.get('muted', '#888'); accent = p.get('accent', '#2d7ff9'); card = p.get('card', '#fff'); line = p.get('line', '#ddd')
        html = f'''<html><body style="font-family:'Noto Sans SC','Microsoft YaHei';font-size:13px;color:{txt};">
<h2 style="color:{accent};margin-top:2px;">三分钟上手</h2>
<p><b>1. 进入对局</b>：打开游戏并进入一场对局（草稿/出牌/选杯画面）。点顶部 <b>启动 AI 桥 (F8)</b>，看到“游戏桥已连接”即可。</p>
<p><b>2. 选模式</b>：顶部有五个模式——<b>人机参谋</b>（你玩，AI 给建议，F9 代执行）、<b>玩家 AI 代打</b>（AI 替你打内置梵）、<b>本地女神 AI 接管</b>（你打本地梵）、<b>本地 AI 对 AI</b>（两边都交给 AI，两个悬浮窗分别贴左下/右下）、<b>纯透视</b>（不调用任何 AI，只显示杯中真实度数，按 F8 开始/暂停读取）。</p>
<p><b>3. 模型</b>：到“模型与计费”填 Ollama/OpenAI 兼容/DeepSeek 接口。玩家侧和女神侧可以各用各的模型；女神侧留空会自动沿用玩家侧。保存后上下文条会同步更新。</p>
<p><b>4. 悬浮窗</b>：到“悬浮窗与公平”打开两侧悬浮窗，可设位置、透明度、鼠标穿透/可点击；拖动后位置会记住。默认公平模式只让 AI 看游戏里你能看到的信息。</p>
<p><b>5. 记忆</b>：在“记忆”里固定你的偏好，AI 会跨对局、跨会话记住；旧事实会在超过阈值后自动压缩。</p>
<p><b>6. 跳过演出</b>：默认跳过所有非必要动画；可在“设置”切换“完整演出”，或切成“连剧情/对话也自动推进”。</p>
<hr style="color:{line};">
<h3 style="color:{accent};">快捷键</h3><ul><li><b>F8</b> 启动/暂停 AI 桥</li><li><b>F10</b> 立即分析盘面</li><li><b>F9</b> 执行当前建议（人机参谋）</li></ul>
<h3 style="color:{accent};">上下文条与 DeepSeek 峰谷</h3><p>模型返回的真实 token 用量会显示在顶部两张上下文卡里；缺失字段会标“估算”。使用 DeepSeek 时，会显示当前是否高峰、距离切换的倒计时和余额查询（可用规则表与高峰策略）。</p>
<h3 style="color:{accent};">日志级别</h3><p><b>精简</b>只保留阶段、AI 决策、内部动作和错误；<b>标准</b>额外显示工具与桥信息；<b>调试</b>显示全部并导出。</p>
<h3 style="color:{accent};">MCP / 外部 AI</h3><p>在“设置”复制 <code>python -m dgai.mcp_server</code>，外部 AI 可通过 MCP 工具读取状态、让 AI 决策、执行动作与读取规则库。短指令与旧 JSON 都兼容。</p>
<h3 style="color:{accent};">已知限制</h3><p>剧情选项、探索分支、对话默认需要你亲自推进（除非开启“全托管”）；内置女神接管目前仍在内测，优先保证“玩家侧 AI 代打”“人机参谋”和“纯透视”的完整可用。</p>
</body></html>'''
        self.guide_view.setHtml(html)

    # ---------- status helper ----------
    def closeEvent(self, ev):
        try:
            ctl = self.cfg.get('control') or {}; self._save_config()
        except Exception: pass
        try: self.overlay_mgr.refresh_visibility()
        except Exception: pass
        super().closeEvent(ev)

    def _maybe_wizard(self):
        if (self.cfg.get('ui') or {}).get('guide_seen', False): return
        self._show_wizard()

    def _page_from_title(self):
        return 'play'


_INSTANCE_MUTEX = None


def _single_instance() -> bool:
    """Keep one console instance per Windows session, so overlays cannot stack up."""
    global _INSTANCE_MUTEX
    if sys.platform != 'win32':
        return True
    try:
        import ctypes
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        h = k.CreateMutexW(None, False, 'Local\\DGAI_Bridge_Console_v3')
        if not h:
            return True
        _INSTANCE_MUTEX = h
        return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return True


def create_app(argv=None):
    argv = list(sys.argv if argv is None else argv)
    import argparse
    ap = argparse.ArgumentParser(prog='dgai.app', add_help=False)
    ap.add_argument('--mode', default=None); ap.add_argument('--no-wizard', action='store_true'); ap.add_argument('--start', action='store_true')
    ns, _ = ap.parse_known_args(argv[1:])
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_TITLE); app.setApplicationVersion(APP_VERSION)
    cfg = load_config()
    if ns.mode in ('human', 'auto', 'goddess', 'ai_vs_ai', 'peek'): cfg.setdefault('ui', {})['default_mode'] = ns.mode
    bus = EventBus()
    ctrl = BridgeController(cfg, emit=bus.emit)
    win = MainWindow(cfg, ctrl, bus, initial_mode=cfg.get('ui', {}).get('default_mode'), no_wizard=ns.no_wizard)
    win.show()
    if ns.start: QTimer.singleShot(150, win._toggle_start)
    return app, win, ctrl


def main(argv=None):
    if not _single_instance():
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.warning(None, APP_TITLE, '酒诡 AI 桥已经在运行。\n请查看任务栏或副屏上已打开的窗口；如需重启，请先关闭旧的实例。')
        return
    app, win, ctrl = create_app(argv)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
