# multi_agent_watch —— 多智能体监控面板（以 codex_quota 为模板）

横屏 320×240 的自定义数据插件 + 屏幕样式：汇总本机多个智能体（DSH provider）的今日/本月用量，
并标出「当前使用的智能体」。视觉语言与 `codex_quota` 完全一致（同心双环 + 信息卡 + 页脚，同一套配色/字体/边框）。

## 文件

| 文件 | 作用 |
|---|---|
| `plugin.json` | 插件清单（protocol 2）：配置面板、绑定样式、动作 |
| `main.py` | 采集器：`collect(config_json)` → 聚合对象；`list_agents(context)` → 动作 |
| `style_multi_agent_watch.py` | 设备端样式：`draw_visible` / `draw_dirty` / `create_dirty_regions` |

## 数据来源（全部本机、无需联网）

| 文件 | 用途 |
|---|---|
| `~/.dsh/dsh-bill/records.jsonl` | 逐次调用记录：provider / model / token / 花费 → 今日花费、调用数、token、主力模型 |
| `~/.dsh/dsh-usage/usage-ledger.json` | 按天/provider/model 聚合 → 本月花费（今日用 records 覆盖，因为账本今日 cost 常为 0） |
| `~/.dsh/dsh-usage/provider-snapshots.json` | provider → 展示名 |

records.jsonl 只读尾部 4 MB，遇到早于今日的记录即停止，避免每次轮询全量解析。

## 可配置：选择性调用不同的数据（v1.1.0）

| 配置项 | 选项 | 说明 |
|---|---|---|
| **统计指标** `metric` | 花费金额 / 调用次数 / Token 用量 | 决定圆环占比、每行数值、页脚合计按哪个指标算 |
| **统计时间窗** `window` | 今日 / 本月 | 决定外环与每行数值的时间范围（内环恒为本月占比，做对比） |
| **只统计这些智能体** `agent_filter` | 逗号分隔，如 `yysd,deepseek-official`；留空=全部 | 白名单过滤，只把关心的智能体拉进面板 |
| **当前使用的智能体** `current_agent` | `auto`（今日该指标最高）/ 指定 provider | 高亮行 + 标题栏 + 圆环都跟着它变 |
| **面板显示数量** `max_agents` | 2～4 | 右侧列表行数 |
| **金额单位** `unit` | 默认 `¥` | 只在 `metric=cost` 时用得上 |

## 「当前使用的智能体」怎么选
## 面板布局（320×240 横屏）

```
┌───────────────────────────────────────────────┐
│ AGENTS                          [当前智能体]  │
├──────────────────────┬────────────────────────┤
│   TODAY COST SHARE   │ ① 智能体A  ¥0.85  ▓▓▓  │
│      ┌───────┐       │ ② 智能体B  ¥0.00  ░    │
│      │ 100%  │       │ ③ 智能体C  ...         │
│      │ ¥0.85 │       │ ④ 智能体D  ...         │
│      └───────┘       │                        │
│   MONTH SHARE(内环)  │  选中行带青色边框 NOW   │
├──────────────────────┴────────────────────────┤
│ UPDATE hh:mm:ss   3 AG          COST ¥0.85    │
└───────────────────────────────────────────────┘
```

> 这是**横屏**样式（和上游 `style_boot` 一样），板子要横着拿才是正的；竖着拿画面会转 90°。

## 安装与验证

```powershell
# 插件（PC 端）
Copy-Item -Recurse -Force plugins\multi_agent_watch "$env:LOCALAPPDATA\PicoMonitor\customData\"

# 样式（设备端，文件名必须是 style_<name>.py）
mpremote connect COM67 fs cp plugins\multi_agent_watch\style_multi_agent_watch.py :customStyles/style_multi_agent_watch.py
```

已实测：
- 应用侧被识别为插件（`CustomDataManager` 扫描到 `multi_agent_watch`）
- 设备侧 `import` 成功：`IMPORT_OK multi_agent_watch 多智能体监控 320 240 True`，8 个脏区
- 真机端到端渲染：当前 `Yysd`，今日 ¥2.35 / 419 调用 / 102M tokens，本月 ¥15.13

## 不含依赖

没有 `requirements.txt` —— 纯标准库，应用不会给它建独立 venv，也就不需要联网装包。

## 显示限制与排版修复（v1.1.1）

**设备字体只有 5×7 ASCII**（`font_screen_2inch.py` = `FONT_5X7` + 少量重绘字形），所以：

- 画 `¥`、中文会变成乱码方块 → 插件把单位自动转 ASCII（`¥→Y`，`￥→Y`），默认单位改为 **`Y`**；
  想用别的就填 `Y` / `CNY` / `$` 这类纯 ASCII。
- 样式里所有文本都过一遍 `_ascii()`，非 ASCII 字符直接丢弃，**理论上不会再出现乱码**。

排版按像素宽度动态排版，避免重叠：

| 位置 | 修法 |
|---|---|
| 标题栏 | 右侧先算出时间文本宽度，再给智能体名称分配剩余宽度并截断 |
| 智能体行 | `NOW` 角标固定在右上；名称可用宽度 = 卡片宽 - 数值宽 - 角标/间距；数值下移到第二行，不再压角标；占比条移到行底 |
| 圆心 | 内孔半径放大到 42px；数值优先整串 scale2，其次整串 scale1，最后才截断 |
| 图例 | 左侧「TODAY/MONTH SHARE」限宽 82px，右侧「MONTH SHARE」右对齐，两者之间留 28px 空隙 |
| 页脚 | 时间 / 智能体数 / 指标合计 三段固定 x 位置，合计右对齐并限宽 120px |

