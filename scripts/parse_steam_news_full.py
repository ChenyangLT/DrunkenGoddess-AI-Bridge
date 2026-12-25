import json, datetime
d=json.load(open('captures/steam_news_full.json',encoding='utf-8'))
items=d['appnews']['newsitems']
out=[]
for it in items:
    if 'steam_community_announcements' in it.get('url','') or 'Steam Community' in it.get('feedlabel',''):
        out.append('=== '+datetime.datetime.utcfromtimestamp(it['date']).strftime('%Y-%m-%d')+' | '+it['title']+' ===')
        out.append((it.get('contents') or '')[:3000])
        out.append('URL '+it['url'])
open('captures/official_news.txt','w',encoding='utf-8').write('\n'.join(out))
print('title count',len([it for it in items if 'steam_community_announcements' in it.get('url','')]))
out2=[]
for it in items:
    out2.append(datetime.datetime.utcfromtimestamp(it['date']).strftime('%Y-%m-%d UTC')+' | '+it['title'])
open('captures/news_titles.txt','w',encoding='utf-8').write('\n'.join(out2))