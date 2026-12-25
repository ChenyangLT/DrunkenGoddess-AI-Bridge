import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dgai.planner2 import Planner
from dgai.dsl import format_action
p=os.path.join(os.environ['LOCALAPPDATA'],'Programs','DGAIBridge','config.json')
cfg=json.load(open(p,encoding='utf-8'))
cfg['ai']['planner_max_predict']=120
logs=[]
def logger(msg, level='info'): logs.append(str(msg))
st={'ok':True,'phase':'glasses','round':3,'turn_raw':5,'coins':999,'you':{'alcohol':18,'alcoholMax':20,'busted':False},'femme':{'alcohol':24,'alcoholMax':27,'busted':False},'glasses':[{'index':0,'opened':True,'alcohol':1,'name':'地狱味美思','special':False,'mult':1.0,'empty':False},{'index':1,'opened':False,'alcohol':None,'name':None},{'index':2,'opened':False,'alcohol':None,'name':None}],'draft':[],'hand':[{'index':0,'name':'查验','level':1,'required':1}],'hand_count':1}
out={}
try:
    t=time.time(); act=Planner(cfg, logger, side='player').decide(st, memory={'draft_alcohols':[5,1,1]}); out['action']=act; out['elapsed']=round(time.time()-t,1); out['formatted']=format_action(act)
except Exception as e:
    import traceback; out['error']=traceback.format_exc()
out['logs']=logs[-8:]
open('captures/v3_dsl_test.txt','w',encoding='utf-8').write(json.dumps(out,ensure_ascii=False,indent=1,default=str))
print('done')