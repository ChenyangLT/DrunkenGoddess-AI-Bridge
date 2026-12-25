import sys, os, time, traceback
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dgai.bridge as bridge
bridge.app_root = lambda: Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'DGAIBridge'
import dgai.app as appmod
appmod.app_root = bridge.app_root
sys.argv=['x','--no-wizard']
out=[]
try:
    app, win, ctrl = appmod.create_app(sys.argv)
    out.append('active='+str(ctrl.active)+' mode='+win.mode+' cfg_overlays='+str(win.cfg.get('overlays')))
    win.show(); app.processEvents(); time.sleep(0.8); app.processEvents()
    out.append('visible='+str([(s,o.isVisible(),(o.x(),o.y(),o.width(),o.height())) for s,o in win.overlay_mgr.overlays.items()]))
    out.append('active_sides='+str(win.overlay_mgr._active))
    app.processEvents(); time.sleep(0.8); app.processEvents()
    out.append('visible2='+str([(s,o.isVisible(),(o.x(),o.y(),o.width(),o.height())) for s,o in win.overlay_mgr.overlays.items()]))
except Exception: out.append(traceback.format_exc())
open('captures/overlay_installed_cfg.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)