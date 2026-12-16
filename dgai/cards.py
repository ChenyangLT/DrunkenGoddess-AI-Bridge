# -*- coding: utf-8 -*-
"""酒诡卡牌、梵诡规则与对局知识库。数据整理自游戏内说明与社区 Wiki，只用于识别和决策。"""
from __future__ import annotations

# targets: 打出后需要额外指定酒杯的数量；immediate: 打出后本回合不能再出其他牌；
# passive: 留在手牌中生效，不能主动打出。
CARDS = {
    '查验': {'threshold': 1, 'targets': 1, 'immediate': False,
             'effect': '选择一只未揭示的酒杯，辨认并揭示该杯的酒度；高等级可能额外揭示一杯。',
             'hint': '先手侦察。优先查验未知杯，尤其在接近上限时确认真实风险。'},
    '双杯双饮': {'threshold': 2, 'targets': 2, 'immediate': True,
                 'effect': '选择两只酒杯由你自己连续喝下，剩下一杯留给梵。',
                 'hint': '必须最后打；目标是两只将进入自己肚子的杯，两杯已知总醉度必须低于上限。'},
    '冷静': {'threshold': 2, 'targets': 0, 'immediate': False,
             'effect': '立刻降低自己当前醉酒度约8点，并降低自己醉酒度上限(1级约2点)。',
             'hint': '保命牌。接近上限时优先打。'},
    '恶魔的祝福': {'threshold': 10, 'targets': 1, 'immediate': False,
                   'effect': '选择一只酒杯，把它的酒度翻倍(高等级2~5倍，水不受影响)。',
                   'hint': '通常用来倍增一只你不打算喝、会留给梵的高危杯；不要把倍增后的杯喝下去。'},
    '错乱之钟': {'threshold': 10, 'targets': 2, 'immediate': True,
                 'effect': '选择两只酒杯让梵喝下。',
                 'hint': '必须最后打；选梵会喝的两只杯。'},
    '碎杯破局': {'threshold': 2, 'targets': 1, 'immediate': True,
                 'effect': '选择一只酒杯砸碎；本回合玩家不喝酒，梵从剩下的两杯中喝一杯。',
                 'hint': '必须最后打；适合砸掉危险杯，或在自己必醉时保命。'},
    '兴奋剂': {'threshold': 1, 'targets': 0, 'immediate': False,
               'effect': '按本局玩家已喝杯数，获得等量「恶魔之肝」被动减醉牌(持续2回合)。',
               'hint': '可安全打出；尽早获得减醉被动。'},
    '天堂地狱': {'threshold': 2, 'targets': 1, 'immediate': False,
                 'effect': '选择一只酒杯抛硬币，使它变成水(-3度)或9度地狱生命之水。',
                 'hint': '结果不可控；风险高时慎用，可用于给梵准备9度杯。'},
    '呕吐之吻': {'threshold': 2, 'targets': 0, 'immediate': True,
                 'effect': '本回合你饮酒增加的醉度会全部转给梵；立即进入选杯；还会降低你的醉度上限。',
                 'hint': '必须最后打；适合保证自己能喝到安全低度杯并让梵承受本回合增醉时使用。'},
    '重置一饮': {'threshold': 2, 'targets': 0, 'immediate': False,
                 'effect': '把手牌换成随机其他酒诡卡；高等级可能额外送查验。',
                 'hint': '手里没有好牌或只有高门槛/负面牌时可换牌。'},
    '恶魔之肝': {'threshold': 0, 'targets': 0, 'immediate': False, 'passive': True,
                 'effect': '被动：留在手牌中，每张让你每次饮酒减少1~4点醉度(持续2回合)。无需也不能主动打出。',
                 'hint': '保留在手中生效，不要打出。'},
    '烂醉': {'threshold': 0, 'targets': 0, 'immediate': False, 'passive': True, 'negative': True,
             'effect': '负面被动：留在手牌中，每次饮酒额外增加1~4点醉度(持续2回合)。无需也不能主动打出。',
             'hint': '不能打出，靠重置一饮洗掉。'},
}

RULES = {
    '双倍': 'Double：硬币获得与消耗×2，全场酒的度数×2(水-3除外)。',
    '三倍': 'Triple：硬币获得与消耗×3，全场酒的度数×3(水-3除外)。',
    '清水解酒': 'Water Chaser：把水(固定-3度)加入本回合酒池。',
    '地狱生命之水': 'Hellspirytus：把9度极危烈酒加入酒池。',
    '阿斯塔龙舌兰': 'Astaquila：先把梵当前醉度减半，并加入酒度等于其减半后当前醉度的阿斯塔龙舌兰。',
    '混沌酒诡': 'Chaos Trick：手牌中常规酒诡卡随机变成其他卡牌(恶魔之肝/烂醉不受影响)。',
    '突然死亡': 'Sudden Death：本回合酒池只保留5度及以上的烈酒。',
    '脑雾': 'Brain Fog：本回合所有酒诡卡的必要醉酒度门槛+20。',
    '末日浩劫': 'Armageddon：本回合酒池只有水(-3度)和地狱生命之水(9度)。',
    '限卡令': 'Limit：本回合只允许使用系统随机指定的一种酒诡卡。',
    '恶魔敕令': 'Demon’s Decree：本回合梵喝下的酒不涨醉度，反而按杯中酒度等量降低她的醉酒度。',
    '打烊宣言': 'Last Call：梵只能被超醉(达到或超过上限+10)打倒；否则超过上限也会回退到上限-6复活。',
    '终杯宣告': 'Last Call：梵只能被超醉(超过醉酒度上限+10)打倒；否则超过上限也会回退到上限-6。',
    '宿醉': 'Hangover：将手牌中随机1张卡污染为负面卡「烂醉」(持续2回合)。',
    '梵的祝福': 'Femme’s Blessing：本回合除非你饮酒增加的醉度严格高于梵，否则你的醉度上限直接-10。',
    '酒诡税': 'Trick Tax：本回合每打出一张酒诡卡都需要消耗硬币。',
}

RULE_ALIASES = {'终杯宣告': '打烊宣言', '法姆的祝福': '梵的祝福', '梵之祝福': '梵的祝福'}
ABV_VALUES = [-3, 1, 5, 9]
IMMEDIATE_CARDS = {'双杯双饮', '错乱之钟', '碎杯破局', '呕吐之吻'}
PASSIVE_CARDS = {'恶魔之肝', '烂醉'}
# 兼容旧名字：所有打出后需要选杯目标的牌
CUP_TARGET_CARDS = {k for k, v in CARDS.items() if v.get('targets', 0) > 0}

def card_effect(name: str) -> str:
    return CARDS.get(name, {}).get('effect', '未知效果')

def card_targets(name: str) -> int:
    return int(CARDS.get(name, {}).get('targets', 0))

def is_playable(name: str) -> bool:
    return name in CARDS and not CARDS[name].get('passive')

def rule_text(name: str) -> str:
    if name in RULES:
        return RULES[name]
    canon = RULE_ALIASES.get(name)
    return RULES.get(canon, name) if canon else name
