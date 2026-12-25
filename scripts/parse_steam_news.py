import json, datetime
d=json.load(open('captures/steam_news.json',encoding='utf-8'))
items=d.get('appnews',{}).get('newsitems',[])
out=[]
for it in items[:30]:
    dt=datetime.datetime.utcfromtimestamp(it['date']).strftime('%Y-%m-%d')
    out.append(dt+' | '+it['title']+' | '+it['url'])
    c=(it.get('contents') or '').replace('\n',' ')[:300]
    out.append('    '+c)
open('captures/steam_news_summary.txt','w',encoding='utf-8').write('\n'.join(out))
print('count', len(items))