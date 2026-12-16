# 酒诡 AI 桥（DGAI Bridge）v2.2

> 给《酒鬼女神的酒诡》做的本地 AI 对弈 / 参谋工具。
> 通过 **UE4SS Lua mod 在游戏进程内直读盘面、直调游戏逻辑**；外部 Python/PySide6 界面负责模型决策与展示。
> 正式运行**不模拟前台鼠标/键盘**。

> 仓库：<https://github.com/ChenyangLT/DrunkenGoddess-AI-Bridge> · 许可证：MIT

![酒诡 AI 桥界面预览](docs/ui_preview.png)

严格说它不是纯 MCP Server，而是“**游戏状态桥 + AI 决策器 + 控制台界面**”；同时附带可选的 **MCP stdio 工具服务**（`python -m dgai.mcp_server`）。

---

## 1. 功能

- **内部读盘**：轮次/回合、金币、双方醉度与上限、草稿三瓶、酒杯（已揭示/未揭示）、手牌（名称/等级/门槛/目标数）、规则页、醉倒状态等。
- **内部动作**：草稿「更改 / 就是它了」、按任意手牌下标出牌、选 0/1/2 个酒杯目标、结束出牌「对决」、选杯饮酒、规则页「接受」。
- **12 张酒诡卡**：查验、双杯双饮、冷静、恶魔的祝福、错乱之钟、碎杯破局、兴奋剂、天堂地狱、呕吐之吻、重置一饮均可按牌面规则自动执行；恶魔之肝、烂醉为被动牌，不会被主动打出。立即牌会最后出、并按需连续选择多个酒杯。
- **多张手牌指定**：`play_card|i` 按当前手牌顺序精准打第 i 张。
- **人机参谋（人类操作）**：你在游戏里操作对抗内置梵；AI 读取盘面，只在窗口给出建议和理由；可按 **F9** 让桥代你执行当前这一步。
- **AI 自动对弈**：本地/远程模型代打玩家方 vs 内置梵；自动读盘、出牌、选杯、接受规则、识别输赢后停止。
- **通用模型**：本地 Ollama（默认 Qwen3.5 9B，`http://127.0.0.1:19100`）或任意 OpenAI 兼容 API（DeepSeek / OpenAI / 通义 / 硅基流动等）。
- **单窗口网易云风格界面**：左侧导航，右侧状态卡 + 上下两个文本区（AI 输出 / 运行日志）。日志可导出。v2.2 重做了字号层级（默认 11pt 字体、正文 13–14px，窗口 660×900），阅读更清晰。
- **模式二选一即时生效**：侧栏“人机参谋 / AI 自动对弈”是互斥按钮组；点击即保存到配置并切换控制器，运行中切换会按新模式重启控制器。
- **窗口位置**：独立窗口（优先副屏）/ 跟随游戏右侧 / 左侧；可设置置顶。v2.2 起勾选/取消“窗口置顶”只改 Windows 顶层窗口样式，**不会重启或重建窗口**。
- **隐藏信息隔离**：发给 AI 的未揭示酒杯一律是 `?`；只提供已揭示杯和本回合三瓶酒度的多重集合。
- **MCP 工具**：`get_game_state` / `ai_decide` / `execute_action` / `get_rulebook`。

### 两种对弈模式
游戏本身只接受**玩家方**输入，梵是内置 AI。所以：

- **人机参谋** = 人类 vs 内置梵，AI 给你出主意，F9 可代执行。
- **AI 自动对弈** = AI 代打玩家方 vs 内置梵。
- 本工具**不能**让本地 AI 去操控内置梵和人类对打；那需要改对手控制逻辑。

---

## 2. 安装与启动

### 安装包
桌面上的 **`酒诡AI桥-安装程序.exe`**（源码仓库构建于 `dist\DGAIInstaller.exe`）：

1. 双击安装程序，按提示选择安装目录（默认 `%LOCALAPPDATA%\Programs\DGAIBridge`）。
2. 安装程序会把游戏 mod 同步到游戏目录的 `Binaries\Win64\ue4ss\Mods\DGAIBridge`，并自动勾选 UE4SS 热重载设置。
3. 安装完成可勾选“启动酒诡 AI 桥”，桌面/开始菜单会出现快捷方式。

