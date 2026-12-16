import sys, time, json, threading
sys.path.insert(0,'.')
from dgai.bridge import load_config
from dgai.controller import BridgeController
cfg=load_config()
out=open('captures/ctrl_events.log','w',encoding='utf-8')
def emit(k,d):
    if k=='delta': return
    if k=='state':
        out.write(f'STATE phase={d.get("phase")} turn={d.get("turn_raw")} coins={d.get("coins")} you={d.get("you",{}).get("alcohol")} fem={d.get("femme",{}).get("alcohol")} hand={d.get("hand_count")} hc={d.get("handchoice")}\n')
    else:
        out.write(f'{k.upper()}: {json.dumps(d, ensure_ascii=False)[:900] if not isinstance(d,str) else d}\n')
    out.flush()
ctrl=BridgeController(cfg, emit, logger=lambda s: None)
ctrl.start('auto')
time.sleep(42)
ctrl.stop()
time.sleep(1)
out.write('DONE\n'); out.close()
print('test done')