# -*- coding: utf-8 -*-
"""v3 可复用界面组件：卡片、上下文条、模型侧面板、装饰挂件、首次向导。"""
from __future__ import annotations
import random
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint, QSize, QEvent
from PySide6.QtGui import QColor, QPixmap, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QProgressBar,
                               QComboBox, QLineEdit, QSpinBox, QCheckBox, QRadioButton, QButtonGroup, QDialog,
                               QStackedWidget, QWidget, QGraphicsDropShadowEffect, QSizePolicy, QApplication,
                               QFormLayout, QScrollArea, QTextBrowser)
from .vision import ModelClient

SIDE_TITLES = {'player': '玩家侧 AI', 'goddess': '女神侧 AI'}
PROVIDER_SHORT = {'ollama': '本地', 'openai': 'API', 'deepseek': 'DeepSeek'}

_MODE_TITLES = {
    'human': '人机参谋 · 你亲手操作',
    'auto': '玩家 AI 代打 · 对抗内置女神',
    'goddess': '本地女神接管 · 你 vs 本地女神',
    'ai_vs_ai': '本地 AI 对 AI · 双侧代打',
    'peek': '纯透视 · 只看真实酒度',
}
_MODE_DESCS = {
    'human': '你操作酒单、出牌和选杯，AI 只在旁边看盘、给建议；需要时可按 F9 让 AI 执行这条建议。',
    'auto': 'AI 代你完成战斗中的草稿、出牌、选杯和规则选择，对抗内置女神；对话与过场仍由你推进。',
    'goddess': '你操作玩家侧，AI 接管内置女神一侧的规则/选杯决策；对话与过场仍由你推进。',
    'ai_vs_ai': '玩家侧和女神侧都由本地 AI 接管，游戏窗口左下、右下分别显示两侧的悬浮窗；你只负责推进剧情对话。',
    'peek': '不调用任何 AI、不会自动操作；只读取并显示每只杯子的真实酒精度，供你自己参考和游玩。',
}

def fmt_tokens(n) -> str:
    try:
        n = int(n or 0)
    except Exception:
        return '0'
    if n >= 1_000_000: return f'{n / 1_000_000:.2f}M'
    if n >= 10_000: return f'{n / 1000:.1f}K'
    return str(n)

