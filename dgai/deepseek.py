# -*- coding: utf-8 -*-
"""DeepSeek balance and peak/off-peak (discount) helpers."""
from __future__ import annotations
import datetime as _dt, json, re, urllib.request, urllib.error
from typing import Optional

TZ = _dt.timezone(_dt.timedelta(hours=8))  # China Standard Time, no DST

DEFAULT_RULES = {
    'peak_weekdays': [1, 2, 3, 4, 5],
    'peak_windows': [['09:00', '12:00'], ['14:00', '18:00']],
    'holidays': [],  # editable YYYY-MM-DD list; legal holidays are off-peak all day
    'discount': 0.5,
    'policy': 'display',  # display | auto | confirm
    'auto_query_balance': True,
}

def normalize_rules(rules: Optional[dict]) -> dict:
    out = dict(DEFAULT_RULES)
    if isinstance(rules, dict):
        for k in out:
            if k in rules and rules[k] is not None:
                out[k] = rules[k]
    try: out['peak_weekdays'] = sorted({int(x) for x in out['peak_weekdays']})
    except Exception: out['peak_weekdays'] = [1, 2, 3, 4, 5]
    wins = []
    for w in (out.get('peak_windows') or []):
        try:
            a, b = str(w[0]), str(w[1])
            if len(a) == 4 and ':' not in a: a = a[:2] + ':' + a[2:]
            if len(b) == 4 and ':' not in b: b = b[:2] + ':' + b[2:]
            wins.append([a, b])
        except Exception: pass
    out['peak_windows'] = wins
    out['holidays'] = [str(x) for x in (out.get('holidays') or [])]
    if out.get('policy') not in ('display', 'auto', 'confirm'): out['policy'] = 'display'
    try: out['discount'] = float(out.get('discount', 0.5))
    except Exception: out['discount'] = 0.5
    out['auto_query_balance'] = bool(out.get('auto_query_balance', True))
    return out

def _minutes(hhmm: str) -> int:
    h, m = str(hhmm).split(':'); return int(h) * 60 + int(m)

def _peak_on_date(d: _dt.date, rules: dict) -> bool:
    if d.isoweekday() not in rules['peak_weekdays']: return False
    if d.strftime('%Y-%m-%d') in set(rules.get('holidays') or []): return False
    return bool(rules.get('peak_windows'))

def _is_peak_at(dt: _dt.datetime, rules: dict) -> bool:
    if not _peak_on_date(dt.date(), rules): return False
    mins = dt.hour * 60 + dt.minute
    for a, b in rules['peak_windows']:
        if _minutes(a) <= mins < _minutes(b): return True
    return False

def peak_status(rules: Optional[dict] = None, now: Optional[_dt.datetime] = None) -> dict:
    rules = normalize_rules(rules)
    if now is None: now = _dt.datetime.now(TZ)
    elif isinstance(now, (int, float)): now = _dt.datetime.fromtimestamp(now, TZ)
    elif not isinstance(now, _dt.datetime): now = _dt.datetime.now(TZ)
    elif now.tzinfo is None: now = now.replace(tzinfo=TZ)
    else: now = now.astimezone(TZ)
    cur = _is_peak_at(now, rules)
    # scan forward minute by minute (max 14 days) for the next flip
    step = _dt.timedelta(minutes=1)
    t = now.replace(second=0, microsecond=0)
    flip = None
    for _ in range(60 * 24 * 14 + 2):
        t = t + step
        if _is_peak_at(t, rules) != cur:
            flip = t; break
    label = '高峰时段' if cur else ('闲时 · 五折' if rules.get('discount', 0.5) < 1 else '闲时')
    seconds = max(0, int((flip - now).total_seconds())) if flip else None
    return {
        'is_peak': cur, 'label': label, 'now': now.strftime('%Y-%m-%d %H:%M'),
        'next_change': flip.strftime('%m-%d %H:%M') if flip else '',
        'next_time': flip.strftime('%H:%M') if flip else '',
        'next_label': ('高峰' if flip and _is_peak_at(flip, rules) else ('闲时' if flip else '')),
        'seconds_to_change': seconds,
        'countdown': format_countdown(seconds),
        'discount': rules.get('discount', 0.5), 'policy': rules.get('policy', 'display'),
        'weekday': now.isoweekday(), 'rules': rules,
    }

def format_countdown(seconds) -> str:
    if seconds is None: return '—'
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600); m, s = divmod(rem, 60)
    if h >= 24: return f'{h // 24}天{h % 24}小时'
    if h > 0: return f'{h}小时{m:02d}分'
    return f'{m}分{s:02d}秒'

def is_deepseek_ai(cfg_ai: dict) -> bool:
    if not isinstance(cfg_ai, dict): return False
    prov = str(cfg_ai.get('provider', '')).lower()
    if prov in ('deepseek',): return True
    base = str(cfg_ai.get('base_url', '')).lower(); model = str(cfg_ai.get('model', '')).lower()
    return 'deepseek' in base or model.startswith('deepseek') or 'deepseek' in model

def balance_url(base_url: str) -> str:
    b = str(base_url or 'https://api.deepseek.com').strip().rstrip('/')
    b = re.sub(r'/chat/completions$', '', b)
    b = re.sub(r'/v\d+$', '', b)
    if not b.startswith('http'): b = 'https://' + b
    return b + '/user/balance'

def fetch_balance(api_key: str, base_url: str = 'https://api.deepseek.com', timeout: float = 8.0) -> dict:
    if not str(api_key or '').strip():
        return {'ok': False, 'error': '未填写 DeepSeek API Key'}
    url = balance_url(base_url)
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + str(api_key).strip(), 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode('utf-8', 'replace'))
        infos = data.get('balance_infos') or []
        total = None; cur = ''
        if infos:
            cur = infos[0].get('currency', ''); total = infos[0].get('total_balance', '')
        return {'ok': True, 'is_available': bool(data.get('is_available')), 'infos': infos, 'total': total, 'currency': cur, 'raw': data, 'url': url}
    except urllib.error.HTTPError as e:
        return {'ok': False, 'error': f'HTTP {e.code}: {e.reason}', 'url': url}
    except Exception as e:
        return {'ok': False, 'error': f'{e.__class__.__name__}: {e}', 'url': url}

def format_balance(b: dict) -> str:
    if not b: return '—'
    if not b.get('ok'): return '查询失败：' + str(b.get('error', ''))[:60]
    infos = b.get('infos') or []
    if not infos: return '无余额信息'
    segs = []
    for x in infos:
        sym = '¥' if x.get('currency') == 'CNY' else (x.get('currency', '') + ' ')
        segs.append(f"{sym}{x.get('total_balance', '?')}")
    return ' / '.join(segs) + ('' if b.get('is_available') else '（余额不足/不可用）')
