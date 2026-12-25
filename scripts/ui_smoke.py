import sys, traceback, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.argv=['x','--no-wizard']
out=[]
try:
    from dgai.app import create_app
    app, win, ctrl = create_app(sys.argv)
    out.append('CREATED_OK %s %s' % (win.isVisible(), win.windowTitle()))
    win.show()
    app.processEvents()
    out.append('SHOWN %s %s' % (win.isVisible(), win.geometry().getRect()))
except Exception:
    out.append(traceback.format_exc())
open('captures/smoke.txt','w',encoding='utf-8').write('\n'.join(out))
os._exit(0)