# -*- coding: utf-8 -*-
"""通用模型客户端：支持本地 Ollama 原生 API 与 OpenAI 兼容 API（视觉+文本）。"""
from __future__ import annotations
import base64, io, json, re, time
from typing import Any, Callable, Optional
import requests
from PIL import Image

class VLMError(RuntimeError):
    pass

def to_jpeg_bytes(img: Image.Image, size=None, quality: int = 88) -> bytes:
    im = img.convert('RGB')
    if size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    bio = io.BytesIO()
    im.save(bio, format='JPEG', quality=quality)
    return bio.getvalue()

def parse_json_obj(text: str) -> Optional[dict]:
    if not text:
        return None
    t = text.strip()
    t = re.sub(r'^```(?:json)?\s*', '', t, flags=re.I)
    t = re.sub(r'\s*```$', '', t)
    try:
        v = json.loads(t)
        return v if isinstance(v, dict) else None
    except Exception:
        pass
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
                            v = json.loads(t[start:i+1])
                            return v if isinstance(v, dict) else None
                        except Exception:
                            break
        start = t.find('{', start + 1)
    return None

def as_int(v, default=None):
    if v is None or isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return int(round(v))
    if isinstance(v, str):
        m = re.search(r'-?\d+', v.replace('−', '-'))
        if m:
            try: return int(m.group())
            except Exception: return default
    return default

def normalize_openai_base(base: str) -> str:
    b = str(base or '').strip().rstrip('/')
    if b.endswith('/chat/completions'):
        b = b[:-len('/chat/completions')]
    # 用户通常只填 https://host 或 https://host/v1；补上 /v1。
    if b and not re.search(r'/v\d+(?:/|$)', b) and not re.search(r'/api/', b):
        b += '/v1'
    return b

