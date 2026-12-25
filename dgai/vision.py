# -*- coding: utf-8 -*-
"""通用模型客户端：本地 Ollama 原生 API / OpenAI 兼容 API（含 DeepSeek）。支持文本、JSON、流式与 usage 统计。"""
from __future__ import annotations
import base64, io, json, re, time
from typing import Callable, Optional
import requests
from PIL import Image

class VLMError(RuntimeError):
    pass

def to_jpeg_bytes(img: Image.Image, size=None, quality: int = 88) -> bytes:
    im = img.convert('RGB')
    if size: im = im.resize(size, Image.Resampling.LANCZOS)
    bio = io.BytesIO(); im.save(bio, format='JPEG', quality=quality); return bio.getvalue()

def parse_json_obj(text: str) -> Optional[dict]:
    if not text: return None
    t = text.strip(); t = re.sub(r'^```(?:json)?\s*', '', t, flags=re.I); t = re.sub(r'\s*```$', '', t)
    try:
        v = json.loads(t); return v if isinstance(v, dict) else None
    except Exception: pass
    start = t.find('{')
    while start != -1:
        depth = 0; in_str = False; esc = False
        for i in range(start, len(t)):
            ch = t[i]
            if in_str:
                if esc: esc = False
                elif ch == '\\': esc = True
                elif ch == '"': in_str = False
            else:
                if ch == '"': in_str = True
                elif ch == '{': depth += 1
                elif ch == '}':
                    depth -= 1
                    if depth == 0:
                        try:
                            v = json.loads(t[start:i+1]); return v if isinstance(v, dict) else None
                        except Exception: break
        start = t.find('{', start + 1)
    return None

def as_int(v, default=None):
    if v is None or isinstance(v, bool): return default
    if isinstance(v, (int, float)): return int(round(v))
    if isinstance(v, str):
        m = re.search(r'-?\d+', v.replace('−', '-'))
        if m:
            try: return int(m.group())
            except Exception: return default
    return default

def normalize_openai_base(base: str) -> str:
    b = str(base or '').strip().rstrip('/')
    if b.endswith('/chat/completions'): b = b[:-len('/chat/completions')]
    if b and not re.search(r'/v\d+(?:/|$)', b) and not re.search(r'/api/', b): b += '/v1'
    return b

def estimate_tokens(text: str) -> int:
    return max(1, int(len(str(text or '')) / 2.2))

