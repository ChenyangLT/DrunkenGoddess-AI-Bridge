import json, os, time, sys
sys.path.insert(0,'.')
from dgai import deepseek as ds
p=os.path.join(os.environ['LOCALAPPDATA'],'Programs','DGAIBridge','config.json')
cfg=json.load(open(p,encoding='utf-8'))
ai=cfg.get('ai') or {}
key=(ai.get('api_key') or '').strip(); base=ai.get('base_url') or 'https://api.deepseek.com'
out=[]
out.append('provider='+str(ai.get('provider'))+' model='+str(ai.get('model'))+' keylen='+str(len(key)))
st=ds.peak_status(ds.normalize_rules((cfg.get('deepseek') or {}).get('rules') or {}), time.time())
out.append('peak='+str(st.get('is_peak'))+' next='+str(st.get('next_time'))+' '+str(st.get('next_label'))+' in '+str(st.get('countdown'))+' policy='+str((cfg.get('deepseek') or {}).get('policy')))
if key:
    r=ds.fetch_balance(key, base)
    out.append('balance_ok='+str(r.get('ok'))+' text='+(ds.format_balance(r) if r.get('ok') else str(r.get('error') or r)))
else: out.append('no key')
open('captures/ds_live.txt','w',encoding='utf-8').write('\n'.join(out))