def _clear_layout(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.deleteLater()
        elif it.layout() is not None:
            _clear_layout(it.layout())


class HoverCard(QFrame):
    """PCL 风格卡片：悬浮时阴影扩散、轻微上浮。"""
    def __init__(self, parent=None, radius=14):
        super().__init__(parent)
        self.setObjectName('card')
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(16); self._shadow.setOffset(0, 3)
        self._shadow.setColor(QColor(18, 45, 95, 40))
        self.setGraphicsEffect(self._shadow)
        self._anim = QPropertyAnimation(self._shadow, b'blurRadius', self)
        self._anim.setDuration(180); self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._lift = QPropertyAnimation(self._shadow, b'yOffset', self)
        self._lift.setDuration(180); self._lift.setEasingCurve(QEasingCurve.Type.OutCubic)
    def enterEvent(self, ev):
        self._anim.stop(); self._anim.setStartValue(self._shadow.blurRadius()); self._anim.setEndValue(30); self._anim.start()
        self._lift.stop(); self._lift.setStartValue(self._shadow.yOffset()); self._lift.setEndValue(7); self._lift.start()
        super().enterEvent(ev)
    def leaveEvent(self, ev):
        self._anim.stop(); self._anim.setStartValue(self._shadow.blurRadius()); self._anim.setEndValue(16); self._anim.start()
        self._lift.stop(); self._lift.setStartValue(self._shadow.yOffset()); self._lift.setEndValue(3); self._lift.start()
        super().leaveEvent(ev)


class SideContextCard(QFrame):
    """每个 AI 的上下文用量条：上限、输入/输出 token、占比、缓存命中、模型名、峰值状态。"""
    def __init__(self, side: str, parent=None):
        super().__init__(parent)
        self.side = side
        self.setObjectName('card')
        self.setMinimumHeight(116)
        self._color = '#2F7DFF' if side == 'player' else '#E5900A'
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 10, 14, 10); lay.setSpacing(4)
        top = QHBoxLayout(); top.setSpacing(6)
        self.dot = QLabel('●'); self.dot.setStyleSheet(f'color: {self._color}; font-size: 13px;')
        self.title = QLabel(SIDE_TITLES.get(side, side)); self.title.setObjectName('ctxTitle')
        self.model = QLabel('—'); self.model.setObjectName('ctxModel')
        self._model_text = '—'
        self.model.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.model.setMinimumWidth(0)
        self.provider = QLabel('待命'); self.provider.setObjectName('badgeAccent')
        top.addWidget(self.dot); top.addWidget(self.title); top.addWidget(self.model, 1); top.addWidget(self.provider)
        lay.addLayout(top)
        row = QHBoxLayout(); row.setSpacing(8)
        self.pct = QLabel('0.0%'); self.pct.setObjectName('ctxBig'); self.pct.setMinimumWidth(64)
        self.stat = QLabel('上下文 0 / 0'); self.stat.setObjectName('ctxStat')
        row.addWidget(self.pct); row.addWidget(self.stat, 1)
        lay.addLayout(row)
        self.bar = QProgressBar(); self.bar.setObjectName('ctxBar' if side == 'player' else 'ctxBarG')
        self.bar.setRange(0, 1000); self.bar.setValue(0); self.bar.setTextVisible(False)
        lay.addWidget(self.bar)
        bot = QHBoxLayout(); bot.setSpacing(6)
        self.sub = QLabel('输入 0 · 输出 0 · 缓存命中 —'); self.sub.setObjectName('ctxSub'); self.sub.setWordWrap(True)
        self.status = QLabel('等待请求'); self.status.setObjectName('ctxStat'); self.status.setMinimumWidth(46); self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        bot.addWidget(self.sub, 1); bot.addWidget(self.status)
        lay.addLayout(bot)
        self.tariff = QLabel(''); self.tariff.setObjectName('ctxSub'); self.tariff.hide()
        lay.addWidget(self.tariff)
        self._tariff_text = ''
        self._status_text = '等待请求'

    def set_model(self, model, provider=''):
        self._model_text = str(model or '未设置')
        self._elide_model()
        self.model.setToolTip(self._model_text)
        p = str(provider or '').lower()
        self.provider.setText(PROVIDER_SHORT.get(p, 'API' if p else '待命'))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide_model()

    def _elide_model(self):
        fm = self.model.fontMetrics()
        w = max(30, self.model.width() - 2)
        self.model.setText(fm.elidedText(self._model_text, Qt.ElideRight, w))

    def set_status(self, text, kind=''):
        self._status_text = text or ''
        self.status.setText(text)
        # 样式使用对象名：思考/运行为 accent，错误为 bad，建议为 good
        name = {'thinking': 'badgeAccent', 'running': 'badgeGood', 'error': 'badgeWarn', 'ready': 'badgeGood'}.get(kind, 'ctxStat')
        self.status.setObjectName(name)
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)

    def set_tariff(self, text):
        self._tariff_text = str(text or '')
        self.tariff.setText(self._tariff_text)
        self.tariff.setVisible(bool(self._tariff_text))

    def update_ctx(self, ctx: dict, provider=None):
        ctx = ctx or {}
        limit = int(ctx.get('limit') or 0)
        total = int(ctx.get('total') or 0)
        inp = int(ctx.get('input') or 0); out = int(ctx.get('output') or 0)
        cached = int(ctx.get('cached') or 0)
        ratio = float(ctx.get('ratio') or (total / limit if limit else 0))
        ratio = max(0.0, min(1.0, ratio))
        self.pct.setText(f'{ratio * 100:.1f}%')
        self.stat.setText(f'上下文 {fmt_tokens(total)} / {fmt_tokens(limit)}')
        self.bar.setValue(int(ratio * 1000))
        est = '（估算）' if ctx.get('estimated', True) else '（精确）'
        cache_txt = f'{fmt_tokens(cached)}' if cached else '—'
        self.sub.setText(f'输入 {fmt_tokens(inp)} · 输出 {fmt_tokens(out)} · 缓存命中 {cache_txt}{est}')
        if ctx.get('model') is not None:
            self.set_model(ctx.get('model'), ctx.get('provider') or provider or '')


