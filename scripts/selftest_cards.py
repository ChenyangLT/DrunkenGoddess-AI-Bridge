import sys, json
sys.path.insert(0,'.')
from dgai import cards, planner2 as P
# build a permissive state for validation tests
def st_with(hand, you=(20,100), cups=None, phase='card_play'):
    return {'phase':phase,'round':3,'turn_raw':1,'coins':999,'you':{'alcohol':you[0],'alcoholMax':you[1],'busted':False},'femme':{'alcohol':5,'alcoholMax':50,'busted':False},'draft':[], 'hand':hand,'hand_count':len(hand),'glasses':cups or [], 'handcards_visible': phase=='card_play'}
cups=[{'index':0,'opened':True,'alcohol':5,'name':'x'},{'index':1,'opened':False,'alcohol':1,'name':'y'},{'index':2,'opened':False,'alcohol':5,'name':'z'}]
allok=True
for nm, info in cards.CARDS.items():
    hand=[{'index':0,'name':nm,'level':1,'required':info['threshold']}]
    st=st_with(hand, you=(100,100), cups=cups)
    if info.get('passive'):
        ok,why,norm=P.validate_action(st, {'action':'play_card','card_index':0,'targets':[]})
        print(nm,'PASSIVE reject ->',ok,why); allok = allok and (not ok); continue
    t=[]
    if info['targets']>=1: t=[1]  # hidden cup valid for 查验; 恶魔祝福 okay unknown
    if info['targets']==2: t=[1,2]
    act={'action':'play_card','card_index':0,'targets':t}
    ok,why,norm=P.validate_action(st, act)
    print(nm,'targets',info['targets'],'->',ok,why,norm.get('targets'))
    allok = allok and ok and norm.get('targets')==t
# 查验 on opened cup should be rejected
ok,why,_=P.validate_action(st_with([{'index':0,'name':'查验','required':1}],cups=cups), {'action':'play_card','card_index':0,'targets':[0]})
print('查验 opened reject ->',not ok,why); allok = allok and not ok
# 双杯双饮 unsafe known sum should be rejected
unsafe=[{'index':0,'opened':True,'alcohol':5,'name':'a'},{'index':1,'opened':True,'alcohol':5,'name':'b'},{'index':2,'opened':True,'alcohol':1,'name':'c'}]
ok,why,_=P.validate_action(st_with([{'index':0,'name':'双杯双饮','required':2}],you=(10,15),cups=unsafe), {'action':'play_card','card_index':0,'targets':[0,1]})
print('双杯 unsafe reject ->',not ok,why); allok = allok and not ok
# fallback/visible for all cards
for nm, info in cards.CARDS.items():
    st=st_with([{'index':0,'name':nm,'level':1,'required':info['threshold']}], you=(20,100), cups=cups)
    ps=P.visible_prompt_state(st, {'cups_known':[5,1,5]})
    assert any(h['name']==nm for h in ps['hand_cards']), nm
    fb=P.fallback_action(st, ps); assert isinstance(fb, dict) and 'action' in fb, nm
print('ALL_OK' if allok else 'SOME_FAILED')