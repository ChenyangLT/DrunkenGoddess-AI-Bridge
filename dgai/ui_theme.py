# -*- coding: utf-8 -*-
"""v3 PCL 风格蓝白主题：亮/暗两套 QSS。"""
from __future__ import annotations

PALETTES = {
    'light': {
        'name': '浅色', 'bg': '#EEF4FC', 'side': '#FFFFFF', 'card': '#FFFFFF', 'inset': '#F6F9FF',
        'hover': '#EAF2FF', 'sel': '#E3EEFF', 'border': '#D9E5F5', 'border_hi': '#B9D2F2',
        'text': '#16243A', 'sub': '#6B7C93', 'faint': '#94A4BA', 'accent': '#2F7DFF', 'accent2': '#1F6BEB',
        'accent_soft': '#E6F0FF', 'good': '#18A56B', 'good_soft': '#E3F6EE', 'warn': '#E5900A',
        'warn_soft': '#FFF3DC', 'bad': '#E5484D', 'bad_soft': '#FDEBEC', 'player': '#2F7DFF',
        'femme': '#E5900A', 'shadow': 'rgba(30, 64, 120, 0.16)', 'log_bg': '#F7FAFF',
    },
    'dark': {
        'name': '深色', 'bg': '#0D1524', 'side': '#111B2E', 'card': '#162238', 'inset': '#101A2C',
        'hover': '#1E2D49', 'sel': '#1B3157', 'border': '#243653', 'border_hi': '#35517A',
        'text': '#E8F0FF', 'sub': '#9FB2CC', 'faint': '#7085A3', 'accent': '#5B9BFF', 'accent2': '#7DB2FF',
        'accent_soft': '#1B2F52', 'good': '#36D39A', 'good_soft': '#14382E', 'warn': '#F5B043',
        'warn_soft': '#3A2C14', 'bad': '#FF6B6E', 'bad_soft': '#3D1E22', 'player': '#5B9BFF',
        'femme': '#F5B043', 'shadow': 'rgba(0, 0, 0, 0.45)', 'log_bg': '#0F1929',
    },
}

