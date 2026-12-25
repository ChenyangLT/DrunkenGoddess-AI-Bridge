# -*- coding: utf-8 -*-
"""酒诡 AI 桥 安装程序（PyInstaller 打包）。"""
import os, sys, shutil, subprocess, time, ctypes, json, re, threading
from pathlib import Path
APP_NAME = '酒诡 AI 桥'
VERSION = '3.0.3'

def resource_root() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(getattr(sys, '_MEIPASS', Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent

def known_folder(csidl: int) -> Path:
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
    return Path(buf.value)

def default_target() -> Path:
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'Programs' / 'DGAIBridge'

def find_game_dir() -> Path | None:
    cands = []
    try:
        cfg = json.loads((resource_root() / 'payload' / 'config.json').read_text(encoding='utf-8'))
        d = (cfg.get('game') or {}).get('install_dir')
        if d: cands.append(Path(d))
    except Exception:
        pass
    import glob
    for root in (r'C:\Program Files (x86)\Steam', r'C:\Program Files\Steam', r'D:\Steam', r'E:\Steam', r'D:\Program Files (x86)\Steam', r'E:\Program Files (x86)\Steam'):
        cands += [Path(p) for p in glob.glob(root + r'\steamapps\common\PUKEY_GODDESS_SHOT_TRICK\*')]
    for base in cands:
        if (base / 'Binaries' / 'Win64' / 'PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe').is_file() or (base / 'Binaries' / 'Win64' / 'ue4ss').is_dir():
            return base
    return None

def sync_mod(game: Path | None, log) -> bool:
    if not game:
        log('未找到游戏目录；跳过 UE4SS mod 同步（首次启动后可在软件里点「重载游戏桥」或手动设置游戏目录）。')
        return False
    ue4ss = game / 'Binaries' / 'Win64' / 'ue4ss'
    if not ue4ss.is_dir():
        log('游戏目录缺少 ue4ss 文件夹：请先安装 UE4SS，再在软件里点「重载游戏桥」。')
        return False
    src = resource_root() / 'payload' / '_internal' / 'mods' / 'DGAIBridge' / 'Scripts' / 'main.lua'
    if not src.exists():
        log('安装包缺少 mod 源文件，无法同步。'); return False
    dst_dir = ue4ss / 'Mods' / 'DGAIBridge' / 'Scripts'; dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst_dir / 'main.lua')
    mods_txt = ue4ss / 'Mods' / 'mods.txt'
    lines = []
    if mods_txt.exists():
        raw = mods_txt.read_bytes()
        if raw.startswith(b'\xef\xbb\xbf'): raw = raw[3:]
        lines = [l for l in raw.decode('utf-8', errors='ignore').splitlines() if l.strip() and not l.strip().startswith('DGAIBridge')]
    lines.insert(0, 'DGAIBridge : 1')
    mods_txt.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    settings = ue4ss / 'UE4SS-settings.ini'
    if settings.exists():
        txt = settings.read_bytes().decode('utf-8-sig', errors='replace')
        changed = []
        for key, val in (('EnableHotReloadSystem', '1'), ('EnableAutoReloadingLuaMods', '1')):
            pat = re.compile(r'^\s*' + key + r'\s*=\s*([^\r\n#;]*).*$', re.M)
            m = pat.search(txt)
            if m:
                if m.group(1).strip() != val: txt = pat.sub(key + '=' + val, txt); changed.append(key)
            else:
                txt = txt.rstrip('\n') + '\n' + key + '=' + val + '\n'; changed.append(key)
        settings.write_bytes(txt.encode('utf-8'))
    log('已同步 UE4SS mod 到游戏：' + str(game))
    return True

def make_shortcut(lnk: Path, target: Path, workdir: Path, icon: Path | None, desc: str) -> bool:
    try:
        lnk.parent.mkdir(parents=True, exist_ok=True)
        def q(s): return str(s).replace("'", "''")
        ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('" + q(lnk) + "');"
              "$s.TargetPath='" + q(target) + "';$s.WorkingDirectory='" + q(workdir) + "';"
              "$s.Description='" + q(desc) + "';"
              + ("$s.IconLocation='" + q(icon) + "';" if icon else "") +
              "$s.Save()")
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, timeout=20)
        return lnk.exists()
    except Exception:
        return False

