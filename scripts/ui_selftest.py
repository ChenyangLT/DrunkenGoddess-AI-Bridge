# -*- coding: utf-8 -*-
import sys, time, ctypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import dgai.app as appmod
from dgai.app import MainWindow, EventBus, STYLE, _pick_font
from dgai.bridge import load_config
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

class BridgeStub:
    def is_alive(self, timeout=3.0): return False
    def read_state(self): return None
    def read_command_log(self): return ''
class CtrlStub:
    def __init__(self): self.mode = 'human'; self.bridge = BridgeStub(); self.started = []
    def set_mode(self, m): self.mode = m
    def start(self, m): self.mode = m; self.started.append(m)
    def stop(self): pass
    def request_analyze(self): pass
    def request_execute_suggestion(self, a): pass
    def set_config(self, c): pass

def capture(hwnd, path):
    import win32gui, win32ui
    from PIL import Image
    l,t,r,b = win32gui.GetClientRect(hwnd); w,h = r-l,b-t
    hdc = win32gui.GetWindowDC(hwnd); src = win32ui.CreateDCFromHandle(hdc)
    dst = src.CreateCompatibleDC(); bmp = win32ui.CreateBitmap(); bmp.CreateCompatibleBitmap(src, w, h); dst.SelectObject(bmp)
    ctypes.windll.user32.PrintWindow(hwnd, dst.GetSafeHdc(), 2)
    info = bmp.GetInfo(); bits = bmp.GetBitmapBits(True)
    Image.frombuffer('RGB', (info['bmWidth'], info['bmHeight']), bits, 'raw', 'BGRX', 0, 1).save(path)
    win32gui.DeleteObject(bmp.GetHandle()); dst.DeleteDC(); src.DeleteDC(); win32gui.ReleaseDC(hwnd, hdc)

def main():
    saved = []
    appmod.save_config = lambda cfg: saved.append(cfg)
    cfg = load_config()
    cfg.setdefault('panel', {}).update({'placement': 'independent', 'topmost': True, 'organize_game_window': False})
    cfg.setdefault('ui', {})['default_mode'] = 'human'
    cfg.setdefault('ai', {})['provider'] = 'ollama'; cfg['ai']['base_url'] = 'http://127.0.0.1:19100'; cfg['ai']['model'] = 'qwen3.5:9b'; cfg['ai']['api_key'] = ''
    app = QApplication(sys.argv); app.setStyle('Fusion'); app.setFont(QFont(_pick_font(), 11)); app.setStyleSheet(STYLE)
    bus = EventBus(); ctrl = CtrlStub()
    win = MainWindow(cfg, ctrl, bus, initial_mode='human'); win.place.last_key = None; win.show()
    for _ in range(10): app.processEvents(); time.sleep(0.03)
    win.timer.stop(); win.place_timer.stop()
    hwnd = int(win.winId())
    assert win.btn_human.isChecked() and not win.btn_auto.isChecked(), 'initial mode buttons'
    assert ctrl.mode == 'human'
    # mode toggle via real button clicks
    win.btn_auto.click(); app.processEvents()
    assert win.mode == 'auto' and ctrl.mode == 'auto' and win.btn_auto.isChecked() and not win.btn_human.isChecked(), 'auto click'
    assert 'AI 自动对弈' in win.mode_hint.text()
    win.btn_auto.click(); app.processEvents()
    assert win.mode == 'auto' and win.btn_auto.isChecked(), 'exclusive click stays checked'
    win.btn_human.click(); app.processEvents()
    assert win.mode == 'human' and ctrl.mode == 'human' and win.btn_human.isChecked() and not win.btn_auto.isChecked(), 'human click'
    # switching while running restarts controller in new mode
    win.toggle_start(); app.processEvents()
    assert win.running and ctrl.started and ctrl.started[-1] == 'human'
    win.btn_auto.click(); app.processEvents()
    assert win.mode == 'auto' and ctrl.started[-1] == 'auto' and win.running
    win.toggle_start(); app.processEvents()  # stop
    # topmost should not recreate or re-show window
    calls = {'show': 0, 'hide': 0}
    orig_show, orig_hide = win.show, win.hide
    win.show = lambda *a, **k: (calls.__setitem__('show', calls['show'] + 1), orig_show(*a, **k))[1]
    win.hide = lambda *a, **k: (calls.__setitem__('hide', calls['hide'] + 1), orig_hide(*a, **k))[1]
    import win32gui, win32con
    def is_top(h):
        return bool(win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST)
    assert is_top(hwnd), 'initially topmost'
    win.chk_top.setChecked(False); app.processEvents(); time.sleep(0.05); app.processEvents()
    assert int(win.winId()) == hwnd, 'hwnd changed on topmost off'
    assert calls['show'] == 0 and calls['hide'] == 0, f"window recreated: {calls}"
    assert not is_top(hwnd), 'topmost off failed'
    win.chk_top.setChecked(True); app.processEvents(); time.sleep(0.05); app.processEvents()
    assert int(win.winId()) == hwnd and calls['show'] == 0 and calls['hide'] == 0 and is_top(hwnd), 'topmost on failed'
    # visual capture
    Path('docs').mkdir(exist_ok=True)
    capture(hwnd, 'docs/ui_preview.png')
    print('UI_SELFTEST_OK', 'hwnd', hwnd, 'size', win.width(), win.height(), 'mode', win.mode)
    win.close(); app.processEvents()

if __name__ == '__main__':
    main()
