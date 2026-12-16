# -*- coding: utf-8 -*-
"""文件 IPC：与 UE4SS Lua mod (DGAIBridge) 通信，不模拟任何键鼠输入。"""
from __future__ import annotations
import json, os, sys, time, threading
from pathlib import Path
from typing import Any, Callable, Optional

IPC_DIR = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'DGAI'
STATE_FILE = IPC_DIR / 'state.json'
CMD_FILE = IPC_DIR / 'commands.txt'
LUA_LOG = IPC_DIR / 'lua.log'

def app_root() -> Path:
    """安装版（PyInstaller）下配置/数据放在 exe 同目录；源码运行时为仓库根目录。"""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent

class BridgeError(RuntimeError):
    pass

class GameBridge:
    def __init__(self, ipc_dir: Path | None = None):
        global IPC_DIR, STATE_FILE, CMD_FILE, LUA_LOG
        if ipc_dir is not None:
            IPC_DIR = Path(ipc_dir)
            STATE_FILE = IPC_DIR / 'state.json'
            CMD_FILE = IPC_DIR / 'commands.txt'
            LUA_LOG = IPC_DIR / 'lua.log'
        self._send_lock = threading.Lock()

    def read_state(self) -> Optional[dict]:
        try:
            st = json.loads(STATE_FILE.read_text(encoding='utf-8'))
            if isinstance(st, dict):
                st['_age'] = round(max(0.0, time.time() - float(st.get('ts', 0))), 2)
                return st
        except Exception:
            return None
        return None

    def is_alive(self, max_age: float = 3.0) -> bool:
        st = self.read_state()
        return bool(st and st.get('_age', 99) <= max_age and st.get('ok'))

    def send(self, command: str) -> None:
        """写的必须是 UTF-8 无 BOM；Lua 端每 250ms 读取并清空 commands.txt。"""
        command = command.replace('\r', '').replace('\n', ' ').strip()
        if not command:
            return
        with self._send_lock:
            IPC_DIR.mkdir(parents=True, exist_ok=True)
            # 重试直到文件被 Lua 消费，避免多个命令互相覆盖导致丢失。
            for _ in range(80):
                try:
                    CMD_FILE.write_bytes((command + '\n').encode('utf-8'))
                    deadline = time.time() + 2.0
                    while time.time() < deadline:
                        if not CMD_FILE.exists() or CMD_FILE.stat().st_size == 0:
                            return
                        time.sleep(0.05)
                    # 没被消费，认为 Lua 未就绪；保留文件等待下一次
                    raise BridgeError('游戏桥未接收命令（mod 未加载或已暂停）。请确认游戏对局已开始并等待 2 秒。')
                except PermissionError:
                    time.sleep(0.05)
            raise BridgeError('无法写入 commands.txt')

    def log_tail(self, lines: int = 20) -> str:
        try:
            t = LUA_LOG.read_text(encoding='utf-8', errors='replace').splitlines()
            return '\n'.join(t[-lines:])
        except Exception:
            return ''

    def wait_state(self, predicate: Callable[[dict], bool], timeout: float = 12.0,
                   poll: float = 0.12, min_age: float = 0.0) -> Optional[dict]:
        deadline = time.time() + timeout
        while time.time() < deadline:
            st = self.read_state()
            if st and st.get('_age', 99) <= 2.5 and (min_age <= 0 or st.get('_age', 0) <= min_age) and predicate(st):
                return st
            time.sleep(poll)
        return None

def load_config(path: str | Path = 'config.json') -> dict:
    p = Path(path)
    if not p.is_absolute():
        p = app_root() / p
    cfg = {
        'ai': {'provider': 'ollama', 'base_url': 'http://127.0.0.1:19100', 'model': 'qwen3.5:9b',
               'api_key': '', 'temperature': 0.2, 'planner_max_predict': 600, 'timeout_seconds': 240},
        'panel': {'placement': 'independent', 'side': 'right', 'topmost': True, 'independent_width': 620},
        'game': {'window_titles': ['酒鬼女神的酒诡'], 'steam_appid': '4150720'},
        'ui': {'default_mode': 'human'},
    }
    cfg['ai'].setdefault('provider', 'ollama')
    try:
        user = json.loads(p.read_text(encoding='utf-8'))
    except Exception:
        user = {}
    for section, defaults in cfg.items():
        vals = user.get(section) if isinstance(user.get(section), dict) else {}
        defaults.update({k: v for k, v in vals.items() if k in defaults})
    if cfg['panel'].get('placement') in ('auto', '', None):
        cfg['panel']['placement'] = 'independent'
    cfg['ollama_launcher'] = user.get('ollama_launcher', '')
    return cfg

def save_config(cfg: dict, path: str | Path = 'config.json') -> None:
    p = Path(path)
    if not p.is_absolute():
        p = app_root() / p
    try:
        old = json.loads(p.read_text(encoding='utf-8'))
    except Exception:
        old = {}
    for section in ('ai', 'panel', 'game'):
        old[section] = cfg.get(section, {})
    old['ui'] = cfg.get('ui', {})
    old['ollama_launcher'] = cfg.get('ollama_launcher', '')
    p.write_text(json.dumps(old, ensure_ascii=False, indent=2), encoding='utf-8')
