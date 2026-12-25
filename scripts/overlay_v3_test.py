import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from dgai.overlays import FloatingOverlay
app=QApplication.instance() or QApplication([])
st={'round':74,'turn_raw':5,'phase':'glasses','you':{'alcohol':8,'alcoholMax':15},'femme':{'alcohol':16,'alcoholMax':268},'hand':[{'name':'查验','level':1},{'name':'双杯双饮','level':1}],'glasses':[{'index':0,'opened':True,'alcohol':-3},{'index':1,'opened':False,'true_alcohol':9},{'index':2,'opened':False,'true_alcohol':1}]}
act={'action':'choose_glass','cup':0,'say':'选水保命，别碰 9 度。','reason':'当前 8/15，选 -3 度水最安全，不会超过上限。','_fallback':False}
out=[]
for side in ('player','goddess'):
    cfg={'enabled':True,'clickable':True,'pos':'left_bottom' if side=='player' else 'right_bottom','opacity':0.93,'collapsed':False}
    ov=FloatingOverlay(side,cfg); ov._clickable=True; ov.apply_clickable()
    ov.set_peek(side=='goddess')
    ov.set_model('deepseek-reasoner-very-long-model-name-2026' if side=='player' else 'qwen3.5:9b')
    ov.set_data(st, act, '')
    ov.add_log('[内部] 选杯：Glass.Select → 第 1 只杯', 'action')
    ov.add_log('[AI 决策] 选择第 1 只杯 — 当前 8/15，选 -3 度水最安全，不会超过上限。', 'decision')
    ov.show(); app.processEvents(); time.sleep(0.15); app.processEvents()
    ov._refresh_size(); app.processEvents()
    out.append(f'{side} size={ov.width()}x{ov.height()} model={ov.model.text()!r}')
    ov.grab().save(f'captures/overlay_v3_{side}.png')
open('captures/overlay_v3_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)