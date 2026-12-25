import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from dgai.overlays import OverlayManager
app=QApplication([])
cfg={'fairness':{'show_player':False,'peek_player':False,'peek_goddess':False},'overlays':{'player':{'enabled':True},'goddess':{'enabled':True}}}
m=OverlayManager(cfg)
st={'round':74,'turn_raw':5,'phase':'glasses','you':{'alcohol':8,'alcoholMax':15},'femme':{'alcohol':16,'alcoholMax':268},'hand':[{'name':'查验'}],'glasses':[{'index':0,'opened':True,'alcohol':-3},{'index':1,'opened':False,'true_alcohol':9},{'index':2,'opened':False,'true_alcohol':1}]}
m.set_data(st)
out=['base='+m.overlays['player'].lbl_foot.text()]
cfg['fairness']['peek_player']=True; m.set_peek()
out.append('peek_p='+m.overlays['player'].lbl_foot.text())
out.append('peek_g='+m.overlays['goddess'].lbl_foot.text())
out.append('badge_p='+str(m.overlays['player'].badge.isHidden()))
cfg['fairness']['peek_player']=False; cfg['fairness']['show_player']=True; m.set_peek()
out.append('show='+m.overlays['player'].lbl_foot.text())
out.append('show_badge_hidden='+str(m.overlays['player'].badge.isHidden()))
open('captures/peek_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)