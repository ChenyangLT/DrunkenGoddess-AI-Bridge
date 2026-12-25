import sys, os, time, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv); win.show(); app.processEvents()
    win._toggle_start()
    for _ in range(15): app.processEvents(); time.sleep(0.1)
    out.append('after start active=%s mode=%s logs=%s' % (ctrl.active, ctrl.mode, win.log_view.toPlainText()[-300:].replace('\n',' | ')))
    win._select_mode('auto', manual=False)
    for _ in range(12): app.processEvents(); time.sleep(0.1)
    out.append('after mode active=%s mode=%s winmode=%s logs_tail=%s' % (ctrl.active, ctrl.mode, win.mode, win.log_view.toPlainText()[-260:].replace('\n',' | ')))
    win._select_mode('human', manual=False)
    for _ in range(12): app.processEvents(); time.sleep(0.1)
    out.append('after human active=%s mode=%s' % (ctrl.active, ctrl.mode))
    win._toggle_start()
    for _ in range(8): app.processEvents(); time.sleep(0.1)
    out.append('after stop active=%s logs_tail=%s' % (ctrl.active, win.log_view.toPlainText()[-200:].replace('\n',' | ')))
except Exception: out.append(traceback.format_exc())
open('captures/ui_v3_actions_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)