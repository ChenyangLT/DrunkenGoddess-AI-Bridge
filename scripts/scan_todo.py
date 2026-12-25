import re
for f in ['dgai/app.py','dgai/controller.py','dgai/overlays.py','dgai/ui_widgets.py','dgai/planner2.py','dgai/mcp_server.py','dgai/bridge.py','dgai/installer.py']:
    s=open(f,encoding='utf-8').read()
    print('===',f,len(s.splitlines()),'lines')
    for i,l in enumerate(s.splitlines(),1):
        if re.search(r'TODO|FIXME|NotImplemented|pass$|未实现|stub',l): print(i,l.strip()[:120])