import json, os, sys, time
p = os.path.join(os.environ['LOCALAPPDATA'], 'DGAI', 'state.json')
st = json.load(open(p, encoding='utf-8'))
keys = ['ts','ok','phase','round','turn_raw','phase_raw','coins','level','femme','you','draft','drink_actors','hand_count','hand','glasses_count','glasses','handchoice','choices','fam_skill_name','buffs']
out = {k: st.get(k) for k in keys}
txt = json.dumps(out, ensure_ascii=False, indent=1)
open('captures/state_view.txt','w',encoding='utf-8').write(txt)
print('state age', round(time.time()-st.get('ts',0),1), 's')