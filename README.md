# 酒诡 AI 桥（DGAI Bridge）v3.0.4

> 给《酒鬼女神的酒诡》做的本地 AI 对弈 / 参谋工具。通过 **UE4SS Lua mod 在游戏进程内直接读写、直接调用游戏函数**，外部 Python/PySide6 界面负责双 AI 决策、悬浮窗与展示。默认**不模拟前台鼠标/键盘**。
>
> 仓库：<https://github.com/ChenyangLT/DrunkenGoddess-AI-Bridge> · 许可证：MIT

![酒诡 AI 桥 v3.0.4 界面预览](docs/ui_preview_v3.png)

严格说它不是纯 MCP Server，而是“**游戏状态桥 + 双 AI 决策器 + 控制台/悬浮窗 + 可选 MCP stdio 工具服务**”。

---

## 1. v3.0 更新一览

> **v3.0.2**：修复多处字体重叠/挤压（顶栏拆为模式行和工具行、上下文卡片长模型名自动省略并可换行、吉祥物气泡独立成行不再压住图片）；全新蓝白“酒杯 + AI 芯片”应用图标；女神选杯重定向改用对象引用判断（实机单轮验证可通过）；剧情跳过增加内部 Skip 子系统兜底。

> **v3.0.4**：修复本地女神 AI 接管选杯时可能连续选中多个酒杯的闪烁（算法预选钩子强制只保留目标杯、出牌后恢复）；修复女神侧悬浮窗长文本重叠与无法关闭（高度随内容重算、长日志截断、单实例互斥锁避免多个控制台叠加）；新增第五种模式「纯透视 · 不启用 AI」——只读盘显示每只杯的真实酒精度，不调用模型、不自动操作，按 F8 开启，AI 相关按钮自动禁用。
>
> **v3.0.3（历史）**：短指令（`select_cup_1` 等）现在只作为模型与桥之间的内部协议，不再在 AI 输出或悬浮窗里展示给玩家（界面只显示“选择第 1 只杯”这类中文决策）；开启“控制台显示真实度数”或对应侧 AI 透视时，游戏悬浮窗也会同步显示隐藏杯的醉酒度（带 `*` 标记），并在切换透视时立即刷新。

- **横版 PCL 风格界面**：约 1180×760，蓝白扁平、左侧导航 + 顶部模式条 + 卡片式内容；亮/暗双主题；弹窗、卡片、主题切换与页面转场动画；侧栏底部放装饰小图（assets/decor.png）。
- **五种模式**（可随时切换）：

| 模式 | 你 | 玩家侧 AI | 女神（内置梵） |
|---|---|---|---|
| 人机参谋 | 自己操作 | 只给建议，F9 可代执行 | 内置 AI |
| 玩家 AI 代打 | 观战 | 自动接管玩家侧 | 内置 AI |
| 本地女神 AI 接管 | 自己操作 | 不使用 | 本地 AI 尝试接管（实验） |
| 本地 AI 对 AI | 观战 | 自动接管 | 本地 AI 尝试接管（实验） |
| 纯透视 | 自己操作 | 不使用 AI，只显示杯中真实酒度 | 内置 AI |