def make_qss(p: dict) -> str:
    return f"""
QWidget {{ font-family: 'Noto Sans SC', 'Microsoft YaHei UI', 'Segoe UI'; font-size: 13px; color: {p['text']}; }}
QMainWindow, QWidget#root {{ background: {p['bg']}; }}
QFrame#sidebar {{ background: {p['side']}; border-right: 1px solid {p['border']}; }}
QWidget#content {{ background: {p['bg']}; }}
QLabel#logoBadge {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {p['accent']}, stop:1 #57C4FF); color: #FFFFFF; border-radius: 11px; font-size: 20px; font-weight: 900; }}
QLabel#brandName {{ font-size: 18px; font-weight: 900; color: {p['text']}; }}
QLabel#brandSub {{ font-size: 11px; color: {p['faint']}; }}
QLabel#navSection {{ font-size: 11px; font-weight: 800; color: {p['faint']}; padding-left: 10px; }}
QPushButton#navBtn {{ text-align: left; background: transparent; border: none; border-left: 3px solid transparent; border-radius: 9px; padding: 10px 12px; color: {p['sub']}; font-size: 14px; font-weight: 600; }}
QPushButton#navBtn:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton#navBtn:checked {{ background: {p['sel']}; color: {p['accent']}; border-left: 3px solid {p['accent']}; font-weight: 800; }}
QLabel#pageTitle {{ font-size: 25px; font-weight: 900; color: {p['text']}; }}
QLabel#pageSub {{ font-size: 12px; color: {p['faint']}; }}
QFrame#topbar {{ background: {p['bg']}; }}
QLabel#pill {{ color: {p['sub']}; background: {p['card']}; border: 1px solid {p['border']}; border-radius: 11px; padding: 4px 10px; font-size: 12px; font-weight: 600; }}
QLabel#pillGood {{ color: {p['good']}; background: {p['good_soft']}; border: 1px solid transparent; border-radius: 11px; padding: 4px 10px; font-size: 12px; font-weight: 700; }}
QLabel#pillBad {{ color: {p['bad']}; background: {p['bad_soft']}; border: 1px solid transparent; border-radius: 11px; padding: 4px 10px; font-size: 12px; font-weight: 700; }}
QLabel#pillWarn {{ color: {p['warn']}; background: {p['warn_soft']}; border: 1px solid transparent; border-radius: 11px; padding: 4px 10px; font-size: 12px; font-weight: 700; }}
QFrame#card {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 14px; }}
QFrame#card:hover {{ border-color: {p['border_hi']}; }}
QFrame#inset {{ background: {p['inset']}; border: 1px solid {p['border']}; border-radius: 11px; }}
QFrame#modeCard {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 12px; }}
QFrame#modeCard:hover {{ border-color: {p['border_hi']}; }}
QFrame#sidePanel {{ background: {p['inset']}; border: 1px solid {p['border']}; border-radius: 12px; }}
QFrame#sidePanelActive {{ background: {p['accent_soft']}; border: 1px solid {p['accent']}; border-radius: 12px; }}
QLabel#cardTitle {{ font-size: 15px; font-weight: 800; color: {p['text']}; }}
QLabel#cardHint {{ font-size: 12px; color: {p['faint']}; }}
QLabel#stage {{ color: {p['accent']}; font-size: 13px; font-weight: 800; }}
QLabel#turn {{ color: {p['text']}; font-size: 22px; font-weight: 900; }}
QLabel#coin {{ color: {p['warn']}; background: {p['warn_soft']}; border-radius: 9px; padding: 4px 10px; font-size: 12px; font-weight: 800; }}
QLabel#scoreName {{ color: {p['sub']}; font-size: 12px; font-weight: 700; }}
QLabel#youScore {{ color: {p['player']}; font-size: 24px; font-weight: 900; }}
QLabel#femScore {{ color: {p['femme']}; font-size: 24px; font-weight: 900; }}
QLabel#meta {{ color: {p['sub']}; font-size: 12px; }}
QLabel#metaStrong {{ color: {p['text']}; font-size: 13px; font-weight: 700; }}
QLabel#handLabel {{ color: {p['sub']}; font-size: 12px; }}
QLabel#cardChip {{ color: {p['accent']}; background: {p['accent_soft']}; border-radius: 8px; padding: 4px 8px; font-size: 12px; font-weight: 700; }}
QLabel#cardChipWarn {{ color: {p['warn']}; background: {p['warn_soft']}; border-radius: 8px; padding: 4px 8px; font-size: 12px; font-weight: 700; }}
QFrame#cupTile {{ background: {p['inset']}; border: 1px solid {p['border']}; border-radius: 10px; }}
QFrame#cupTileOpen {{ background: {p['accent_soft']}; border: 1px solid {p['border_hi']}; border-radius: 10px; }}
QLabel#cupVal {{ font-size: 19px; font-weight: 900; color: {p['text']}; }}
QLabel#cupValOpen {{ font-size: 19px; font-weight: 900; color: {p['accent']}; }}
QLabel#cupSub {{ font-size: 10px; color: {p['faint']}; }}
QLabel#ctxTitle {{ font-size: 13px; font-weight: 800; color: {p['text']}; }}
QLabel#ctxModel {{ font-size: 11px; color: {p['faint']}; }}
QLabel#ctxBig {{ font-size: 16px; font-weight: 800; color: {p['accent']}; }}
QLabel#ctxSub {{ font-size: 11px; color: {p['sub']}; }}
QLabel#ctxStat {{ font-size: 11px; color: {p['faint']}; }}
QLabel#badgeWarn {{ color: {p['warn']}; background: {p['warn_soft']}; border-radius: 8px; padding: 2px 7px; font-size: 11px; font-weight: 800; }}
QLabel#badgeGood {{ color: {p['good']}; background: {p['good_soft']}; border-radius: 8px; padding: 2px 7px; font-size: 11px; font-weight: 800; }}
QLabel#badgeAccent {{ color: {p['accent']}; background: {p['accent_soft']}; border-radius: 8px; padding: 2px 7px; font-size: 11px; font-weight: 800; }}
QLabel#footerHint {{ color: {p['faint']}; font-size: 11px; }}
QLabel#bannerGood {{ color: {p['good']}; background: {p['good_soft']}; border: 1px solid transparent; border-radius: 10px; padding: 9px 12px; font-size: 13px; font-weight: 700; }}
QLabel#bannerBad {{ color: {p['bad']}; background: {p['bad_soft']}; border: 1px solid transparent; border-radius: 10px; padding: 9px 12px; font-size: 13px; font-weight: 700; }}
QLabel#bannerWarn {{ color: {p['warn']}; background: {p['warn_soft']}; border: 1px solid transparent; border-radius: 10px; padding: 9px 12px; font-size: 13px; font-weight: 700; }}
QProgressBar {{ background: {p['border']}; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; text-align: center; }}
QProgressBar#youBar::chunk {{ background: {p['player']}; border-radius: 4px; }}
QProgressBar#femBar::chunk {{ background: {p['femme']}; border-radius: 4px; }}
QProgressBar#ctxBar::chunk {{ background: {p['accent']}; border-radius: 4px; }}
QProgressBar#ctxBarG::chunk {{ background: {p['femme']}; border-radius: 4px; }}
QTextEdit#aiView {{ background: {p['inset']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 10px; font-size: 13px; selection-background-color: {p['sel']}; }}
QPlainTextEdit#logView {{ background: {p['log_bg']}; color: {p['sub']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 8px; font-size: 12px; selection-background-color: {p['sel']}; }}
QTextBrowser#guideView {{ background: {p['inset']}; color: {p['sub']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 14px; font-size: 13px; }}
QTextBrowser#guideView a {{ color: {p['accent']}; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 {p['accent']}, stop:1 {p['accent2']}); color: white; border: none; border-radius: 10px; padding: 9px 18px; font-size: 13px; font-weight: 800; }}
QPushButton#primary:hover {{ background: {p['accent2']}; }}
QPushButton#primary:pressed {{ background: #1757C9; }}
QPushButton#primary:disabled {{ background: {p['border']}; color: {p['faint']}; }}
QPushButton#ghost {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 8px 14px; font-size: 12px; font-weight: 700; }}
QPushButton#ghost:hover {{ border-color: {p['accent']}; color: {p['accent']}; background: {p['hover']}; }}
QPushButton#ghost:pressed {{ background: {p['sel']}; }}
QPushButton#ghost:disabled {{ color: {p['faint']}; border-color: {p['border']}; background: {p['inset']}; }}
QPushButton#dangerBtn {{ background: transparent; color: {p['bad']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 7px 12px; font-size: 12px; font-weight: 700; }}
QPushButton#dangerBtn:hover {{ border-color: {p['bad']}; background: {p['bad_soft']}; }}
QPushButton#micro {{ background: transparent; color: {p['sub']}; border: none; border-radius: 8px; padding: 4px 8px; font-size: 12px; }}
QPushButton#micro:hover {{ color: {p['accent']}; background: {p['hover']}; }}
QPushButton#modeBtn {{ background: {p['card']}; color: {p['sub']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 8px 12px; font-size: 13px; font-weight: 700; }}
QPushButton#modeBtn:hover {{ border-color: {p['accent']}; color: {p['accent']}; background: {p['hover']}; }}
QPushButton#modeBtn:checked {{ background: {p['sel']}; color: {p['accent']}; border: 1px solid {p['accent']}; font-weight: 800; }}
QPushButton#chipBtn {{ background: transparent; color: {p['sub']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 3px 9px; font-size: 11px; font-weight: 600; }}
QPushButton#chipBtn:hover {{ border-color: {p['accent']}; color: {p['accent']}; }}
QPushButton#chipBtn:checked {{ background: {p['accent_soft']}; border-color: {p['accent']}; color: {p['accent']}; font-weight: 800; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit#edit, QTextEdit#edit {{ background: {p['inset']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 9px; padding: 6px 9px; font-size: 13px; selection-background-color: {p['sel']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {p['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['border']}; selection-background-color: {p['sel']}; selection-color: {p['accent']}; outline: 0; }}
QCheckBox, QRadioButton {{ color: {p['sub']}; font-size: 13px; spacing: 7px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p['border_hi']}; border-radius: 4px; background: {p['card']}; }}
QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; }}
QRadioButton::indicator {{ width: 15px; height: 15px; border: 1px solid {p['border_hi']}; border-radius: 8px; background: {p['card']}; }}
QRadioButton::indicator:checked {{ background: {p['accent']}; border: 4px solid {p['card']}; }}
QSlider::groove:horizontal {{ height: 6px; background: {p['border']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 16px; margin: -5px 0; background: {p['accent']}; border-radius: 8px; }}
QSlider::sub-page:horizontal {{ background: {p['accent']}; border-radius: 3px; }}
QListWidget, QTableWidget {{ background: {p['inset']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 4px; font-size: 12px; outline: 0; }}
QListWidget::item {{ padding: 7px 6px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {p['sel']}; color: {p['accent']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['border_hi']}; border-radius: 5px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {p['accent']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p['border_hi']}; border-radius: 5px; min-width: 28px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QSplitter::handle {{ background: {p['border']}; height: 6px; }}
QToolTip {{ background: {p['text']}; color: {p['card']}; border: none; padding: 5px 8px; border-radius: 6px; font-size: 12px; }}
QDialog {{ background: {p['bg']}; }}
QMessageBox {{ background: {p['card']}; }}
QLabel#dlgTitle {{ font-size: 21px; font-weight: 900; color: {p['text']}; }}
QLabel#dlgText {{ font-size: 13px; color: {p['sub']}; }}
QLabel#bubble {{ color: {p['text']}; background: {p['card']}; border: 1px solid {p['border']}; border-radius: 10px; padding: 6px 9px; font-size: 11px; }}
QFrame#wizardStep {{ background: {p['card']}; border: 1px solid {p['border']}; border-radius: 14px; }}
QLabel#stepNum {{ color: {p['accent']}; background: {p['accent_soft']}; border-radius: 10px; font-weight: 800; font-size: 12px; padding: 3px 9px; }}
QFrame#separator {{ background: {p['border']}; max-height: 1px; min-height: 1px; border: none; }}
"""

def css_rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip('#')
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f'rgba({r}, {g}, {b}, {alpha})'