def install(target: Path, log, shortcuts=True, launch=False, sync_game=True):
    payload = resource_root() / 'payload'
    if not (payload / 'DGAIBridge.exe').exists():
        raise RuntimeError('安装包数据缺失（payload/DGAIBridge.exe）')
    log('正在结束正在运行的旧版本…')
    subprocess.run(['taskkill', '/IM', 'DGAIBridge.exe', '/F'], capture_output=True)
    time.sleep(0.5)
    log('正在复制程序到：' + str(target))
    target.mkdir(parents=True, exist_ok=True)
    old_cfg = target / 'config.json'
    saved_cfg = old_cfg.read_text(encoding='utf-8') if old_cfg.exists() else None
    shutil.copytree(payload, target, dirs_exist_ok=True)
    if saved_cfg is not None:
        old_cfg.write_text(saved_cfg, encoding='utf-8')
    else:
        shutil.copyfile(payload / 'config.json', old_cfg)
    log('程序文件复制完成。')
    game = find_game_dir() if sync_game else None
    if sync_game:
        sync_mod(game, log)
    try:
        cfg = json.loads(old_cfg.read_text(encoding='utf-8'))
        if game: cfg.setdefault('game', {})['install_dir'] = str(game)
        cfg.setdefault('ai', {})
        old_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception as e:
        log('写入配置时出错（已忽略）：' + str(e))
    exe = target / 'DGAIBridge.exe'
    if shortcuts:
        desk = known_folder(0x10) / '酒诡AI桥.lnk'
        start = known_folder(0x02) / '酒诡AI桥.lnk'
        ic = target / 'app_icon.ico'
        if not ic.exists():
            ic = target / 'docs' / 'app_icon.ico'
        ok1 = make_shortcut(desk, exe, target, ic if ic.exists() else None, '酒诡 AI 桥 - 对抗酒鬼女神的酒诡')
        make_shortcut(start, exe, target, None, '酒诡 AI 桥')
        log('桌面快捷方式：' + ('已创建' if ok1 else '创建失败（可在程序目录手动启动）'))
    log('安装完成。')
    log('启动方式：双击程序或桌面「酒诡AI桥」；进入对局后按 F8 启动 AI 桥。')
    log('提示：对话/过场请由玩家手动操作；游戏需要已安装 UE4SS。')
    if launch:
        subprocess.Popen([str(exe)], cwd=str(target))
    return str(exe)

