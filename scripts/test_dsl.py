from dgai.dsl import parse_decision, format_action
tests = ['select_cup_2', 'play_card_1_target_2', 'play_card_1_targets_2_3 | 双杯安全', 'play_card_1_target_2_target_3', 'lock_bottle', 'reroll_rule', '{"action":"choose_glass","cup":1}', 'skip_animation # 跳过']
for t in tests:
    print(t, '=>', parse_decision(t))
print(format_action({'action':'play_card','card_index':2,'targets':[0,1]}))