class DecorWidget(QWidget):
    """侧栏底部装饰挂件（用户提供的图片），带轻微弹跳和点击彩蛋气泡。"""
    TIPS = ['今天也要好好喝酒哦～', '选杯前先看度数，别逞强。', 'F8 暂停，F10 重新读盘，F9 执行建议。', '别让 AI 替你推进对话，它只会打牌。', '记得在“模型与计费”里检查 API Key 哦。', '女神也会紧张，多给她一点压力吧。']
    def __init__(self, image_path: str, parent=None):
        super().__init__(parent)
        self.setFixedHeight(164)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(2)
        self._bubble = QLabel('', self); self._bubble.setObjectName('bubble'); self._bubble.setWordWrap(True)
        self._bubble.setAlignment(Qt.AlignCenter); self._bubble.hide(); self._bubble.setMaximumHeight(42)
        lay.addWidget(self._bubble)
        self._img = QLabel('', self); self._img.setPixmap(QPixmap(image_path).scaled(108, 108, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self._img.setFixedSize(116, 112); self._img.setAlignment(Qt.AlignCenter)
        self._img.setCursor(Qt.PointingHandCursor); self._img.setToolTip('点我一下')
        self._img.installEventFilter(self)
        lay.addWidget(self._img, 0, Qt.AlignHCenter)
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.timeout.connect(self._bubble.hide)
    def eventFilter(self, obj, ev):
        if obj is self._img and ev.type() == QEvent.Type.MouseButtonRelease:
            if self._bubble.isVisible():
                self._bubble.hide(); self._timer.stop()
            else:
                self._bubble.setText(random.choice(self.TIPS)); self._bubble.show(); self._timer.start(3600)
        return super().eventFilter(obj, ev)


class ModelSidePanel(QFrame):
    """单个 AI 侧的模型配置面板（无温度设置）。"""
    def __init__(self, side: str, cfg_ai: dict, goddess_mode=False, parent=None):
        super().__init__(parent)
        self.side = side
        self.cfg_ai = dict(cfg_ai or {})
        self.setObjectName('sidePanel')
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 12, 14, 12); lay.setSpacing(8)
        head = QHBoxLayout(); head.setSpacing(7)
        title = QLabel(SIDE_TITLES.get(side, side)); title.setObjectName('cardTitle')
        tag = QLabel('玩家操作方' if side == 'player' else '内置梵 / 女神'); tag.setObjectName('badgeAccent')
        head.addWidget(title); head.addWidget(tag); head.addStretch(1)
        lay.addLayout(head)
        desc = QLabel('这一侧 AI 使用的接口与模型。' if side == 'player' else '接管内置女神的决策时可单独用一套模型；留空或勾选沿用则使用玩家侧配置。')
        desc.setObjectName('cardHint'); desc.setWordWrap(True); lay.addWidget(desc)
        self.use_player = None
        if goddess_mode:
            self.use_player = QCheckBox('沿用玩家侧模型配置（只填一个模型也能用）')
            self.use_player.setChecked(bool(self.cfg_ai.get('use_player', True) or not (self.cfg_ai.get('model') or self.cfg_ai.get('base_url'))))
            self.use_player.toggled.connect(self._update_enabled)
            lay.addWidget(self.use_player)
        form = QGridLayout(); form.setHorizontalSpacing(9); form.setVerticalSpacing(7)
        form.setColumnStretch(1, 1)
        def addrow(r, text, widget):
            lb = QLabel(text); lb.setObjectName('meta')
            form.addWidget(lb, r, 0); form.addWidget(widget, r, 1)
        self.provider = QComboBox()
        self.provider.addItem('本地 Ollama', 'ollama'); self.provider.addItem('OpenAI 兼容 API', 'openai'); self.provider.addItem('DeepSeek API', 'deepseek')
        prov = str(self.cfg_ai.get('provider') or 'ollama').lower()
        idx = {'ollama': 0, 'openai': 1, 'deepseek': 2}.get(prov, 0)
        self.provider.setCurrentIndex(idx); self.provider.currentIndexChanged.connect(self._on_provider)
        addrow(0, '接口类型', self.provider)
        self.base_url = QLineEdit(); self.base_url.setPlaceholderText('http://127.0.0.1:19100')
        addrow(1, '接口地址', self.base_url)
        mrow = QHBoxLayout(); mrow.setSpacing(6)
        self.model = QComboBox(); self.model.setEditable(True); self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.btn_models = QPushButton('获取列表'); self.btn_models.setObjectName('ghost'); self.btn_models.setToolTip('从当前接口拉取可用模型列表')
        self.btn_models.clicked.connect(self._fetch_models)
        mrow.addWidget(self.model, 1); mrow.addWidget(self.btn_models)
        form.addWidget(QLabel('模型'), 2, 0); form.addLayout(mrow, 2, 1)
        keyrow = QHBoxLayout(); keyrow.setSpacing(6)
        self.api_key = QLineEdit(); self.api_key.setEchoMode(QLineEdit.Password); self.api_key.setPlaceholderText('本地 Ollama 可留空；API Key 仅保存在本机')
        keyrow.addWidget(self.api_key, 1)
        form.addWidget(QLabel('API Key'), 3, 0); form.addLayout(keyrow, 3, 1)
        self.ctx_limit = QSpinBox(); self.ctx_limit.setRange(0, 2000000); self.ctx_limit.setSingleStep(1024); self.ctx_limit.setSpecialValueText('自动'); self.ctx_limit.setSuffix(' tokens')
        addrow(4, '上下文上限', self.ctx_limit)
        self.max_pred = QSpinBox(); self.max_pred.setRange(32, 4096); self.max_pred.setSingleStep(16); self.max_pred.setSuffix(' tokens')
        addrow(5, '最大输出', self.max_pred)
        self.timeout = QSpinBox(); self.timeout.setRange(10, 600); self.timeout.setSuffix(' 秒')
        addrow(6, '超时时间', self.timeout)
        lay.addLayout(form)
        bottom = QHBoxLayout(); bottom.setSpacing(8)
        self.btn_test = QPushButton('测试连接'); self.btn_test.setObjectName('ghost'); self.btn_test.clicked.connect(self._test)
        self.status = QLabel(''); self.status.setObjectName('cardHint'); self.status.setWordWrap(True)
        bottom.addWidget(self.btn_test); bottom.addWidget(self.status, 1)
        lay.addLayout(bottom)
        self.load(self.cfg_ai)
    def _on_provider(self):
        prov = self.provider.currentData()
        if prov == 'ollama':
            self.base_url.setPlaceholderText('http://127.0.0.1:19100'); self.model.setEditText(self.model.currentText())
            self.model.lineEdit().setPlaceholderText('qwen3.5:9b') if self.model.lineEdit() else None
        elif prov == 'deepseek':
            self.base_url.setPlaceholderText('https://api.deepseek.com'); self.model.lineEdit().setPlaceholderText('deepseek-chat') if self.model.lineEdit() else None
        else:
            self.base_url.setPlaceholderText('https://api.openai.com/v1'); self.model.lineEdit().setPlaceholderText('模型名') if self.model.lineEdit() else None
        self.api_key.setEnabled(prov != 'ollama' or bool(self.api_key.text()))
    def _update_enabled(self):
        on = True
        if self.use_player is not None:
            on = not self.use_player.isChecked()
        for w in (self.provider, self.base_url, self.model, self.btn_models, self.api_key, self.ctx_limit, self.max_pred, self.timeout, self.btn_test):
            w.setEnabled(on)
        if on:
            self._on_provider()
    def load(self, ai: dict):
        ai = ai or {}; self.cfg_ai = dict(ai)
        prov = str(ai.get('provider') or 'ollama').lower()
        self.provider.blockSignals(True)
        self.provider.setCurrentIndex({'ollama': 0, 'openai': 1, 'deepseek': 2}.get(prov, 0))
        self.provider.blockSignals(False)
        self.base_url.setText(str(ai.get('base_url') or ''))
        self.model.clear(); self.model.addItem(str(ai.get('model') or ''))
        self.model.setCurrentText(str(ai.get('model') or ''))
        self.api_key.setText(str(ai.get('api_key') or ''))
        try: self.ctx_limit.setValue(int(ai.get('context_limit') or 0))
        except Exception: self.ctx_limit.setValue(0)
        try: self.max_pred.setValue(int(ai.get('planner_max_predict') or 160))
        except Exception: self.max_pred.setValue(160)
        try: self.timeout.setValue(int(ai.get('timeout_seconds') or 240))
        except Exception: self.timeout.setValue(240)
        if self.use_player is not None:
            self.use_player.blockSignals(True)
            self.use_player.setChecked(bool(ai.get('use_player', True) or not (ai.get('model') or ai.get('base_url'))))
            self.use_player.blockSignals(False)
        self._on_provider(); self._update_enabled(); self.status.setText('')
    def values(self) -> dict:
        prov = str(self.provider.currentData() or 'ollama')
        out = dict(self.cfg_ai)
        out.update({'provider': prov, 'base_url': self.base_url.text().strip(), 'model': self.model.currentText().strip(),
                    'api_key': self.api_key.text().strip(), 'context_limit': int(self.ctx_limit.value()),
                    'planner_max_predict': int(self.max_pred.value()), 'timeout_seconds': int(self.timeout.value())})
        out.setdefault('temperature', 0.25)
        return out
    def _build_client(self):
        return ModelClient(self.values())
    def _fetch_models(self):
        self.status.setText('正在获取模型列表…'); QApplication.setOverrideCursor(Qt.WaitCursor); QApplication.processEvents()
        try:
            names = self._build_client().list_models()
            cur = self.model.currentText().strip()
            self.model.clear()
            for n in names: self.model.addItem(str(n))
            if cur: self.model.setCurrentText(cur)
            elif names: self.model.setCurrentText(str(names[0]))
            self.status.setText(f'获取到 {len(names)} 个模型' if names else '接口没有返回模型列表')
        except Exception as e:
            self.status.setText('获取失败：' + str(e)[:80])
        finally:
            QApplication.restoreOverrideCursor()
    def _test(self):
        self.status.setText('正在测试连接…'); QApplication.setOverrideCursor(Qt.WaitCursor); QApplication.processEvents()
        try:
            h = self._build_client().health()
            if h.get('ok'):
                self.status.setText(f"连接正常 · {h.get('provider', '')} · {self.model.currentText()}")
            else:
                self.status.setText('连接失败：' + str(h.get('error', ''))[:100])
        except Exception as e:
            self.status.setText('连接失败：' + str(e)[:100])
        finally:
            QApplication.restoreOverrideCursor()


class OnboardingDialog(QDialog):
    """首次启动向导：三步，确认玩法和模式，说明模型配置与快捷键。"""
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setObjectName('wizard')
        self.setWindowTitle('欢迎使用 酒诡 AI 桥 v3.0')
        self.setModal(True); self.resize(700, 540); self.setMinimumSize(640, 500)
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 18); lay.setSpacing(12)
        title = QLabel('欢迎来到 酒诡 AI 桥'); title.setObjectName('dlgTitle'); lay.addWidget(title)
        sub = QLabel('不模拟前台键鼠 · 进程内 UE4SS 桥接 · 玩家侧 / 女神侧双 AI · 支持本地 Ollama 与 OpenAI 兼容 API'); sub.setObjectName('dlgText'); sub.setWordWrap(True); lay.addWidget(sub)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        # step 1
        p1 = QFrame(); p1.setObjectName('wizardStep'); l1 = QVBoxLayout(p1); l1.setContentsMargins(20, 18, 20, 18); l1.setSpacing(10)
        h1 = QLabel('先了解它能做什么'); h1.setObjectName('cardTitle'); l1.addWidget(h1)
        txt1 = QLabel('• 玩家侧 AI：读盘、在草稿/出牌/选杯/规则页给出建议；可选代打。\n• 女神侧 AI：接管内置女神的规则与选杯偏好，真正实现你 vs 本地女神，或本地 AI 对 AI。\n• 悬浮窗：两侧 AI 的实时动作可分别贴在游戏窗口左下、右下；可在“悬浮窗”页拖动、折叠、调鼠标穿透与透明度。\n• 辅助透视：默认关闭。可按侧允许玩家界面或 AI 看到未揭示杯的度数，AI 看到时会标记“非公平”。\n• 长期记忆 / 上下文条 / DeepSeek 余额与峰谷时段 / 三档日志 / 短指令输出都会在左侧页面里。')
        txt1.setObjectName('dlgText'); txt1.setWordWrap(True); l1.addWidget(txt1)
        tip1 = QLabel('提示：游戏窗口需要保持运行；本软件只调用内部桥按钮，不会抢占你的鼠标键盘。'); tip1.setObjectName('cardHint'); tip1.setWordWrap(True); l1.addWidget(tip1); l1.addStretch(1)
        self.stack.addWidget(p1)
        # step 2
        p2 = QFrame(); p2.setObjectName('wizardStep'); l2 = QVBoxLayout(p2); l2.setContentsMargins(20, 18, 20, 18); l2.setSpacing(9)
        h2 = QLabel('选择默认对弈模式'); h2.setObjectName('cardTitle'); l2.addWidget(h2)
        self.mode_group = QButtonGroup(self); self.mode_group.setExclusive(True)
        cur_mode = str((cfg.get('ui') or {}).get('default_mode') or 'human')
        self._mode_buttons = {}
        for i, m in enumerate(('human', 'auto', 'goddess', 'ai_vs_ai')):
            row = QFrame(); row.setObjectName('sidePanel'); rl = QHBoxLayout(row); rl.setContentsMargins(12, 8, 12, 8); rl.setSpacing(8)
            rb = QRadioButton(_MODE_TITLES[m]); rb.setObjectName('modeRadio'); rb.setProperty('mode', m); self.mode_group.addButton(rb); self._mode_buttons[m] = rb
            rl.addWidget(rb, 0, Qt.AlignTop); lay_desc = QVBoxLayout(); lay_desc.setSpacing(2)
            d = QLabel(_MODE_DESCS[m]); d.setObjectName('cardHint'); d.setWordWrap(True); d.setAttribute(Qt.WA_TransparentForMouseEvents, True); lay_desc.addWidget(d); rl.addLayout(lay_desc, 1)
            row.mousePressEvent = (lambda ev, rb=rb: rb.setChecked(True))
            l2.addWidget(row)
            if m == cur_mode: rb.setChecked(True)
        l2.addStretch(1); self.stack.addWidget(p2)
        # step 3
        p3 = QFrame(); p3.setObjectName('wizardStep'); l3 = QVBoxLayout(p3); l3.setContentsMargins(20, 18, 20, 18); l3.setSpacing(9)
        h3 = QLabel('模型与快捷键'); h3.setObjectName('cardTitle'); l3.addWidget(h3)
        ai = cfg.get('ai') or {}
        txt3 = QLabel('当前玩家侧模型：%s · %s\n\n• 默认配置指向本地 Ollama（http://127.0.0.1:19100 / qwen3.5:9b）。你可以在左侧“模型与计费”改成任意 OpenAI 兼容 API 或 DeepSeek API，并分别设置玩家侧与女神侧的模型。\n• API Key 只明文保存在本机 config.json，不会上传到本仓库。\n• 快捷键：F8 启动/暂停 · F10 立即分析 · F9 执行建议。\n• 首次使用如果还没有安装游戏桥，点击右上角“重载游戏桥”或运行桌面上的安装程序同步 mod。\n\n之后可在左侧“教程与帮助”里重新打开本向导。' % (str(ai.get('model') or 'qwen3.5:9b'), str(ai.get('base_url') or 'http://127.0.0.1:19100')))
        txt3.setObjectName('dlgText'); txt3.setWordWrap(True); l3.addWidget(txt3); l3.addStretch(1)
        self.stack.addWidget(p3)
        # nav
        nav = QHBoxLayout(); nav.setSpacing(8)
        self.btn_skip = QPushButton('跳过'); self.btn_skip.setObjectName('micro'); self.btn_skip.clicked.connect(self.reject)
        self.step_lbl = QLabel('1 / 3'); self.step_lbl.setObjectName('cardHint')
        self.btn_back = QPushButton('上一步'); self.btn_back.setObjectName('ghost'); self.btn_back.clicked.connect(self._back)
        self.btn_next = QPushButton('下一步'); self.btn_next.setObjectName('primary'); self.btn_next.clicked.connect(self._next)
        nav.addWidget(self.btn_skip); nav.addSpacing(8); nav.addWidget(self.step_lbl); nav.addStretch(1); nav.addWidget(self.btn_back); nav.addWidget(self.btn_next)
        lay.addLayout(nav)
        self._update_buttons()
    def selected_mode(self):
        for m, rb in getattr(self, '_mode_buttons', {}).items():
            if rb.isChecked(): return m
        return 'human'
    def _update_buttons(self):
        i = self.stack.currentIndex(); self.step_lbl.setText(f'{i + 1} / 3')
        self.btn_back.setEnabled(i > 0)
        self.btn_next.setText('下一步' if i < 2 else '开始使用')
    def _back(self):
        if self.stack.currentIndex() > 0:
            self.stack.setCurrentIndex(self.stack.currentIndex() - 1); self._update_buttons()
    def _next(self):
        if self.stack.currentIndex() < 2:
            self.stack.setCurrentIndex(self.stack.currentIndex() + 1); self._update_buttons()
        else:
            self.accept()
