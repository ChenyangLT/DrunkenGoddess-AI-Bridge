import json,os
for p in ['config.json', os.path.join(os.environ['LOCALAPPDATA'],'Programs','DGAIBridge','config.json')]:
    try:
        c=json.load(open(p,encoding='utf-8'))
        def clean(x):
            if isinstance(x,dict): return {k:('***' if 'key' in k.lower() and 'api' in k.lower() else clean(v)) for k,v in x.items()}
            if isinstance(x,list): return x
            return x
        print('===',p); print(json.dumps(clean(c),ensure_ascii=False,indent=1)[:4000])
    except Exception as e: print('ERR',p,e)