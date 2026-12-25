import sys, os, json, time, traceback
sys.path.insert(0,'.')
out=[]
try:
    p=os.path.join(os.environ['LOCALAPPDATA'],'Programs','DGAIBridge','config.json')
    cfg=json.load(open(p,encoding='utf-8'))
    cfg.setdefault('ui',{})['default_mode']='ai_vs_ai'
    import dgai.app as A
    A.load_config=lambda: cfg
    app, win, ctrl = A.create_app(['x','--no-wizard','--mode','ai_vs_ai'])
    win.show(); app.processEvents()
    win._toggle_start(); app.processEvents()
    for i in range(600):
        app.processEvents(); time.sleep(0.1)
        if i % 100 == 0:
            pass
    st=ctrl.bridge.read_state() if hasattr(ctrl,'bridge') else {}
    out.append('active='+str(ctrl.active)+' mode='+str(win.mode))
    out.append('ai='+win.ai_view.toPlainText()[:800])
    out.append('log='+ '\n'.join(win.log_view.toPlainText().splitlines()[-40:]))
    win.grab().save('captures/v3_live_ui.png')
    ctrl.stop()
except Exception: out.append(traceback.format_exc())
open('captures/v3_live_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)