class ModelClient:
    def __init__(self, cfg_ai: dict, logger: Optional[Callable[[str], None]] = None):
        self.cfg = cfg_ai
        self.provider = str(cfg_ai.get('provider', 'ollama')).strip().lower()
        if self.provider not in ('ollama', 'openai'):
            self.provider = 'ollama'
        base = str(cfg_ai.get('base_url', 'http://127.0.0.1:19100')).strip()
        self.base = normalize_openai_base(base) if self.provider == 'openai' else base.rstrip('/')
        self.model = str(cfg_ai.get('model', 'qwen3.5:9b')).strip()
        self.api_key = str(cfg_ai.get('api_key') or '').strip()
        self.timeout = int(cfg_ai.get('timeout_seconds', 240))
        self.log = logger or (lambda s: None)
        self.session = requests.Session()

    @property
    def provider_label(self) -> str:
        return 'OpenAI 兼容 API' if self.provider == 'openai' else '本地 Ollama'

    def _headers(self) -> dict:
        h = {'Content-Type': 'application/json'}
        if self.provider == 'openai' and self.api_key:
            h['Authorization'] = 'Bearer ' + self.api_key
        return h

    def _post(self, path: str, payload: dict, timeout=None):
        url = self.base + path
        try:
            return self.session.post(url, json=payload, headers=self._headers(), timeout=timeout or self.timeout)
        except requests.exceptions.ConnectionError as e:
            raise VLMError(f'连不上模型服务 {self.base}。本地模型请先启动 Ollama；API 请检查 base_url 和网络。({e.__class__.__name__})')
        except requests.exceptions.Timeout:
            raise VLMError('模型响应超时，可以降低视觉分辨率、缩短提示词或调大 timeout_seconds。')

    def health(self) -> dict:
        try:
            if self.provider == 'openai':
                r = self.session.get(self.base + '/models', headers=self._headers(), timeout=5)
                if r.status_code != 200:
                    return {'ok': False, 'error': f'HTTP {r.status_code}'}
                data = r.json().get('data', [])
                names = [m.get('id') for m in data]
                ok = (not names) or any(n == self.model or (n or '').split('/')[-1] == self.model.split('/')[-1] for n in names)
                return {'ok': ok, 'models': names, 'error': '' if ok else f'没有找到模型 {self.model}'}
            r = self.session.get(self.base + '/api/tags', timeout=4)
            if r.status_code != 200:
                return {'ok': False, 'error': f'HTTP {r.status_code}'}
            names = [m.get('name') for m in r.json().get('models', [])]
            ok = any(n == self.model or (n or '').split(':')[0] == self.model.split(':')[0] for n in names)
            return {'ok': ok, 'models': names, 'error': '' if ok else f'没有找到模型 {self.model}'}
        except Exception as e:
            return {'ok': False, 'error': str(e)[:160]}

    def _chat_json_openai(self, system: str, user: str, images: list[bytes], max_predict: Optional[int], fmt: bool) -> dict:
        content = [{'type': 'text', 'text': user}]
        for b in images:
            content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(b).decode('ascii')}})
        messages = ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': content if images else user}]
        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': float(self.cfg.get('temperature', 0.2)),
            'max_tokens': int(max_predict or self.cfg.get('vision_max_predict', 400)),
            'stream': False,
        }
        t0 = time.time()
        r = None
        for attempt in range(2):
            p = dict(payload)
            if fmt:
                p['response_format'] = {'type': 'json_object'}
            r = self._post('/chat/completions', p)
            if r.status_code == 400 and fmt and attempt == 0:
                # 有些兼容端点不支持 response_format，去掉后重试一次。
                continue
            break
        if r is None or r.status_code != 200:
            body = r.text[:400] if r is not None else ''
            raise VLMError(f'模型接口返回 {getattr(r, "status_code", "?")}: {body}')
        j = r.json()
        msg = ((j.get('choices') or [{}])[0].get('message') or {})
        content_txt = msg.get('content') or ''
        if isinstance(content_txt, list):
            content_txt = ''.join(part.get('text', '') for part in content_txt if isinstance(part, dict))
        usage = j.get('usage') or {}
        self.log(f'[模型] {round(time.time()-t0, 1)}s, {usage.get("completion_tokens", "?")} tokens, {len(content_txt)} chars')
        obj = parse_json_obj(content_txt)
        if obj is None:
            raise VLMError('模型没有返回可解析的 JSON：' + content_txt[:200])
        return obj

    def chat_json(self, system: str, user: str, images: Optional[list[bytes]] = None,
                  max_predict: Optional[int] = None, fmt: bool = True) -> dict:
        images = images or []
        if self.provider == 'openai':
            return self._chat_json_openai(system, user, images, max_predict, fmt)
        msg = {'role': 'user', 'content': user}
        if images:
            msg['images'] = [base64.b64encode(b).decode('ascii') for b in images]
        payload = {
            'model': self.model,
            'stream': False,
            'think': False,
            'messages': ([{'role': 'system', 'content': system}] if system else []) + [msg],
            'options': {'temperature': float(self.cfg.get('temperature', 0.2)),
                        'num_predict': int(max_predict or self.cfg.get('vision_max_predict', 400))},
        }
        if fmt:
            payload['format'] = 'json'
        t0 = time.time()
        r = self._post('/api/chat', payload)
        if r.status_code != 200:
            raise VLMError(f'模型接口返回 {r.status_code}: {r.text[:300]}')
        j = r.json()
        content = (j.get('message') or {}).get('content') or ''
        self.log(f'[模型] {round(time.time()-t0, 1)}s, {j.get("eval_count")} tokens, {len(content)} chars')
        obj = parse_json_obj(content)
        if obj is None:
            raise VLMError('模型没有返回可解析的 JSON：' + content[:200])
        return obj

    def stream_chat(self, system: str, user: str, on_delta: Callable[[str], None],
                    max_predict: Optional[int] = None):
        t0 = time.time(); chunks = []
        if self.provider == 'openai':
            payload = {'model': self.model, 'stream': True,
                       'messages': ([{'role': 'system', 'content': system}] if system else []) + [{'role': 'user', 'content': user}],
                       'temperature': float(self.cfg.get('temperature', 0.2)),
                       'max_tokens': int(max_predict or self.cfg.get('planner_max_predict', 700))}
            try:
                with self.session.post(self.base + '/chat/completions', json=payload, headers=self._headers(), stream=True, timeout=self.timeout) as r:
                    if r.status_code != 200:
                        raise VLMError(f'模型接口返回 {r.status_code}: {r.text[:300]}')
                    for line in r.iter_lines(decode_unicode=True):
                        if not line or not line.startswith('data:'):
                            continue
                        data = line[5:].strip()
                        if data == '[DONE]': break
                        try:
                            j = json.loads(data)
                        except Exception:
                            continue
                        piece = (((j.get('choices') or [{}])[0].get('delta') or {}).get('content')) or ''
                        if piece:
                            chunks.append(piece); on_delta(piece)
            except VLMError:
                raise
            except Exception as e:
                raise VLMError(f'流式模型请求失败: {e.__class__.__name__}: {e}')
            text = ''.join(chunks)
            self.log(f'[模型] 流式 {round(time.time()-t0, 1)}s, {len(text)} chars')
            return text
        payload = {
            'model': self.model, 'stream': True, 'think': False,
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
            'options': {'temperature': float(self.cfg.get('temperature', 0.2)),
                        'num_predict': int(max_predict or self.cfg.get('planner_max_predict', 700))},
        }
        try:
            with self.session.post(self.base + '/api/chat', json=payload, stream=True, timeout=self.timeout) as r:
                if r.status_code != 200:
                    raise VLMError(f'模型接口返回 {r.status_code}: {r.text[:300]}')
                r.encoding = 'utf-8'
                for line in r.iter_lines(decode_unicode=True):
                    if not line:
                        continue
                    try:
                        j = json.loads(line)
                    except Exception:
                        continue
                    piece = (j.get('message') or {}).get('content') or ''
                    if piece:
                        chunks.append(piece); on_delta(piece)
                    if j.get('done'):
                        break
        except VLMError:
            raise
        except Exception as e:
            raise VLMError(f'流式模型请求失败: {e.__class__.__name__}: {e}')
        text = ''.join(chunks)
        self.log(f'[模型] 规划 {round(time.time()-t0, 1)}s, {len(text)} chars')
        return text

# 兼容旧名字
OllamaClient = ModelClient