def run_gui():
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
    root = tk.Tk(); root.title('酒诡 AI 桥 安装程序'); root.geometry('620x480'); root.configure(bg='#f6f7f9'); root.resizable(False, False)
    try:
        root.iconbitmap(default=str(resource_root() / 'app_icon.ico'))
    except Exception: pass
    header = tk.Frame(root, bg='#c62f2f', height=86); header.pack(fill='x'); header.pack_propagate(False)
    tk.Label(header, text='酒诡 AI 桥', fg='white', bg='#c62f2f', font=('Microsoft YaHei UI', 20, 'bold')).pack(anchor='w', padx=22, pady=(12, 0))
    tk.Label(header, text='对抗酒鬼女神的酒诡 · 进程内直读直调 · 不模拟键鼠', fg='#ffe3e3', bg='#c62f2f', font=('Microsoft YaHei UI', 9)).pack(anchor='w', padx=23)
    body = tk.Frame(root, bg='#f6f7f9'); body.pack(fill='both', expand=True, padx=22, pady=14)
    tk.Label(body, text='把 AI 桥安装到本机，并自动同步游戏内的 UE4SS mod。', bg='#f6f7f9', fg='#1f2329', font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w')
    tk.Label(body, text='支持：人机对弈（AI 参谋）/ AI 自动对弈（对抗内置梵）。对话与过场由玩家操作。', bg='#f6f7f9', fg='#666b73', font=('Microsoft YaHei UI', 9), wraplength=560, justify='left').pack(anchor='w', pady=(4, 10))
    row = tk.Frame(body, bg='#f6f7f9'); row.pack(fill='x')
    tk.Label(row, text='安装位置：', bg='#f6f7f9', fg='#333', font=('Microsoft YaHei UI', 9)).pack(side='left')
    pathvar = tk.StringVar(value=str(default_target()))
    entry = tk.Entry(row, textvariable=pathvar, font=('Microsoft YaHei UI', 9), relief='solid', bd=1); entry.pack(side='left', fill='x', expand=True, padx=6)
    def choose():
        d = filedialog.askdirectory(initialdir=str(default_target().parent) if default_target().parent.exists() else str(Path.home()))
        if d: pathvar.set(d)
    tk.Button(row, text='浏览', command=choose, relief='flat', bg='#e8e9ec', padx=8).pack(side='left')
    logbox = tk.Text(body, height=11, bg='#ffffff', fg='#333', relief='solid', bd=1, font=('Microsoft YaHei UI', 9), wrap='word')
    logbox.pack(fill='both', expand=True, pady=(10, 8))
    logbox.insert('end', '点击「安装 / 升级」开始。\n'); logbox.configure(state='disabled')
    def log(s):
        root.after(0, lambda: (logbox.configure(state='normal'), logbox.insert('end', str(s) + '\n'), logbox.see('end'), logbox.configure(state='disabled')))
    btns = tk.Frame(body, bg='#f6f7f9'); btns.pack(fill='x')
    btn_install = tk.Button(btns, text='安装 / 升级', bg='#c62f2f', fg='white', activebackground='#a82626', activeforeground='white', relief='flat', padx=18, pady=7, font=('Microsoft YaHei UI', 10, 'bold'))
    btn_install.pack(side='left')
    btn_launch = tk.Button(btns, text='完成并启动', state='disabled', relief='flat', bg='#e8e9ec', padx=16, pady=7, font=('Microsoft YaHei UI', 10))
    btn_launch.pack(side='left', padx=8)
    btn_close = tk.Button(btns, text='关闭', command=root.destroy, relief='flat', bg='#e8e9ec', padx=16, pady=7, font=('Microsoft YaHei UI', 10))
    btn_close.pack(side='right')
    installed = {'exe': None, 'target': None}
    def do_install():
        btn_install.configure(state='disabled')
        target = Path(pathvar.get().strip() or str(default_target()))
        def work():
            try:
                log('开始安装…')
                exe = install(target, log, shortcuts=True, launch=False)
                installed['exe'] = exe; installed['target'] = target
                log('安装成功！')
                root.after(0, lambda: (btn_launch.configure(state='normal'), btn_install.configure(state='normal', text='重新安装')))
            except Exception as e:
                log('安装失败：' + str(e))
                root.after(0, lambda: (btn_install.configure(state='normal'), messagebox.showerror('安装失败', str(e))))
        threading.Thread(target=work, daemon=True).start()
    btn_install.configure(command=do_install)
    def do_launch():
        if installed['exe']:
            subprocess.Popen([installed['exe']], cwd=installed['target'])
        root.destroy()
    btn_launch.configure(command=do_launch)
    root.mainloop()

def main():
    args = sys.argv[1:]
    silent = '--silent' in args
    target = default_target()
    if '--target' in args:
        try: target = Path(args[args.index('--target') + 1])
        except Exception: pass
    no_shortcut = '--no-shortcut' in args
    no_mod = '--no-mod' in args
    if silent:
        logpath = Path(os.environ.get('TEMP', '.')) / 'dgai_install.log'
        lines = []
        def log(s): lines.append(str(s))
        try:
            install(target, log, shortcuts=not no_shortcut, launch=False, sync_game=not no_mod)
            log('OK')
            code = 0
        except Exception as e:
            log('FAIL: ' + str(e)); code = 1
        try: logpath.write_text('\n'.join(lines), encoding='utf-8')
        except Exception: pass
        sys.exit(code)
    run_gui()

if __name__ == '__main__':
    main()
