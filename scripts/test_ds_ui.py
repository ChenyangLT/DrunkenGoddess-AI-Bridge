import sys, os, json, time, copy, traceback
sys.path.insert(0,'.')
out=[]
try:
    p=os.path.join(os.environ['LOCALAPPDATA'],'Programs','DGAIBridge','config.json')
    cfg=json.load(open(p,encoding='utf-8'))
    import dgai.app as A
    A.load_config=lambda: cfg
    app, win, ctrl = A.create_app(['x','--no-wizard'])
    for i in range(45):
        app.processEvents(); time.sleep(0.1)
    win._tick_deepseek(); app.processEvents()
    out.append('mode='+str(win.mode)+' active='+str(ctrl.active))
    out.append('balance='+win.ds_balance.text())
    out.append('peak='+win.ds_peak_label.text()+' countdown='+win.ds_countdown.text())
    out.append('badge='+win.ds_badge.text())
    out.append('query_enabled='+str(win.ds_query_btn.isEnabled()))
    win.grab().save('captures/v3_ds_live.png')
except Exception: out.append(traceback.format_exc())
open('captures/ds_ui_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)