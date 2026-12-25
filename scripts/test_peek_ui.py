import sys, os, time, traceback, copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--mode','peek','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents()
    out.append('mode='+win.mode+' start='+win.start_btn.text())
    out.append('analyze_enabled='+str(win.analyze_btn.isEnabled())+' exec_enabled='+str(win.exec_btn.isEnabled()))
    st={'ok':True,'ts':time.time(),'phase':'glasses','round':74,'turn_raw':5,'coins':999,'you':{'alcohol':8,'alcoholMax':15},'femme':{'alcohol':16,'alcoholMax':268},'hand':[{'name':'查验','level':1,'required':1}],'hand_count':1,'hand_limit':4,'glasses':[{'index':0,'opened':False,'true_alcohol':9,'true_name':'地狱生命之水'},{'index':1,'opened':False,'true_alcohol':1,'true_name':'地狱味美思'},{'index':2,'opened':True,'alcohol':-3,'name':'水'}],'draft':[],'handchoice':None}
    win._apply_state(st); app.processEvents()
    tiles=[]
    for i in range(win.cups_row.count()):
        w=win.cups_row.itemAt(i).widget()
        if w is not None and hasattr(w,'text'): tiles.append(w.text().replace('\n','/'))
    out.append('cups='+str(tiles))
    out.append('meta='+win.meta_lbl.text()); out.append('ai='+win.ai_view.toPlainText())
    # toggle overlays panel off via checkbox
    win._go('overlays'); app.processEvents(); win._load_overlay_panels(); app.processEvents()
    pan=win.ov_panels['player']['enabled'] if hasattr(win,'ov_panels') else None
    if pan is not None:
        pan.setChecked(False); app.processEvents(); time.sleep(0.2); app.processEvents()
        out.append('overlay_cfg_player_enabled='+str(win.cfg['overlays']['player'].get('enabled')))
        out.append('overlay_visible_after_off='+str(win.overlay_mgr.overlays['player'].isVisible()))
        pan.setChecked(True); app.processEvents(); time.sleep(0.2); app.processEvents()
        out.append('overlay_cfg_player_enabled2='+str(win.cfg['overlays']['player'].get('enabled')))
    else: out.append('no ov_panels')
    win.grab().save('captures/v304_peek.png')
    # human F9 test with stub
    win._select_mode('human', manual=False); app.processEvents()
    class C:
        active=True
        def request_analyze(self): out.append('analyze_called')
        def request_execute_suggestion(self, act): out.append('exec_called='+str(act.get('action'))+' cup='+str(act.get('cup')))
    old=win.ctrl; win.ctrl=C()
    win._on_event('suggestion', {'side':'player','state':st,'action':{'action':'choose_glass','cup':0,'say':'选水','reason':'安全'}})
    win._exec_now(); win._sync_start_ui()
    win.ctrl=old
except Exception: out.append(traceback.format_exc())
open('captures/test_peek_ui.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)