回归测试（桩画布）：4 种指标组合 × 全文检查 `ASCII-only`、`不越界`、`y 相交时不重叠` → **PROBLEMS: 0**。

## v1.1.2 版面调整（按截图批注）

1. **金额单位改 CNY** —— `plugin.json` 的 `unit` 默认值 = `CNY`，数值显示成 `CNY0.94`；样式仍会自动把非 ASCII 字符过滤掉。
2. **左上角标题改成"当前智能体名字"** —— 原来固定在左侧的 `AGENTS` 字标去掉，改为大号青色显示 `current_name`（超宽自动截断）；右上角只留小号时间。
3. **圆环图例移到右列留白** —— 原来图例压在圆环顶部；现在按卡片数量动态计算位置（`31 + 行数*42 + 2`），画在最后一张卡片下方的空白处，空间不足（4 行）时自动隐藏，绝不覆盖卡片。
4. 圆环同步放大（半径 62→68，圆心 y 上移 2），圆心改为「占比 % / 数值 / 指标 / 时间窗 SHARE」四行。

回归测试仍是 **PROBLEMS: 0**（ASCII-only / 不越界 / y 相交不重叠，4 种指标组合）。

## v1.2.0 智能体显示名（左上角大字）

左上角原本显示 provider 内部 id（`yysd`、`deepseek-account`…），现在改成**产品级名称**，优先级：

1. 配置项 **`name_map`**（`provider=名字`，逗号分隔）—— 最高优先级，可随时改
2. provider 快照里的 `displayName`（若它不等于 id 本身）
3. **内置映射** `DEFAULT_NAME_MAP`：

| provider id | 显示名 |
|---|---|
| `yysd` | **CCSwitch** |
| `deepseek-official` / `deepseek-account` | DeepSeek |
| `openai-codex` | Codex |
| `workbuddy` | WorkBuddy |
| `kimi-coding` | Kimi |
| `minimax` / `minimax-cn` | MiniMax |
| `moonshotai` / `moonshotai-cn` | Moonshot |
| `opencode-go` | OpenCode |
| `openrouter` | OpenRouter |
| `zai` / `zai-coding-cn` | Z.ai |
| `vision-toolkit-yysd` | Vision |

举例：`name_map` 填 `yysd=CC Switch, deepseek-account=DS` 就会覆盖成这两个名字。

另外行内名称优先于数值：数值太宽时会自动降一级字号，保证 `CCSwitch` 这种名字不被截断。

## v1.2.1 按真机照片修版面

先在设备上量出真实字宽（`canvas.text_width`）：**scale1 = 6px/字符，scale2 = 12px/字符**，再据此重排：

| 问题 | 修法 |
|---|---|
| 行内数值被右边界裁掉 | 数值右对齐边界 313 → **309**（距卡片右边框 8px）；数值宽度先按 scale2 试算，放不下就降 scale1 |
| 名称被截成 `CCSwit.` | 去掉右上角 `NOW` 角标（改用**左侧 3px 青色强调条**表示当前行），名称宽度保底 8 个字符 |
| 圆心 `TODAY SHARE` 压到环壁 | 删掉这一行；孔内只留「占比% / 数值 / 指标」三行（y=84 / 106 / 132，孔半径 48 完全容纳） |
| 页脚 `UPDATE 02:38:18` 与 `2 AG` 重叠 | 三段改为**按实测字宽动态定位**：`count_x = 8 + text_width(UPDATE …) + 10`；右侧合计右对齐 309，并按剩余宽度裁剪 |

## v1.2.2 排版根因：text_width 在 scale1 下低估 33%

在设备上直接扫画布像素量真实渲染宽度，结果：

| 文本 | scale | `text_width` 报的 | 实际渲染 | 偏差 |
|---|---|---|---|---|
| `CNY1.01` | 2 | 84 | 80 | ≈ 准确 |
| `CNY1.01` | 1 | 42 | **55** | **+31%** |
| `UPDATE 02:42:24` | 1 | 90 | **120** | **+33%** |
| `TODAY SHARE` | 1 | 66 | **87** | **+32%** |

所以之前"页脚文字重叠""右侧数值被裁"的锅都在这：**scale1 排版全部算窄了三分之一**。修法：样式内部统一用
`_advance()`（scale1 ×1.33、scale2 ×1.0，+1px 余量）代替 `canvas.text_width` 做所有排版与右对齐；
另外名称在第一行、数值在第二行，**各自独占整行宽度**（原来预算把它们算在同一行，互相挤占）。

### 设备像素自检（不靠照片）

在设备上渲染后扫描画布，结果：

| 检查 | 结果 |
|---|---|
| 卡片内文字最右像素 | **308**（卡片右边框 317，留 9px）✅ |
| 页脚 `UPDATE…` 与 `2 AG` | `UPDATE…` 结束于 127，`2 AG` 从 138 开始，中间 **11px 空白** ✅ |
| 页脚计数与合计之间 | 145..154 有 10px 空白 ✅ |
| 标题栏名称与时钟 | 名称结束 102、时钟开始 269 ✅ |
| 圆心文字 | x 47..138 / y 70..161，孔为 x 45..141 / y 68..164，完全在孔内 ✅ |