> 前置条件：游戏目录里已经装有 **UE4SS**（本机已装 UE4SS v4.0.0 系列，位于 `Binaries\Win64\ue4ss`）。安装包只负责安装/更新我们的 Lua mod，不分发 UE4SS 本体。
> 第一次修改 UE4SS 热重载设置后，需要重启一次游戏才会生效；以后更新 mod 会在 2–4 秒内自动热重载。

### 从源码运行
```bat
pip install -r requirements.txt
python -m dgai.installer       :: 同步 mod 并开启热重载（首次后重启一次游戏）
python -m dgai.app            :: 打开界面
python -m dgai.app --mode auto --start   :: 直接以 AI 自动对弈启动
```

### 使用步骤
1. 启动游戏，进入一场对局（草稿 / 出牌 / 选杯 / 规则页之一）。对话、菜单、探索、过场请玩家自己操作，AI 不代点。
2. 打开酒诡 AI 桥，在左侧选“人机参谋”或“AI 自动对弈”。
3. 按 **F8** 或点“开始”。

| 操作 | 说明 |
|---|---|
| F8 / 开始·暂停 | 启动或暂停 AI 桥 |
| F10 / 立即分析 | 对当前盘面重新让模型分析一次 |
| F9 / 执行建议 | 人机参谋模式下执行当前建议（执行前会重新校验盘面） |
| 重载游戏桥 | 把内置 Lua mod 重新同步到游戏并等待热重载 |
| 模型设置 | 切换 Ollama / OpenAI 兼容 API，保存到安装目录的 `config.json` |
| 启动本地模型 | 仅 Ollama 模式可用，运行 config 中的 `ollama_launcher` |

---

## 3. 全部 12 张酒诡卡（自动执行说明）

| 牌 | 门槛 | 目标杯数 | 立即？ | 自动执行行为 |
|---|---:|---:|---|---|
| 查验 | 1 | 1 | 否 | 点牌 → 选一个**未揭示**杯 → 翻牌揭示 |
| 双杯双饮 | 2 | 2 | 是 | 点牌后连续选两杯；玩家喝这两杯，剩下一杯给梵；必须是最后一张 |
| 冷静 | 2 | 0 | 否 | 直接打出，降低当前醉度并扣上限 |
| 恶魔的祝福 | 10 | 1 | 否 | 点牌 → 选一杯（不能选水）→ 该杯度数乘倍 |
| 错乱之钟 | 10 | 2 | 是 | 点牌后连续选两杯让梵喝；必须是最后一张 |
| 碎杯破局 | 2 | 1 | 是 | 点牌 → 选一杯砸碎；本回合玩家不再喝；必须是最后一张 |
| 兴奋剂 | 1 | 0 | 否 | 直接打出，按本局已饮品数生成恶魔之肝 |
| 天堂地狱 | 2 | 1 | 否 | 点牌 → 选一杯抛硬币（水或 9 度生命之水） |
| 呕吐之吻 | 0 | 0 | 是 | 直接打出，将本回合新增醉度转给梵并进入选杯；必须是最后一张 |
| 重置一饮 | 2 | 0 | 否 | 直接打出，把手牌替换成随机其他酒诡卡 |
| 恶魔之肝 | — | — | 被动 | 留在手牌自动生效（2 回合），不会主动打出 |
| 烂醉 | — | — | 被动（负面） | 留在手牌自动生效（2 回合），不会主动打出 |

- 手牌门槛检查：当前醉度 < 门槛的牌不会被自动打出（模型操作时会被校验拒绝/引导）。
- 立即牌（双杯双饮 / 错乱之钟 / 碎杯破局 / 呕吐之吻）会排在其他牌之后；一旦打出，本回合进入选杯阶段。
- 自动执行会等动画与效果完全结算后再读盘，不把过渡画面当决策点；动作发出后若盘面已变化，过期动作会自动丢弃。
- 安全护栏：已知本杯会令你达到/超过上限时会拒绝；双杯双饮已知总度数会爆时拒绝；查验只能选未揭示杯。
- **验证情况**：本机真实对局中已跑通 查验（指定目标翻牌）、双杯双饮（连续选 2 杯）、冷静（无需目标）、恶魔的祝福（选杯加倍）；其余牌的目标数与合法性校验已由 `scripts/selftest_cards.py` 全量自测通过，执行走同一套“点牌 → 按 targets 连续选杯 → 等待结算”的通用回环，但未在每次实机抽到中逐一复现。

