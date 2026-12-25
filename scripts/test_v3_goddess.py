import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dgai.planner2 import Planner
from dgai.dsl import format_action
cfg=json.load(open(os.path.join(os.environ['LOCALAPPDATA'],'Programs','DGAIBridge','config.json'),encoding='utf-8'))
for k in ('ai','ai_goddess'):
    if isinstance(cfg.get(k),dict): cfg[k]['planner_max_predict']=120
logs=[]
def logger(m,l='info'): logs.append(str(m))
st={'ok':True,'phase':'glasses','round':3,'turn_raw':5,'coins':999,'you':{'alcohol':18,'alcoholMax':20,'busted':False},'femme':{'alcohol':24,'alcoholMax':27,'busted':False},'glasses':[{'index':0,'opened':False,'alcohol':None,'name':None},{'index':1,'opened':False,'alcohol':None,'name':None},{'index':2,'opened':True,'alcohol':1,'name':'地狱味美思','special':False,'mult':1.0,'empty':False}],'draft':[],'hand':[],'hand_count':0}
out={}
try:
    t=time.time(); act=Planner(cfg, logger, side='goddess').decide(st, memory={'draft_alcohols':[5,1,1]}); out['action']=act; out['elapsed']=round(time.time()-t,1)
except Exception:
    import traceback; out['error']=traceback.format_exc()
out['logs']=logs[-8:]
open('captures/v3_goddess_test.txt','w',encoding='utf-8').write(json.dumps(out,ensure_ascii=False,indent=1,default=str))