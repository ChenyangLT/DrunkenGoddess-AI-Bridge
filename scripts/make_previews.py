import sys, os, time, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard','--mode','human']
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents(); time.sleep(0.3); app.processEvents()
    win.cfg['ui']['theme']='light'; win._apply_theme('light'); win._go('play'); app.processEvents(); time.sleep(0.2); app.processEvents()
    win.grab().save('docs/ui_preview_v3.png')
    win.cfg['ui']['theme']='dark'; win._apply_theme('dark'); app.processEvents(); time.sleep(0.2); app.processEvents()
    win.grab().save('docs/ui_preview_v3_dark.png')
except Exception:
    open('captures/mkprev_err.txt','w',encoding='utf-8').write(traceback.format_exc())
os._exit(0)