import sys, os, time, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents()
    win.resize(1020,680); app.processEvents(); time.sleep(0.2); app.processEvents()
    win.grab().save('captures/v3_min_play.png')
    # show mascot bubble
    from dgai.ui_widgets import DecorWidget
    dec = win.findChild(DecorWidget)
    out.append('decor='+str(bool(dec)))
    if dec:
        dec._bubble.setText('选杯前先看度数，别逞强。'); dec._bubble.show(); app.processEvents(); win.grab().save('captures/v3_min_bubble.png')
    # simulate long model names and sub text
    win.ctx_cards['player'].set_model('deepseek-reasoner-2026-very-long-model-name','deepseek'); win.ctx_cards['goddess'].set_model('qwen3.5:9b-vision-instruct-very-long','ollama')
    win.ctx_cards['player'].update_ctx({'limit':128000,'total':90000,'input':80000,'output':10000,'cached':64000,'ratio':0.70,'estimated':True})
    app.processEvents(); win.grab().save('captures/v3_min_longmodel.png')
    out.append('ok size='+str(win.size()))
except Exception: out.append(traceback.format_exc())
open('captures/ui_min_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)