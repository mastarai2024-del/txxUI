# txxUI

根据需求文档或原型，在 MasterGo 中绘制可编辑 UI。从项目登记规范、运行页面或认可原稿建立基线，按同页面、同状态提取布局、字体、图标、颜色与组件角色，优先复用真实组件；仅无规范的全新 Web 营销页按需以 `--mode web` 调用 Taste，原生 App 与有规范产品触发熔断跳过 Taste。

txxUI 与 [txxprd](https://github.com/mastarai2024-del/txxprd) 配合：txxprd 写清需求，txxUI 按任务与 PRD 归属确定画布，再把最终画板、截图和未决项交回文档流程。

| 技能 | 负责的交付 |
|---|---|
| txxprd | PRD、业务规则、流程、验收标准、飞书文档宽表与配图口径、HTML 附件位置及写后回读 |
| txxUI | MasterGo 入口页面、真稿克隆与 6 项视觉红线、组件与自动布局、配套 HTML 交互原型界面规范与 2× 截图交付 |

> 适用边界：仅用于 MasterGo 设计稿协作及配套产品需求 UI／单文件 HTML 交互原型；个人独立网站、纯源码级前端改造或非 MasterGo 视觉设计任务不启用 `txxui`。

显示名为 **txxUI**，技能标识和调用名为 **txxui / $txxui**。

## 当前维护版

当前项目提供业务行为、设计参数、字体约定和目标层级。技能提供设计核对和交付方法。[变更记录](CHANGELOG.md)

## 使用

```text
使用 $txxui，根据这份 PRD 在 MasterGo 绘制可编辑 UI 设计稿。
新画布建在项目确认的父页面下；同一任务续做复用原画布，另一份 PRD 的其他需求另建画布。
已有原稿只读，可复制到目标；保留原稿风格，图片需要独立保存。
```

```text
使用 $txxui，按这张现有 App 菜单调整当前画板，
并检查同组页面里已授权范围内的菜单、弹窗和按钮是否需要统一。
```

可以提供飞书文档、完整导出内容、HTML 原型、截图或 MasterGo 画板。需求缺少关键规则时会指出具体缺口；已明确的目标和授权不重复询问。

运行地址、设计参数与素材来源保存在项目记录，从[运行页面基线](references/design-baseline-and-style.md#1-运行页面基线)查找当次实际入口。

既有页面视觉修改可使用 `scripts/contact_sheet.py --pairs /path/to/pairs.json --output /path/to/paired.png` 生成左前右后的对照及来源索引，路径相对清单解析；详见[修改前后配对](references/layout-and-review.md#修改前后配对)。原图保持不变，工具检查不代替视觉或实机验收。与 txxprd 协作时共用已有任务记录，登记本轮确认及受影响资产。

画布按[任务与 PRD 归属规则](SKILL.md#画布按任务与-prd-归属)选择：新设计在已确认的父页面下新建独立需求子页面，同一任务续做复用；另一份 PRD 的其他需求另建，用户明确指定目标时优先遵从。

## 安装与多宿主适配

先确认目标目录不存在，再按宿主技能目录克隆（如 Codex、Antigravity `~/.gemini/config/skills/txxui`、Claude 或共享 `.agents/skills`；Codex 与多宿主统一按 `SKILL.md` 及 `agents/openai.yaml` 生效）：

```bash
git clone https://github.com/mastarai2024-del/txxUI.git "${CODEX_HOME:-$HOME/.codex}/skills/txxui"
```

安装后在能重新发现技能的会话中使用 `$txxui`。已有同名技能时先备份和比较，再决定更新方式。

无既有规范的全新 Web 营销页首次设计、优化或视觉评审时，txxUI 会以 `--mode web` 检查并加载 Taste，缺失时安装完整技能目录；已有完整版本直接复用，不覆盖或自动升级。原生移动端 App 与已登记明文设计规范的既有产品一律通过 `--mode app` / `--has-project-spec` 熔断跳过 Taste，不引入网页审美规则。也可以在安装后按需检查依赖：

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/txxui/scripts/ensure_taste.py" --mode web
python3 "${CODEX_HOME:-$HOME/.codex}/skills/txxui/scripts/ensure_taste.py" --mode app
```

脚本需要 Python 3。优先复用 `.gemini/config/skills`、Codex、共享 Agent 和 Claude 技能目录下的 `design-taste-frontend` / `taste-skill`；新安装默认进入 Codex 技能目录。来源为 [官方 Taste v2](https://github.com/Leonxlnx/taste-skill/tree/f624f37a8c650b9cc550253104925efe4c8de246/skills/taste-skill)，固定提交，包含 references、scripts、library 和 assets。优先使用本机官方 skill-installer；没有该辅助工具时，用 Python 标准库下载同一固定提交的档案，仅提取目标技能目录，不执行下载内容。安装中断、离线或已有目录不完整时会返回具体错误并保留原目录。

返回的 `skill_file` 可由 Agent 直接读取，本次任务即可使用；新技能在下一轮对话的技能发现列表中可用。`--check-only` 只检查；`--mode app` 或 `--has-project-spec` 直接返回 `skipped` 并退出 `0`；`--skills-root /path/to/isolated/skills` 仅在指定目录检查和安装，适合隔离验证。

Taste 完整流程原本面向营销网页，仅在 `--mode web` 无既有规范时启用；App、后台和已有规范产品一律走项目视觉基线与字体统一规则（见[字体统一规则](SKILL.md#字体统一规则)与[Taste 依赖与项目适配](references/design-baseline-and-style.md#3-taste-依赖与项目适配)），不套用网页配色、图片数量、动画数或禁分隔线／禁圆角限制。

运行 MasterGo 流程**强制默认通过 `ego-browser` 后台隔离浏览器独立 `taskSpace` 单标签访问 MasterGo 网页端**完成读查、克隆、绘制、改稿与 2× 导图（不抢焦点、不打断操作、用完立即 `task.finish({ keep: [] })` 清理）；**严禁未经用户明确同意主动打开、唤醒或拉前台 MasterGo 桌面端**，仅当网页端确实连不通或确缺对应能力且经用户明确同意时，才回退桌面端与当前环境可用的 MasterGo MCP。读取飞书文档需要 txxprd 或其他可用的飞书读取工具；已经提供完整文档内容时不依赖飞书连接。

技能不会自动修改 MCP 配置、升级插件、购买图片或发布应用。具体工具参数和生成后 QA 门禁，以当前 MasterGo server 为准。

## 里面有什么

1 层星型文档结构（主入口统一路由到 5 根单一职责支柱，支柱间零循环引用）：

- [SKILL.md](SKILL.md)：适用边界、顶置硬门禁速查卡（含三层规范发现与 Taste 应用熔断）、23 项最短路径路由、字体统一规则与交付约束。
- [绘制流程与交接](references/workflow.md)：输入分级、缺图两分法、HTML 交互原型硬规范、状态清单、画布归属与四方同步核销。
- [MasterGo 工具路由](references/mastergo-tools.md)：网页单标签默认主通道（桌面端仅断连兜底）、开工前零自造门禁、批量一次收口、`/swarm` 权限分工与异步写入对账。
- [设计基线与风格](references/design-baseline-and-style.md)：反简陋 UI 6 条速查、运行页面基线、设计师定稿角色表、Taste 依赖与页面分支适配、改稿复盘与四层沉淀（项目私有视觉画像按项目、模块和版本存于项目记录）。
- [组件、布局与素材](references/components-layout-and-assets.md)：组件外观与实例继承、共享范围查询、自动布局与 2 分钟长文案冒烟、灰框排查、原生复制独立性、局部位图严格保持及二维码／形状保真。
- [布局与视觉验收](references/layout-and-review.md)：控件位置、折叠／紧凑列表／规则对照／弹窗文案、指标与横竖屏／折叠屏适配、底层定位纠偏、交付前 6 项单页 100% 实图视觉红线及修改前后配对。
- [任务与交接模板](templates/ui-task.md)：项目私有状态记录及 txxprd 交接。
- [行为回归请求](evals/requests.md) / [走查情景](evals/scenarios.md)：维护期脱敏回归输入与决策走查标准。

## 本地辅助脚本

### HTML 原型可见文本校验（`scripts/html_lint.py`）

`scripts/html_lint.py` 仅使用 Python 3 标准库解析 HTML 可见文本（自动剔除 `<script>`、`<style>` 和 HTML 注释，同时覆盖点击后展开的弹层／隐藏态 DOM 与表单可见属性），用于交互原型交付前 1 秒拦截内部状态编码（`[SPCMDFQ]\d{2}`）、内部补画／参照过程词、AI／技能元词、冗余「评审条件／功能演示」栏文案，以及按需传入的项目禁用词（`--ban-term` 配合 `--ignore-term` 豁免合法主体／URL）与单字重字体伪粗体（`--check-single-weight-bold`）：

```bash
python3 scripts/html_lint.py /path/to/prototype.html
python3 scripts/html_lint.py --ban-term OldBrand --ignore-term OldBrandLegal --check-single-weight-bold DisplayNum /path/to/prototype.html
python3 scripts/html_lint.py --json /path/to/prototype.html
```

0 违规返回退出码 `0`，存在违规返回 `1`，文件路径或编码错误返回 `2`。

### 截图总览工具（`scripts/contact_sheet.py`）

`scripts/contact_sheet.py` 只读取本地图片，生成编号总览和 JSON 索引，不连接任何外部服务。需要 Python 3 和 Pillow；可复用已有环境，缺少依赖时在虚拟环境中安装。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Pillow
.venv/bin/python scripts/contact_sheet.py \
  --output /path/to/private-review/overview.png \
  --columns 4 --thumb-width 320 \
  /path/to/private-review/shots/*.png
```

工具保留原图，缩略图保持比例，序号通过同名 `.json` 文件映射到输入。已有输出默认拒绝覆盖，确需覆盖时加 `--overwrite`。总览只能辅助目检，不能证明画布写入或设计验收通过。

## 验证边界

这份技能来自实际绘制与修正过程。发布前进行了技能格式检查、引用检查、脱敏检查、流程情景走查，以及截图工具测试。整理技能本身没有重新改写业务画布；MasterGo 的版本变化仍需按实际接口检查。

本仓库的主分支是可安装来源。维护时先建独立分支/worktree；工具输出、业务材料、截图、凭证和临时记录不进入 Git。

本地测试：`python3 -m unittest discover -s tests -v`，覆盖 HTML 原型可见文本校验脚本（`html_lint.py`）、截图总览／前后配对工具（`contact_sheet.py`）和 Taste 依赖（`ensure_taste.py`）的复用、缺失安装、幂等、失败清理、旧目录保护等分支。行为决策的走查场景见 [evals/scenarios.md](evals/scenarios.md)，需要结合当前工具规则判断，不能当作已执行的画布测试。
