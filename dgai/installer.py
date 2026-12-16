# -*- coding: utf-8 -*-
"""把 DGAIBridge Lua mod 安装/热重载到游戏，并检查 UE4SS 设置。"""
from __future__ import annotations
import os, re, shutil, subprocess, sys, time
from pathlib import Path

def resource_root() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(getattr(sys, '_MEIPASS', Path(sys.executable).resolve().parent))
    return Path(__file__).resolve().parent.parent

MOD_SRC = resource_root() / 'mods' / 'DGAIBridge' / 'Scripts' / 'main.lua'

def find_game_dir(cfg: dict | None = None) -> Path | None:
    cands = []
    if cfg:
        d = cfg.get('game', {}).get('install_dir')
        if d:
            cands.append(Path(d))
    cands += [
        Path(r'D:\Program Files (x86)\Steam\steamapps\common\PUKEY_GODDESS_SHOT_TRICK\PUKEY_GODDESS_SHOT_TRICK'),
        Path(r'C:\Program Files (x86)\Steam\steamapps\common\PUKEY_GODDESS_SHOT_TRICK\PUKEY_GODDESS_SHOT_TRICK'),
        Path(r'E:\Steam\steamapps\common\PUKEY_GODDESS_SHOT_TRICK\PUKEY_GODDESS_SHOT_TRICK'),
    ]
    for base in cands:
        win64 = base / 'Binaries' / 'Win64'
        if (base / 'PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe').is_file() or (win64 / 'ue4ss').is_dir():
            return base
    return None

def ensure_mod(cfg: dict | None = None, force: bool = True) -> dict:
    game = find_game_dir(cfg or {})
    if not game:
        raise RuntimeError('找不到游戏目录 PUKEY_GODDESS_SHOT_TRICK；请在 config.json 的 game.install_dir 填写游戏根目录（含 Binaries\\Win64 的那一层）。')
    win64 = game / 'Binaries' / 'Win64'
    ue4ss = win64 / 'ue4ss'
    if not ue4ss.is_dir():
        raise RuntimeError('游戏目录下没有 UE4SS。请先用 UE4SS 安装器把 UE4SS 装到 Binaries\\Win64，再启动一次游戏。')
    mod_dir = ue4ss / 'Mods' / 'DGAIBridge' / 'Scripts'
    mod_dir.mkdir(parents=True, exist_ok=True)
    dst = mod_dir / 'main.lua'
    src = MOD_SRC
    if not src.exists():
        raise RuntimeError('找不到工作区 mod 源文件：' + str(src))
    shutil.copyfile(src, dst)
    # mods.txt：UE4SS 以无 BOM UTF-8 读取；确保 DGAIBridge 在最前面且没有重复
    mods_txt = ue4ss / 'Mods' / 'mods.txt'
    lines = []
    if mods_txt.exists():
        raw = mods_txt.read_bytes()
        if raw.startswith(b'\xef\xbb\xbf'):
            raw = raw[3:]
        lines = [l for l in raw.decode('utf-8', errors='ignore').splitlines() if l.strip() and not l.strip().startswith('DGAIBridge')]
    lines.insert(0, 'DGAIBridge : 1')
    mods_txt.write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    # settings.ini：开启 Lua 热重载（只改需要的两项）
    settings = ue4ss / 'UE4SS-settings.ini'
    changed = []
    if settings.exists():
        raw = settings.read_bytes()
        txt = raw.decode('utf-8-sig', errors='replace')
        def setopt(txt, key, val):
            nonlocal changed
            pat = re.compile(r'^\s*' + re.escape(key) + r'\s*=\s*([^\r\n#;]*).*$', re.M)
            m = pat.search(txt)
            if m:
                if m.group(1).strip() == val:
                    return txt
                new = pat.sub(key + '=' + val, txt)
            else:
                new = txt.rstrip('\n') + '\n' + key + '=' + val + '\n'
            if new != txt:
                changed.append(key)
            return new
        txt = setopt(txt, 'EnableHotReloadSystem', '1')
        txt = setopt(txt, 'EnableAutoReloadingLuaMods', '1')
        settings.write_bytes(txt.encode('utf-8'))
    return {'game_dir': str(game), 'mod_dst': str(dst), 'ue4ss_dir': str(ue4ss), 'settings_changed': changed,
            'restart_needed': bool(changed and 'EnableHotReloadSystem' in changed)}

def copy_mod() -> dict:
    return ensure_mod(None, force=True) if False else ensure_mod(load_cfg_for_install(), True)

def load_cfg_for_install() -> dict:
    try:
        from .bridge import load_config
        return load_config()
    except Exception:
        return {}

def game_running(process_hint: str = 'PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe') -> bool:
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ' + process_hint, '/NH'], capture_output=True, text=True, timeout=5, errors='ignore').stdout
        return 'PUKEY' in out.upper()
    except Exception:
        return False

def launch_game(cfg: dict | None = None) -> None:
    appid = str((cfg or {}).get('game', {}).get('steam_appid', '4150720'))
    os.startfile('steam://rungameid/' + appid)

if __name__ == '__main__':
    import json, sys
    try:
        cfg = load_cfg_for_install()
        res = ensure_mod(cfg, force=True)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        if res.get('restart_needed'):
            print('已开启 UE4SS 热重载设置：请重启一次游戏。')
        else:
            print('Lua mod 已同步。若游戏正在运行，UE4SS 会在 2-4 秒内自动热重载。')
    except Exception as e:
        print('安装/同步失败：' + str(e))
        sys.exit(1)
