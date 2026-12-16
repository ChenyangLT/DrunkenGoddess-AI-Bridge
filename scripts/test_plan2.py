import sys, json, time
sys.path.insert(0,'.')
from dgai.bridge import load_config, GameBridge
from dgai.planner2 import Planner, visible_prompt_state
cfg=load_config(); st=GameBridge().read_state()
print('phase', st.get('phase'), 'age', st.get('_age'))
ps=visible_prompt_state(st, {'cups_known':[5,1,1]})
open('captures/prompt_state.json','w',encoding='utf-8').write(json.dumps(ps,ensure_ascii=False,indent=1))
t0=time.time(); p=Planner(cfg, lambda s: open('captures/plan_test.log','a',encoding='utf-8').write(str(s)+'\n'))
a=p.decide(st, {'cups_known':[5,1,1]}, on_delta=lambda x: None)
open('captures/plan_result.json','w',encoding='utf-8').write(json.dumps(a,ensure_ascii=False,indent=1))
print('elapsed', round(time.time()-t0,1), 'action', a.get('action'))