---

## 4. 模型配置

点“模型设置”或直接改程序目录的 `config.json`：

```json
{
  "ai": {
    "provider": "ollama",
    "base_url": "http://127.0.0.1:19100",
    "model": "qwen3.5:9b",
    "api_key": "",
    "temperature": 0.2,
    "planner_max_predict": 360,
    "timeout_seconds": 240
  }
}
```

- **本地 Ollama**：`provider="ollama"`，`base_url` 填 Ollama 根地址（无需 `/v1`）。
- **OpenAI 兼容 API**：`provider="openai"`，填 `base_url`、`model`、`api_key`；程序自动补 `/v1`。
- API Key 以明文保存在本机 `config.json`，请不要分享该文件；使用远程 API 意味着盘面会发给该服务商。
- 决策只需要文本模型，不需要视觉模型。

---

## 5. 可选 MCP 服务

```bash
python -m dgai.mcp_server
```

UTF-8 行分隔 JSON-RPC（stdio）。工具：

| 工具 | 说明 |
|---|---|
| `get_game_state` | 当前可见盘面（未揭示杯为 `?`），可传 `cups_known`（本回合三瓶酒度多重集合） |
| `ai_decide` | 用配置的模型生成下一步建议（不执行） |
| `execute_action` | 执行经护栏校验的动作：`lock` / `reroll` / `play_card`（`card_index` + `targets`）/ `end_cards` / `choose_glass` / `accept_rule` |
| `get_rulebook` | 返回内置卡牌与梵诡规则知识库 |

MCP 客户端配置示例：
```json
{
  "mcpServers": {
    "dgai": { "command": "python", "args": ["-m", "dgai.mcp_server"] }
  }
}
```
MCP 与界面共用同一套文件 IPC；不要同时让 GUI 自动对弈和外部客户端驱动同一局。

---

## 6. 已验证范围与已知限制

1. **对话 / 菜单 / 探索 / 过场由玩家操作**：AI 只在对局画面（草稿、出牌、选杯、规则页）动作；`phase=unknown` 会等待，不会点击或跳过。
2. **规则页**：AI 会接受规则，不会花币更改；规则页的文本/名称未从内部可靠读取，特殊梵诡下的策略只能靠兜底。
3. **模型可能犯错**：偶尔会输出不对应当前阶段的动作，护栏会拒绝并用本地兜底（锁瓶、选已知安全杯、不出牌结束对决等）；日志里保留记录。
4. **未揭示信息隔离**：AI 看不到未揭示杯的真实度数；草稿三瓶只给多重集合。
5. **达上限即输**：安全条件是 `当前醉度 + 本杯度数 < 上限`。
6. **对局结果真实**：AI 可能输；输/醉倒会正确识别并停止。
7. **人机/AI 对弈边界**：只支持游戏原始的单人对局，不能本地 AI 操控梵。
8. **必须已装 UE4SS**：安装包只带我们的 mod；首次开启热重载后需重启游戏一次。
9. **存档风险**：测试/自动对弈会真实推进并改写游戏存档，请先备份；开发测试中 99 模式第 74 轮进度已被打输并回到故事模式。

---

## 7. 内部实现速查（维护）

