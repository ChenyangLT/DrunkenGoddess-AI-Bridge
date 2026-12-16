import subprocess, json, sys, os
p=subprocess.Popen([sys.executable,'-m','dgai.mcp_server'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
def rpc(obj):
    p.stdin.write(json.dumps(obj,ensure_ascii=False)+'\n'); p.stdin.flush(); return json.loads(p.stdout.readline())
out=[]
r=rpc({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'test','version':'1'}}})
out.append('init serverInfo='+str(r['result'].get('serverInfo')))
p.stdin.write(json.dumps({'jsonrpc':'2.0','method':'notifications/initialized'})+'\n'); p.stdin.flush()
r=rpc({'jsonrpc':'2.0','id':2,'method':'tools/list'})
out.append('tools='+str([t['name'] for t in r['result']['tools']]))
r=rpc({'jsonrpc':'2.0','id':3,'method':'tools/call','params':{'name':'get_game_state','arguments':{}}})
out.append('get_game_state:'); out.append(r['result']['content'][0]['text'][:1200])
r=rpc({'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'get_rulebook','arguments':{}}})
out.append('get_rulebook keys='+str(list(json.loads(r['result']['content'][0]['text']).keys())))
open('captures/mcp_test.txt','w',encoding='utf-8').write('\n'.join(out))
p.stdin.close(); p.terminate()