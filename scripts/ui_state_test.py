import sys, os, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    from dgai.bridge import GameBridge
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents()
    st = GameBridge().read_state()
    out.append('state phase/age: %s %s' % (st.get('phase') if st else None, st.get('_age') if st else None))
    if st:
        st.setdefault('ok', True)
        win._on_event('state', st); app.processEvents()
        win._on_event('context', {'side':'player','ctx':{'limit':128000,'input':1200,'output':80,'total':1280,'cached':256,'ratio':0.01,'estimated':False,'model':'deepseek-flash','provider':'deepseek'}})
        win._on_event('suggestion', {'side':'player','state':st,'action':{'action':'choose_glass','cup':0,'say':'选水保命','reason':'当前 11 度上限 15，选水最安全','_parser':'dsl','_elapsed':1.2,'_usage':{'total_tokens':42}}})
        app.processEvents(); win._go('play'); app.processEvents(); win.grab().save('captures/v3_state.png')
        out.append('cups='+str([win.cups_row.itemAt(i).widget().text() if win.cups_row.itemAt(i).widget() else '?' for i in range(win.cups_row.count())]))
        out.append('hand='+win.hand_lbl.text()[:120])
        out.append('stage='+win.stage_lbl.text()+' | '+win.turn_lbl.text())
    else: out.append('no live state')
except Exception:
    out.append(traceback.format_exc())
open('captures/ui_v3_state_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)