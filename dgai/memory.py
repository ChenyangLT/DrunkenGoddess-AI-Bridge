# -*- coding: utf-8 -*-
"""Long-term cross-battle memory for the player-side and goddess-side AI."""
from __future__ import annotations
import json, os, threading, time, uuid
from pathlib import Path
from typing import Optional

def _now(): return time.strftime('%Y-%m-%d %H:%M:%S')

def default_memory_path() -> Path:
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'DGAI'
    base.mkdir(parents=True, exist_ok=True)
    return base / 'memory.json'

class MemoryStore:
    def __init__(self, path: Optional[Path | str] = None):
        self.path = Path(path) if path else default_memory_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.data = {'version': 1, 'summary': '', 'facts': [], 'games': []}
        self.load()

    def load(self):
        with self.lock:
            try:
                if self.path.exists():
                    d = json.loads(self.path.read_text(encoding='utf-8'))
                    if isinstance(d, dict):
                        self.data.update(d)
                self.data.setdefault('summary', '')
                self.data.setdefault('facts', [])
                self.data.setdefault('games', [])
            except Exception:
                pass

    def save(self):
        with self.lock:
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding='utf-8')
            os.replace(tmp, self.path)

    # ---- facts ----
    def add_fact(self, text: str, kind: str = 'note', pinned: bool = False, side: str = '') -> str:
        text = ' '.join(str(text or '').split())
        if not text: return ''
        with self.lock:
            for f in self.data['facts']:
                if f.get('text') == text and not pinned:
                    return f.get('id', '')
            fid = uuid.uuid4().hex[:8]
            self.data['facts'].append({'id': fid, 'text': text[:500], 'kind': kind, 'pinned': bool(pinned), 'side': side, 'created': _now(), 'uses': 0})
            if len(self.data['facts']) > 80:
                self._prune_locked()
            self.save()
            return fid

    def _prune_locked(self):
        pinned = [f for f in self.data['facts'] if f.get('pinned')]
        rest = [f for f in self.data['facts'] if not f.get('pinned')]
        if len(rest) > 60:
            old = rest[:-60]
            recent = rest[-60:]
            snippet = '；'.join(f.get('text', '') for f in old[-8:])[:400]
            if snippet:
                s = (self.data.get('summary', '') + ' ' + snippet).strip()
                self.data['summary'] = s[-1800:]
            self.data['facts'] = pinned + recent

    def update_fact(self, fid: str, text: Optional[str] = None, pinned: Optional[bool] = None) -> bool:
        with self.lock:
            for f in self.data['facts']:
                if f.get('id') == fid:
                    if text is not None: f['text'] = str(text).strip()[:500]
                    if pinned is not None: f['pinned'] = bool(pinned)
                    f['edited'] = _now(); self.save(); return True
        return False

    def delete_fact(self, fid: str) -> bool:
        with self.lock:
            before = len(self.data['facts'])
            self.data['facts'] = [f for f in self.data['facts'] if f.get('id') != fid]
            if len(self.data['facts']) != before: self.save(); return True
        return False

    def clear(self, keep_pinned: bool = True):
        with self.lock:
            if keep_pinned:
                self.data['facts'] = [f for f in self.data['facts'] if f.get('pinned')]
                self.data['games'] = []
            else:
                self.data = {'version': 1, 'summary': '', 'facts': [], 'games': []}
            self.save()

    def set_summary(self, text: str):
        with self.lock:
            self.data['summary'] = str(text or '').strip()[:2500]; self.save()

    def record_game(self, result: str, summary: str, stats: Optional[dict] = None, side: str = ''):
        with self.lock:
            g = {'ts': _now(), 'result': result, 'summary': str(summary or '')[:600], 'stats': stats or {}, 'side': side}
            self.data['games'].append(g)
            self.data['games'] = self.data['games'][-60:]
            if summary:
                self.add_fact(f'上一局（{result}）：{g["summary"]}', kind='game', side=side)
            self.save()

    def prompt_context(self, max_chars: int = 1600) -> str:
        with self.lock:
            parts = []
            s = str(self.data.get('summary') or '').strip()
            if s: parts.append('长期摘要：' + s)
            pinned = [f.get('text') for f in self.data['facts'] if f.get('pinned')]
            if pinned: parts.append('玩家固定记忆：' + '；'.join(pinned))
            recent = [f.get('text') for f in self.data['facts'] if not f.get('pinned')][-10:]
            if recent: parts.append('最近对局记忆：' + '；'.join(recent))
            games = self.data.get('games') or []
            if games:
                tail = games[-5:]
                parts.append('最近战绩：' + '；'.join(f"{g.get('result')}({g.get('ts','')[-5:]})" for g in tail))
            txt = '\n'.join(parts)
            return txt[-max_chars:] if len(txt) > max_chars else txt

    def maybe_compress(self, client=None) -> bool:
        """Compress older unpinned facts when memory grows. Uses model if provided and reachable, otherwise heuristic."""
        with self.lock:
            facts = self.data['facts']
            unpinned = [f for f in facts if not f.get('pinned')]
            if len(unpinned) <= 24:
                return False
            old, keep = unpinned[:-16], unpinned[-16:]
            joined = '\n'.join(f.get('text', '') for f in old)
            summary_new = ''
            if client is not None:
                try:
                    system = '你是记忆压缩器。把下面的旧对局/操作记忆压缩为不超过300字的中文要点，保留通用策略教训和玩家偏好，不要编造。只输出压缩文本。'
                    txt = client.chat_text(system, joined[-6000:], max_predict=400)
                    summary_new = (txt or '').strip()[:1200]
                except Exception:
                    summary_new = ''
            if not summary_new:
                summary_new = '；'.join(f.get('text', '') for f in old[-8:])[:500]
            self.data['summary'] = ((self.data.get('summary', '') + ' ' + summary_new).strip())[-2000:]
            pinned = [f for f in facts if f.get('pinned')]
            self.data['facts'] = pinned + keep
            self.save()
            return True