- **双 AI 独立配置**：玩家侧、女神侧各自可配本地 Ollama 或 OpenAI 兼容 API（DeepSeek / OpenAI / 通义 / 硅基流动等），带“获取列表”按钮；女神侧可勾选“沿用玩家侧模型配置”，只填一个模型也能用。界面不暴露温度参数。
- **短指令 DSL（优先）**：模型只需回一行短指令，例如 `select_cup_1`、`lock_bottle`、`play_card_2_target_1`、`end_cards`、`discard_card_1`、`rank_cups_2_1_3`；解析失败自动回退旧 JSON / 本地安全策略。旧 JSON 动作完全兼容。
- **完整战斗自动执行**：草稿重随/锁定、全部 12 张酒诡卡（10 张主动牌 + 2 张被动牌不主动出）、多酒杯目标、手牌超上限弃牌、结束出牌、选杯/喝杯、规则页接受/改规则、胜负检测。多张手牌按当前顺序精准指定。
- **自动跳过（可选）**：`跳过战斗动画`、接管范围（仅战斗动画 / 战斗全自动 / 连剧情选项也交给 AI）、`完整演出` 开关；跳过通过游戏内部 Skip 按钮/内部按钮触发，不注入模拟按键。剧情对话默认留给玩家推进。
- **W/E 探索工具**：mod 提供 `walk_interact`：用 `K2_SetActorLocation` 把玩家移到目标交互物旁，再调用 `SetCanInteract(true)` + `Interacted()`；也可用 `interact|序号` 直接触发交互（E 的内部调用已实测能进对话；远距离移近尚未全流程实测）。
- **酒杯度数透视**：默认玩家与 AI 均看不到未揭示杯的真实度数；设置里可分别打开“控制台显示真实度数（给你看）”“玩家侧 AI 透视”“女神侧 AI 透视（非公平）”，透视开启时对应 AI 卡片与悬浮窗标记“非公平”。
- **两个悬浮窗**：玩家侧左下、女神侧右下（可改位置/拖动吸附/记忆），半透明置顶；显示模型与角色、上下文条、当前思考/推荐、最近事件/日志、双方醉度与杯度数；可设鼠标穿透（推荐）或关闭以滚动/复制；可折叠。
- **模型上下文条**：两侧独立显示上下文上限、输入/输出 token、已用比例、缓存命中/估算；优先用 API 返回的真实 usage，不返回的字段标“估算”；可手动设置上限。
- **DeepSeek 计费**：自动识别 DeepSeek 模型，显示余额查询、峰/闲时标签、切换倒计时、折扣与可编辑的峰时规则/节假日；支持“只展示 / 高峰自动暂停、闲时自动继续 / 高峰前询问”三种策略。API Key 只保存在本机 config.json（明文，请勿分享）。
- **长期记忆**：跨对局、跨会话记忆（`%LOCALAPPDATA%\DGAI\memory.json`）；侧栏“记忆”页可查看/编辑/固定/清除/补摘要，自动压缩；每局结束记录结果与摘要，下一局注入提示。
- **日志分级**：精简 / 标准 / 调试三档，支持清空与导出；精简默认只显示阶段变化、AI 决策 + 理由、内部动作、错误，原始请求只有调试档显示。
- **首次向导 + 教程页 + 工具提示 + 本 README**。
- **MCP stdio**：工具 `get_game_state` / `ai_decide` / `execute_action` / `get_rulebook`，支持 side=player/goddess、peek 与短指令动作。
- **UE4SS mod**：仍是 `DGAIBridge`；文件 IPC 在 `%LOCALAPPDATA%\DGAI\`（state.json / commands.txt / lua.log）；安装包会同步 mod、写 mods.txt（无 BOM）并开启 UE4SS 热重载。

---

## 2. 安装与启动

### 安装包（推荐）
1. 运行桌面上的 `酒诡AI桥-安装程序.exe`（v3.0）。默认安装到 `%LOCALAPPDATA%\Programs\DGAIBridge`，会保留你已有的 `config.json`。
2. 安装程序会把 `mods/DGAIBridge` 复制到游戏的 UE4SS Mods 目录，并自动写入 `mods.txt`、开启热重载。
3. 需要：Windows 10/11 x64、已安装 UE4SS 的《酒鬼女神的酒诡》（Steam app 4150720；当前适配 1.0.2）。如果游戏目录里找不到 `ue4ss`，安装程序会提示；请先在游戏 `Binaries/Win64` 安装 UE4SS。
4. 安装完成后可勾选“启动”，或双击桌面“酒诡 AI 桥”快捷方式。

游戏更新后如果 mod 失效，以管理员/普通权限重新运行安装程序即可重新同步。

### 源码运行
要求：Python 3.12+（开发用 3.14）、`pip install -r requirements.txt`（PySide6、pywin32 等）。

```bat
python -m dgai.app                            # 界面（首次弹向导）
python -m dgai.app --mode auto --start        # AI 代打玩家侧，直接启动
python -m dgai.app --mode goddess --start     # 本地女神 AI 接管（实验）
python -m dgai.app --mode peek --start        # 纯透视：只看真实酒度，不启用 AI
python -m dgai.app --mode ai_vs_ai --start    # 本地 AI vs 本地 AI（实验）
python -m dgai.app --no-wizard                # 跳过首次向导
python -m dgai.installer                      # 只同步 mod 到游戏
python -m dgai.mcp_server                     # MCP stdio 服务
```

### 快捷键
- **F8** 启动 / 暂停 AI 桥
- **F10** 立即分析当前盘面（人机参谋 / 任意模式下强制再次读盘规划）
- **F9** 执行当前建议（人机参谋手动确认；AI 自动模式不需要）

---

## 3. 使用教程（约三分钟）

1. **打开游戏并进入一场对局**（草稿/出牌/选杯界面），让游戏窗口保持可见。剧情对话、探索分支由你自己推进；AI 只在进入对局后开始工作。
2. **启动酒诡 AI 桥**（桌面快捷方式，或 `DGAIBridge.exe` / `pythonw -m dgai.app`）。顶部显示“游戏桥已连接 · 模型就绪”。
3. **配置模型**：进入“模型与计费”：
   - 玩家侧选接口类型（Ollama / OpenAI 兼容 API / DeepSeek），填地址、模型、API Key，可点“获取列表”。
   - 女神侧留空或勾选“沿用玩家侧模型配置”即可只用一个模型；想两个 AI 用不同模型就取消勾选并单独填写。
   - 点“保存模型设置并应用”，再点左侧“对弈”页的“启动 AI 桥 (F8)”。
4. **选模式**：顶部模式条点击即可切换（运行中会重启控制器）：
   - 想自己打、让 AI 当参谋：`人机参谋`，AI 会给出建议和理由；按 **F9** 可让它代你执行当前一步。
   - 想让 AI 代打玩家方对抗内置梵：`玩家 AI 代打`。
   - 想让本地 AI 当对手（实验）：`本地女神 AI 接管`（你操作玩家方）或 `本地 AI 对 AI`（两侧都交给本地 AI）。
   - 只想看杯子真实度数、不启用任何模型：`纯透视`，按 F8 开始读取；此时“立即分析/执行建议”自动禁用。
5. **悬浮窗**：进入“悬浮窗与公平”打开玩家侧/女神侧悬浮窗，设置位置（左下/右下/左上/右上/自定义）与透明度。默认鼠标穿透；如需滚动/复制文字，把对应侧改为“可点击”。
6. **长期记忆**：进入“记忆”页查看每局摘要与事实，可固定/新增/删除/清空；每局结束自动写入一条战绩。不需要手动维护。
7. **日志**：默认“精简”。排查问题切到“调试”并导出；日志只保存在内存，按需导出 txt/md。

首次启动会出现三步向导（模式 → 模型 → 开始）；之后可在“教程与帮助”重新打开。

---

## 4. 短指令 DSL 速查

模型只需输出一行短指令即可（可加 `|理由` 或下一行理由）。内部手牌/杯下标为 0 起，**DSL 的编号是 1 起**：

| 短指令 | 含义 |
|---|---|
| `lock_bottle` / `reroll_bottle` | 草稿“就是它了”/“更改” |
| `select_cup_1` `select_cup_2` `select_cup_3` | 选第 1/2/3 只杯（玩家侧选杯/喝杯） |
| `play_card_2_target_1` | 打出当前第 2 张手牌，目标为第 1 只杯 |
| `play_card_2_target_1_target_3` | 多目标牌（如双杯双饮、错乱之钟） |
| `play_card_1` | 无目标牌（冷静/兴奋剂/重置一饮/呕吐之吻等） |
| `end_cards` | 结束出牌，点“对决” |
| `discard_card_2` | 手牌超上限时弃掉当前第 2 张 |
| `accept_rule` / `reroll_rule` | 规则页接受 / 更改规则 |
| `rank_cups_2_1_3` | 女神侧：希望喝到的杯优先顺序（1 起） |
| `skip_animation` | 请求跳过当前动画/演出 |
| `advance_dialogue` / `continue_explore` / `choose_option_2` | 推进对话 / 继续探索 / 选第 2 个选项 |
| `wait` | 本阶段先不动 |

解析失败会回退旧 JSON，例如 `{"action":"choose_glass","cup":0,"targets":[1]}`；仍失败则由本地安全策略兜底。**被动牌（恶魔之肝、烂醉）不会被主动打出**。

---

## 5. 信息与公平性

- 默认 AI 只能看到玩家可见的信息：未揭示的杯值输出为 `?`，仅提供本回合三瓶酒度的多重集合供概率推断。
- `公平性` 页的三个选项都默认关闭：
  - 控制台显示真实酒杯度数（只影响你的界面显示，不影响 AI）；
  - 允许玩家侧 AI 透视（非公平，会标记）；
  - 允许女神侧 AI 透视（非公平，会标记）。
- 透视开启后，AI 卡片、悬浮窗会标记“非公平”。请只在单人测试/娱乐时使用；对局有排名或分享时建议关闭。

---

## 6. DeepSeek 余额与峰谷

- 模型页底部“DeepSeek 余额与峰谷时段”：选择 DeepSeek 模型并填 API Key 后，可点“查询余额”；默认只展示。
- 峰时规则（北京时间工作日 09:00–12:00、14:00–18:00 高峰，其余时段与周末/法定节假日闲时五折）是可编辑的默认表；节假日列表请在“节假日”输入框手动维护（界面已更新规则表入口）。
- 策略：
  - `只展示`：仅显示状态/倒计时/余额，不打断；
  - `高峰自动暂停、闲时自动继续`：高峰时控制器暂停推进，闲时恢复；
  - `高峰前询问`：进入高峰前弹窗让你选择继续或等到闲时。
- 余额查询需要 Key，Key 仅保存在本机 config.json（明文）。请不要把 config.json 分享到网上。

---

## 7. MCP stdio 服务

```bat
python -m dgai.mcp_server
```

工具：
- `get_game_state(side="player"|"goddess", peek=false, cups_known=[...])`
- `ai_decide(side=..., peek=false)` — 调用当前配置的模型，返回建议动作，不执行
- `execute_action(action={...}, side=...)` — 校验后通过 UE4SS 内部执行；action 可以是 DSL 等价 JSON
- `get_rulebook()` — 内置 12 张酒诡卡与梵诡规则库

在 DSH/MCP 客户端里把命令配置为 `python`，参数 `-m dgai.mcp_server`，工作目录指向本软件安装目录/仓库即可。

---

## 8. 已知限制（请先看）

- **女神侧接管是实验功能**：已实机验证一轮：`godorder` + `Glass.Select` post-hook 能把内置女神的选杯重定向到指定杯，并让她只喝一次（不再双喝）；但它依赖游戏内部实现，尚未在全部规则/卡牌/多杯场景下全面验证，个别场景可能仍补选或 hook 不生效。重要对局请使用`人机参谋 / 玩家 AI 代打`，不要拿排名/珍贵存档冒险。
- **W/E 探索**：E 的内部 `Interacted()` 已实测可进入对话；远距离时用 `K2_SetActorLocation` 移近的 `walk_interact` 尚未在全部探索场景验证。默认模式下剧情对话/探索仍建议由玩家手动操作。
- **自动跳过**：只对游戏提供 Skip 按钮/可跳过动画的环节有效；无跳过按钮的剧情对话仍由玩家点击。`完整演出` 打开后不做任何跳过。
- **12 张卡**：10 张主动牌都按牌面规则走同一通用执行回环；已在实机验证查验、双杯双饮、冷静、恶魔的祝福，其余卡牌通过内置规则校验与离线自测覆盖（不同卡面动画/多目标选择可能因版本不同需要微调）。
- **DeepSeek 峰谷规则**来自公开规则整理，可能调整；余额接口需要有效 API Key，失败时界面会显示原因。
- **安全**：API Key 以明文保存在 config.json，请勿分享该文件；悬浮窗如设为“可点击”会挡住鼠标，调好后建议改回“鼠标穿透”。
- 游戏更新后内部类名/接口可能变化；安装包可重复运行以同步 mod，若游戏版本不兼容需要在仓库提 issue。

---

## 9. 项目结构

```
dgai/                  Python 控制台
  app.py               v3 横版 PCL 风格单窗口 UI（6 页）
  controller.py        读盘/AI 决策/动作执行/记忆/计费门禁/自动跳过
  planner2.py          双 AI 规划器：短指令优先 + JSON 兜底 + 本地安全策略
  dsl.py               短指令解析与格式化
  vision.py            Ollama / OpenAI 兼容 / DeepSeek 客户端（usage/list/health）
  memory.py            跨会话长期记忆与自动压缩
  deepseek.py          余额与峰谷计算
  overlays.py          两个悬浮窗 + 定位/拖拽/穿透
  ui_theme.py / ui_widgets.py  主题 QSS 与组件/模型设置/向导
  bridge.py            文件 IPC、配置
  installer.py         同步 mod / 启动游戏
  mcp_server.py        MCP stdio 服务
mods/DGAIBridge/Scripts/main.lua   UE4SS Lua mod（内部读盘与动作）
assets/decor.png       侧栏装饰图
docs/                  截图、图标
scripts/               自测脚本
```

IPC 数据目录：`%LOCALAPPDATA%\DGAI\`（state.json / commands.txt / memory.json / lua.log）。

## 10. 开发与自测

```bat
python scripts\selftest_cards.py      # 12 张卡规则/目标数/非法动作校验
python scripts\test_dsl.py            # DSL 解析
python scripts\test_deepseek.py       # 峰谷/余额逻辑
python scripts\ui_v3_test.py          # 6 页/5 模式/双主题/悬浮窗冒烟
python scripts\ui_v3_demo.py          # 合成盘面 UI 渲染演示
python scripts\test_mcp.py            # MCP 握手、工具列表、读取状态
```

## 11. 许可

MIT License · 作者 ChenyangLT · 仓库 <https://github.com/ChenyangLT/DrunkenGoddess-AI-Bridge>