class ModelClient:
    def __init__(self, cfg_ai: dict, logger: Optional[Callable[[str], None]] = None):
        self.cfg = cfg_ai or {}
        self.provider_original = str(self.cfg.get('provider', 'ollama')).strip().lower()
        if self.provider_original == 'deepseek': self.provider = 'openai'
        elif self.provider_original in ('ollama', 'openai'): self.provider = self.provider_original
        else: self.provider = 'ollama'
        base = str(self.cfg.get('base_url', '') or '').strip()
        if not base:
            base = 'https://api.deepseek.com' if self.provider_original == 'deepseek' else ('http://127.0.0.1:19100' if self.provider == 'ollama' else 'https://api.openai.com/v1')
        if self.provider_original == 'deepseek' and not str(self.cfg.get('base_url', '') or '').strip():
            base = 'https://api.deepseek.com'
        self.base = normalize_openai_base(base) if self.provider == 'openai' else base.rstrip('/')
        self.model = str(self.cfg.get('model', 'qwen3.5:9b')).strip()
        self.api_key = str(self.cfg.get('api_key') or '').strip()
        self.timeout = int(self.cfg.get('timeout_seconds', 240))
        self.log = logger or (lambda s: None)
        self.session = requests.Session()
        self.last_usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0, 'cached_tokens': 0, 'estimated': True}
        self.last_latency = 0.0
        self.request_count = 0

    @property
    def provider_label(self) -> str:
        if self.provider_original == 'deepseek': return 'DeepSeek API'
        return 'OpenAI 兼容 API' if self.provider == 'openai' else '本地 Ollama'

    def _headers(self) -> dict:
        h = {'Content-Type': 'application/json'}
        if self.provider == 'openai' and self.api_key: h['Authorization'] = 'Bearer ' + self.api_key
        return h

    def _post(self, path: str, payload: dict, timeout=None):
        url = self.base + path
        try:
            return self.session.post(url, json=payload, headers=self._headers(), timeout=timeout or self.timeout)
        except requests.exceptions.ConnectionError as e:
            raise VLMError(f'连不上模型服务 {self.base}。本地模型请先启动 Ollama；API 请检查 base_url 和网络。({e.__class__.__name__})')
        except requests.exceptions.Timeout:
            raise VLMError('模型响应超时，请调大 timeout_seconds 或缩短提示词。')

    def _record_usage(self, prompt=0, completion=0, total=None, cached=0, estimated=False):
        prompt = int(prompt or 0); completion = int(completion or 0)
        if total is None: total = prompt + completion
        self.last_usage = {'prompt_tokens': prompt, 'completion_tokens': completion, 'total_tokens': int(total or 0), 'cached_tokens': int(cached or 0), 'estimated': bool(estimated)}

    def estimate_prompt_tokens(self, system: str, user: str) -> int:
        return estimate_tokens(system) + estimate_tokens(user) + 8

    def health(self) -> dict:
        try:
            if self.provider == 'openai':
                r = self.session.get(self.base + '/models', headers=self._headers(), timeout=6)
                if r.status_code != 200: return {'ok': False, 'error': f'HTTP {r.status_code}', 'models': []}
                data = r.json().get('data', []) or []
                names = [m.get('id') for m in data if isinstance(m, dict)]
                ok = (not names) or any(n == self.model or (n or '').split('/')[-1] == self.model.split('/')[-1] for n in names)
                return {'ok': ok, 'models': names, 'error': '' if ok else f'没有找到模型 {self.model}', 'provider': self.provider_label, 'base': self.base, 'model': self.model}
            r = self.session.get(self.base + '/api/tags', timeout=5)
            if r.status_code != 200: return {'ok': False, 'error': f'HTTP {r.status_code}', 'models': []}
            names = [m.get('name') for m in r.json().get('models', []) if isinstance(m, dict)]
            ok = any(n == self.model or (n or '').split(':')[0] == self.model.split(':')[0] for n in names)
            return {'ok': ok, 'models': names, 'error': '' if ok else f'没有找到模型 {self.model}', 'provider': self.provider_label, 'base': self.base, 'model': self.model}
        except Exception as e:
            return {'ok': False, 'error': str(e)[:160], 'models': []}

    def list_models(self) -> list:
        return list(self.health().get('models') or [])

    def _chat_raw_openai(self, system: str, user: str, images: list[bytes], max_predict: Optional[int], fmt: bool, temperature=None) -> str:
        content = [{'type': 'text', 'text': user}]
        for b in images: content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(b).decode('ascii')}})
        messages = ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': content if images else user}]
        temp = float(self.cfg.get('temperature', 0.2) if temperature is None else temperature)
        payload = {'model': self.model, 'messages': messages, 'temperature': temp, 'max_tokens': int(max_predict or self.cfg.get('planner_max_predict', 400)), 'stream': False}
        t0 = time.time(); r = None
        for attempt in range(2):
            p = dict(payload)
            if fmt: p['response_format'] = {'type': 'json_object'}
            r = self._post('/chat/completions', p)
            if r.status_code == 400 and fmt and attempt == 0: continue
            break
        if r is None or r.status_code != 200:
            raise VLMError(f'模型接口返回 {getattr(r, "status_code", "?")}: {getattr(r, "text", "")[:400]}')
        j = r.json(); msg = ((j.get('choices') or [{}])[0].get('message') or {})
        text = msg.get('content') or ''
        if isinstance(text, list): text = ''.join(part.get('text', '') for part in text if isinstance(part, dict))
        u = j.get('usage') or {}
        cached = ((u.get('prompt_tokens_details') or {}).get('cached_tokens') or u.get('prompt_cache_hit_tokens') or 0)
        self._record_usage(u.get('prompt_tokens', 0), u.get('completion_tokens', 0), u.get('total_tokens', None), cached, estimated=not bool(u))
        self.last_latency = round(time.time() - t0, 2); self.request_count += 1
        self.log(f'[模型] {self.last_latency}s, {self.last_usage.get("completion_tokens", "?")} tokens, {len(text)} chars')
        return text

    def _chat_raw_ollama(self, system: str, user: str, images: list[bytes], max_predict: Optional[int], fmt: bool, temperature=None) -> str:
        msg = {'role': 'user', 'content': user}
        if images: msg['images'] = [base64.b64encode(b).decode('ascii') for b in images]
        temp = float(self.cfg.get('temperature', 0.2) if temperature is None else temperature)
        payload = {'model': self.model, 'stream': False, 'think': False,
                   'messages': ([{'role': 'system', 'content': system}] if system else []) + [msg],
                   'options': {'temperature': temp, 'num_predict': int(max_predict or self.cfg.get('planner_max_predict', 400))}}
        if fmt: payload['format'] = 'json'
        t0 = time.time(); r = self._post('/api/chat', payload)
        if r.status_code != 200: raise VLMError(f'模型接口返回 {r.status_code}: {r.text[:300]}')
        j = r.json(); content = (j.get('message') or {}).get('content') or ''
        self._record_usage(j.get('prompt_eval_count', 0), j.get('eval_count', 0), None, 0, estimated=not j.get('eval_count'))
        self.last_latency = round(time.time() - t0, 2); self.request_count += 1
        self.log(f'[模型] {self.last_latency}s, {j.get("eval_count")} tokens, {len(content)} chars')
        return content

    def _chat_raw(self, system: str, user: str, images=None, max_predict=None, fmt: bool = False, temperature=None) -> str:
        images = images or []
        if self.provider == 'openai': return self._chat_raw_openai(system, user, images, max_predict, fmt, temperature)
        return self._chat_raw_ollama(system, user, images, max_predict, fmt, temperature)

    def chat_json(self, system: str, user: str, images: Optional[list[bytes]] = None, max_predict: Optional[int] = None, fmt: bool = True) -> dict:
        text = self._chat_raw(system, user, images=images or [], max_predict=max_predict, fmt=fmt, temperature=self.cfg.get('temperature', 0.2))
        obj = parse_json_obj(text)
        if obj is None: raise VLMError('模型没有返回可解析的 JSON：' + text[:200])
        return obj

    def chat_text(self, system: str, user: str, max_predict: Optional[int] = None, temperature=None, max_tokens: Optional[int] = None) -> str:
        mp = max_tokens or max_predict or self.cfg.get('planner_max_predict', 360)
        return self._chat_raw(system, user, images=[], max_predict=mp, fmt=False, temperature=self.cfg.get('temperature', 0.2) if temperature is None else temperature)

    def stream_chat(self, system: str, user: str, on_delta: Callable[[str], None], max_predict: Optional[int] = None):
        t0 = time.time(); chunks = []
        if self.provider == 'openai':
            payload = {'model': self.model, 'stream': True, 'messages': ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': user}], 'temperature': float(self.cfg.get('temperature', 0.2)), 'max_tokens': int(max_predict or self.cfg.get('planner_max_predict', 700))}
            try:
                with self.session.post(self.base + '/chat/completions', json=payload, headers=self._headers(), stream=True, timeout=self.timeout) as r:
                    if r.status_code != 200: raise VLMError(f'模型接口返回 {r.status_code}: {r.text[:300]}')
                    for line in r.iter_lines(decode_unicode=True):
                        if not line or not line.startswith('data:'): continue
                        data = line[5:].strip()
                        if data == '[DONE]': break
                        try: j = json.loads(data)
                        except Exception: continue
                        piece = (((j.get('choices') or [{}])[0].get('delta') or {}).get('content')) or ''
                        if piece: chunks.append(piece); on_delta(piece)
            except VLMError: raise
            except Exception as e: raise VLMError(f'流式模型请求失败: {e.__class__.__name__}: {e}')
            text = ''.join(chunks); self.log(f'[模型] 流式 {round(time.time()-t0, 1)}s, {len(text)} chars'); return text
        payload = {'model': self.model, 'stream': True, 'think': False, 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}], 'options': {'temperature': float(self.cfg.get('temperature', 0.2)), 'num_predict': int(max_predict or self.cfg.get('planner_max_predict', 700))}}
        try:
            with self.session.post(self.base + '/api/chat', json=payload, stream=True, timeout=self.timeout) as r:
                if r.status_code != 200: raise VLMError(f'模型接口返回 {r.status_code}: {r.text[:300]}')
                r.encoding = 'utf-8'
                for line in r.iter_lines(decode_unicode=True):
                    if not line: continue
                    try: j = json.loads(line)
                    except Exception: continue
                    piece = (j.get('message') or {}).get('content') or ''
                    if piece: chunks.append(piece); on_delta(piece)
                    if j.get('done'): break
        except VLMError: raise
        except Exception as e: raise VLMError(f'流式模型请求失败: {e.__class__.__name__}: {e}')
        text = ''.join(chunks); self.log(f'[模型] 规划 {round(time.time()-t0, 1)}s, {len(text)} chars'); return text

OllamaClient = ModelClient
