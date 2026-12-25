import sys, os, traceback, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents()
    st={'ok':True,'ts':__import__('time').time(),'phase':'glasses','round':74,'turn_raw':5,'coins':999,'you':{'alcohol':8,'alcoholMax':15,'busted':False},'femme':{'alcohol':16,'alcoholMax':268,'busted':False},'hand':[{'index':0,'name':'查验','level':1,'required':1},{'index':1,'name':'双杯双饮','level':1,'required':2}],'hand_count':2,'hand_limit':4,'glasses':[{'index':0,'opened':True,'alcohol':-3,'true_alcohol':-3,'name':'水','special':False,'mult':1.0,'empty':False},{'index':1,'opened':False,'alcohol':None,'true_alcohol':9,'name':None,'empty':False},{'index':2,'opened':False,'alcohol':None,'true_alcohol':1,'name':None,'empty':False}],'draft':[{'alcohol':9,'name':'地狱生命之水'},{'alcohol':9,'name':'地狱生命之水'},{'alcohol':-3,'name':'水'}],'handchoice':None}
    ctrl.active=True
    win._on_event('state', st)
    ctx={'limit':128000,'input':1200,'output':80,'total':1280,'cached':300,'ratio':0.01,'estimated':False,'model':'deepseek-flash','provider':'deepseek'}
    win._on_event('context', {'side':'player','ctx':ctx}); win._on_event('context', {'side':'goddess','ctx':dict(ctx,model='gpt-x',provider='openai',limit=64000,ratio=.02)})
    win._on_event('log_item', {'level':'info','text':'[系统] 已选择：AI 对弈 · 双侧接管'}); win._on_event('log_item', {'level':'action','text':'[内部] 选杯：Glass.Select → 第 1 只杯'})
    win._on_event('suggestion', {'side':'player','state':st,'action':{'action':'choose_glass','cup':0,'say':'选水保命，别碰 9 度。','reason':'当前 8/15，选 -3 度水最安全。','_parser':'dsl','_dsl':'select_cup_1','_elapsed':2.1,'_usage':{'total_tokens':642}}})
    win._go('play'); app.processEvents(); win.grab().save('captures/v3_demo.png')
    out.append('hand='+win.hand_lbl.text()); out.append('stage='+win.stage_lbl.text()+' | '+win.turn_lbl.text()); out.append('ai='+win.ai_view.toPlainText()[:500])
    out.append('cups='+str([win.cups_row.itemAt(i).widget().text() if win.cups_row.itemAt(i).widget() else '?' for i in range(win.cups_row.count())]))
    out.append('log='+win.log_view.toPlainText()[:500])
except Exception: out.append(traceback.format_exc())
open('captures/ui_v3_demo.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)