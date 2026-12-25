import sys, os, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app, NAV
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents()
    for key,_,_ in NAV:
        try:
            win._go(key); app.processEvents(); win.grab().save(f'captures/v3_{key}.png'); out.append('page '+key+' ok '+str(win.stack.currentWidget().__class__.__name__))
        except Exception: out.append('page '+key+' FAIL '+traceback.format_exc())
    for m in ('auto','goddess','ai_vs_ai','human','peek'):
        try:
            win._select_mode(m, manual=False); app.processEvents(); out.append('mode '+m+' -> '+win.mode+' / '+ctrl.mode)
        except Exception: out.append('mode '+m+' FAIL '+traceback.format_exc())
    try:
        win._apply_theme('dark'); win._go('play'); app.processEvents(); win.grab().save('captures/v3_dark.png'); out.append('dark ok')
        win._apply_theme('light'); win._go('play'); app.processEvents(); out.append('light ok')
    except Exception: out.append('theme FAIL '+traceback.format_exc())
    out.append('overlay windows: '+str(len(getattr(win.overlay_mgr,'overlays',{}))))
    out.append('size '+str(win.size().width())+'x'+str(win.size().height()))
except Exception:
    out.append(traceback.format_exc())
open('captures/ui_v3_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)