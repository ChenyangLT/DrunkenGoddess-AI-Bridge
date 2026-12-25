import sys, time
sys.path.insert(0,'.')
from dgai.controller import BridgeController
from dgai import deepseek as ds
orig=ds.peak_status
ds.peak_status=lambda rules, now=None: {'is_peak':True,'next_time':'18:00','next_label':'闲时','countdown':'1小时','policy':'confirm'}
cfg={'ai':{'provider':'deepseek','base_url':'https://api.deepseek.com','model':'deepseek-flash','api_key':'x'},'ai_goddess':{'use_player':True},'deepseek':{'policy':'confirm'},'control':{'auto_skip':False},'logs':{'level':'concise'}}
ev=[]
c=BridgeController(cfg, emit=lambda k,d: ev.append((k,d)))
out=[]
out.append('first='+str(c._tariff_gate({'player_advice':True})))
out.append('confirm_events='+str(sum(1 for k,_ in ev if k=='deepseek_confirm')))
c.resolve_tariff_choice('pause')
out.append('after_pause='+str(c._tariff_gate({'player_advice':True})))
out.append('confirm_events_after='+str(sum(1 for k,_ in ev if k=='deepseek_confirm')))
c.resolve_tariff_choice('continue')
out.append('after_continue='+str(c._tariff_gate({'player_advice':True})))
ds.peak_status=lambda rules, now=None: {'is_peak':False,'next_time':'09:00','next_label':'高峰','countdown':'1小时','policy':'confirm'}
out.append('offpeak='+str(c._tariff_gate({'player_advice':True})))
open('captures/tariff_test.txt','w',encoding='utf-8').write('\n'.join(out))
ds.peak_status=orig