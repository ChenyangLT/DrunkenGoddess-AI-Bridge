import sys, os, time, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv)
    win.show(); app.processEvents()
    out.append('after_show visible='+str([s for s,o in win.overlay_mgr.overlays.items() if o.isVisible()]))
    for _ in range(10): app.processEvents(); time.sleep(0.05)
    out.append('after_500ms visible='+str([s for s,o in win.overlay_mgr.overlays.items() if o.isVisible()]))
    win.overlay_mgr.set_active_sides(['player','goddess']); app.processEvents(); time.sleep(0.35); app.processEvents()
    out.append('active visible='+str([s for s,o in win.overlay_mgr.overlays.items() if o.isVisible()]))
    win.overlay_mgr.set_active_sides([]); app.processEvents(); time.sleep(0.35); app.processEvents()
    out.append('inactive visible='+str([s for s,o in win.overlay_mgr.overlays.items() if o.isVisible()]))
except Exception: out.append(traceback.format_exc())
open('captures/overlay_vis_test.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)