import datetime as dt
from dgai.deepseek import peak_status, format_balance, normalize_rules
r = normalize_rules({'holidays':['2026-12-25']})
for s in ['2026-12-25 10:00','2026-12-25 12:30','2026-12-25 15:00','2026-12-26 10:00','2026-12-28 08:30','2026-12-28 12:00','2026-12-28 18:00']:
    d = dt.datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=dt.timezone(dt.timedelta(hours=8)))
    p = peak_status(r, d); print(s, p['is_peak'], p['label'], '->', p['next_change'], p['next_label'], p['countdown'])
print(format_balance({'ok':False,'error':'x'}))