IPC 目录：`%LOCALAPPDATA%\DGAI\`
- `state.json`：Lua mod 每 250ms 写的状态。
- `commands.txt`：Python 以 **UTF-8 无 BOM** 写入命令，Lua 消费后清空。**不要用 PowerShell `Set-Content -Encoding UTF8`**（会带 BOM）。
- `lua.log`：mod 日志。

| 动作 | 内部调用 |
|---|---|
| 草稿更改 / 重随 | 可见 `BCS_HandChoiceWidget.NavButtonLeft.OnPressed:Broadcast()`（`handbtn|left|onpressed`） |
| 锁瓶 / 规则接受 | 可见 `BCS_HandChoiceWidget.NavButtonRight.OnPressed:Broadcast()`（`handbtn|right|onpressed`） |
| 指定手牌 | 当前 HandCardsWidget 下 `Card_<n><i>` 的 `OnSelected:Broadcast(card)`（`play_card|i`，i 从 0 开始） |
| 卡牌目标 / 饮用 | `glass:Select(player)`（`select_glass|i`，i 为 GetGlasses 原数组下标） |
| 结束出牌「对决」 | `WB_ChoiseHandItem_Right.OnPressedRight:Broadcast()`（`end_cards|r`） |

阶段判定：`rule_screen` 与 `bottle_draft` 取**可见** HandChoice 文本（可能有旧隐藏实例残留）；`card_play` 用 HandCardsWidget 可见性；其余三杯为 `glasses`。
卡牌多目标：按 `hand` 中第 i 张下标发 `play_card|i`，再按 `targets` 顺序发 `select_glass|i`；多目标牌在每杯后等待标记生效。

---

## 8. 目录结构

```
酒鬼女神的酒诡 MCP/
├─ config.json
├─ run_app.py / installer_gui.py         # 打包入口
├─ mods/DGAIBridge/Scripts/main.lua      # UE4SS Lua mod 源文件
├─ dgai/
│  ├─ app.py          # 单窗口 PySide6 界面
│  ├─ bridge.py       # 文件 IPC / 配置
│  ├─ planner2.py     # 可见盘面、卡牌规则提示、动作校验/兜底
│  ├─ controller.py   # 后台控制器：读盘→决策→内部动作
│  ├─ cards.py        # 12 张酒诡卡与梵诡知识库
│  ├─ vision.py       # Ollama / OpenAI 兼容模型客户端
│  ├─ installer.py    # 同步 mod、热重载设置、启动游戏
│  └─ mcp_server.py   # MCP stdio 服务
├─ scripts/selftest_cards.py             # 卡牌校验回归
├─ docs/                                 # 图标/界面截图
├─ legacy_click_version/                 # 早期读屏/模拟点击原型（不参与正式运行）
└─ dist/                                 # 打包产物
```

---

## 9. 常见问题

- **桥未连接 / 状态过期**：进入对局画面；点“重载游戏桥”；确认游戏目录 `ue4ss\Mods\DGAIBridge\Scripts\main.lua` 存在且 `mods.txt` 首行 `DGAIBridge : 1`（无 BOM）；首次开启热重载需重启游戏。
- **模型未就绪**：检查 Ollama/API 地址、模型名、Key；点“启动本地模型”。
- **AI 输出“模型输出不符合当前阶段要求，已改用本地安全策略”**：模型偏题，护栏已接管；属正常兜底。
- **卡在未知画面**：玩家手动推进到草稿/出牌/选杯/规则页后按 F10。
- **想退出**：按 F8 暂停，直接关闭窗口即可；游戏可继续手动操作。

## 10. 致谢
- Lua 反射使用游戏目录中已安装的 PukeyFramework（PukeyModKit / ckccbaize）；SDK/偏移参考 `reference/PukeyModKit`、`reference/winegod-trainer`。
- 卡牌/规则文本整理自游戏内说明与社区 Wiki。
- 仅用于单人游戏离线辅助与 AI 实验；请遵守游戏许可并自行备份存档。

---

## 11. 开源与开发

- 仓库：<https://github.com/ChenyangLT/DrunkenGoddess-AI-Bridge>
- 许可证：MIT（见 `LICENSE`）
- 运行要求：Windows 10/11、Python 3.10+（开发环境为 Python 3.14）、`pip install -r requirements.txt`；仅在安装了 UE4SS 的游戏目录上工作。
- 本地配置不入库：可把 `config.example.json` 复制为程序目录的 `config.json`（源码运行放在仓库根目录；安装版放在 exe 同目录），API Key 只保存在本机。
- UI 回归：`python scripts/ui_selftest.py`（模式互斥、运行时切换、置顶不重建窗口）与 `python scripts/selftest_cards.py`（12 张牌规则校验）。
