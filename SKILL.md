---
name: sync-meta-skills
description: 当用户提到“克隆元技能仓库”“更新元技能仓库”“同步元技能仓库”“把元技能仓库作为 git subtree 同步到技能同级目录”“用 git subtree pull 更新 create-skill 或 dynamic-soft-linking-skill”，或需要初始化、更新与 sync-meta-skills 技能目录同级的公共技能仓库时使用。产出：目标同级目录位于 Git 仓库内时，缺失仓库以 git subtree add、已加入仓库以 git subtree pull（均 --squash）更新到上游主分支最新；不在任何 Git 仓库内时回退普通 clone 与 fast-forward 更新；两种模式都附逐仓库动作、分支与 HEAD 报告。不要用于新建、修改或评审 SKILL.md（用 create-skill），不要用于搭建或更新整个工程队技能集合（用 init-or-update-engineering-team），也不要用于执行某个技能自身的业务任务
---

# sync-meta-skills

## 是什么

本技能把外部元技能代码仓库同步到 sync-meta-skills 技能的同级目录：同级目录位于 Git 仓库工作区内时，以该仓库为超级仓库、把每个仓库作为 git subtree 加入或更新；不在任何 Git 仓库内时回退为普通 clone 与 fast-forward 更新

| 要素 | 说明 |
| --- | --- |
| 输入 | 仓库 URL 清单（默认 `create-skill`、`dynamic-soft-linking-skill` 两项）、目标目录（默认 sync-meta-skills 技能目录的上级目录，即技能同级目录）、本机 git 凭据 |
| 输出 | 目标目录下的仓库内容（git subtree 前缀或普通 clone 目录）；逐仓库的“模式/动作/分支/HEAD/状态”报告 |
| 角色 | 工作空间维护者提出并验收；执行 Agent 运行脚本并核对结果 |
| 调用方式 | 模型按 description 自动触发；用户也可显式输入 `/sync-meta-skills` 调用 |
| 工具/资源 | `scripts/sync_meta_skills.py`（Python 3.7+ 标准库，调用本机 git 2.x 及其 git subtree；退出码 0 全部成功、1 有失败或冲突、2 参数或环境错误）；无第三方依赖 |
| 状态 | 待确认 → 已盘点并判定模式 → 已同步 → 已校验并交付 |

**连接关系**：仓库清单 + sync-meta-skills 技能同级目录 → 脚本判定 git subtree 或普通模式并 dry-run 盘点 → subtree add/pull 或 clone/fast-forward → 逐仓库校验 → 交付报告

## 为什么

帮团队里的工作空间维护者在初始化环境和日常更新时，把公共技能仓库可靠地放进技能同级目录并保持最新

- **场景**：新工作空间初始化，或隔一段时间把同级目录下的元技能仓库批量更新到上游主分支最新时；工作空间仓库需要以子树方式跟踪元技能内容，或工作空间本身不是 Git 仓库时
- **问题**：手工逐个 clone/pull 容易漏仓库、放错路径、忘记切回主分支；普通 clone 的内容游离在超级仓库之外，无法随工作空间一起提交；手工配 git subtree 又容易把前缀、分支和 --squash 写错，或把旧的普通 clone 目录误当子树更新
- **价值**：可预测（模式由目录位置决定，盘点→同步→校验固定）、安全（冲突与脏工作区只报告不改动）、可维护可复用（仓库清单与前缀规则可扩展）

## 怎么做

先填“是什么、为什么”，再定“约束、规则”，然后按 P→D→C→A 推进（约束与规则见文末）

### 流程

**运行模式**：第 2 步判定，第 3~4 步按模式取用

| 模式 | 判定条件 | 关键差异 |
| --- | --- | --- |
| git subtree | 目标目录（或最近的已存在上级目录）位于某个 Git 仓库工作区内 | 以仓库根为超级仓库，前缀取目标目录相对仓库根的路径加仓库名；新增用 `git subtree add --squash`，更新用 `git subtree pull --squash`；要求超级仓库无未提交改动 |
| 普通 clone/pull | 目标目录不在任何 Git 仓库工作区内 | 缺失仓库 `git clone`；已有仓库 `fetch` 后切默认分支并 `pull --ff-only` |

**P 计划**

整体终态条件：脚本退出码 0 且汇总行含 `失败 0` 与 `冲突 0`；目标目录与模式与第 1~2 步确认一致；清单内每个仓库在交付报告中恰有 1 条记录，含模式、动作、分支、HEAD 短哈希与状态，报告仓库数等于清单数；无未说明的失败项

| 关键任务 | 依赖 | 前馈（Guides） | 行动（Action） | 验收条件（Sensors） | 转向条件（Steering） |
| --- | --- | --- | --- | --- | --- |
| 1. 确认清单与目标目录（自由度：中） | 无 | 目标：定仓库清单、目标目录与运行前提；输入：用户消息与技能目录位置；边界：不预设 `--target`，不猜 URL | 从用户消息提取仓库 URL；未提供时用默认两项（`https://github.com/xudaren/create-skill.git`、`https://github.com/xudaren/dynamic-soft-linking-skill.git`）；确认目标目录：默认取 sync-meta-skills 技能目录的上级目录（按 `<技能目录>/scripts/..` 推导），用户显式给出路径时以用户为准；运行 `git --version` 与 `python --version` | 仓库清单计数 ≥1 且每项为 `https://`、`git@` 等 git 远程地址形式；目标目录路径可解析，未显式指定时与 sync-meta-skills 技能目录的上级目录一致；两条版本命令退出码均为 0 | 通过→2；清单为空或 URL 不可识别→R2 异常终止并列出待确认项；git 或 Python 缺失→R2 异常终止 |
| 2. 盘点目录、模式与冲突（自由度：低） | 1 | 目标：用只读 dry-run 定模式、动作与冲突；输入：仓库清单、目标目录、运行模式表；边界：盘点不改动磁盘 | 运行 `python scripts/sync_meta_skills.py --dry-run`；核对输出首行 `目标目录:` 等于第 1 步确认的目标目录；读取 `管理模式:` 行（git subtree 或 普通 clone/pull）；subtree 模式再核对 `超级仓库:` 路径与 `超级仓库状态: 干净`；逐项确认计划动作（SUBTREE_ADD/SUBTREE_PULL/CLONE/UPDATE）与目录名 | dry-run 退出码 0；输出含 `管理模式:` 行且取值为两种模式之一；每个仓库恰好有 1 条 `计划:` 行；汇总行含 `冲突 0`；subtree 模式下含 `超级仓库:` 与 `超级仓库状态: 干净` 两行；普通模式下无 `超级仓库:` 行 | 通过→3；目标目录或模式不符→R3 修正路径后重验本任务；出现 `CONFLICT`→R2 异常终止并列出待确认项；`超级仓库状态` 非干净→R3 提交或清理后重验本任务；参数错误→R3 修正命令后重验本任务 |
| 3. 执行同步（自由度：中） | 2 | 目标：按盘点动作完成同步；输入：dry-run 结果与脚本；边界：单仓库失败不阻塞其余仓库，失败残留只报告不清理 | 运行脚本并去掉 `--dry-run`；subtree 模式对缺失仓库执行 `git subtree add --squash`、对已加入仓库执行 `git subtree pull --squash`；普通模式对缺失仓库 clone、对已有仓库 fetch 后切默认分支并 `pull --ff-only`；单个仓库失败时继续处理其余仓库 | 脚本退出码 0；汇总行含 `失败 0` 与 `冲突 0`；每个仓库输出 `结果: OK` 且 `结果:` 行含 `HEAD=`；subtree 模式每个仓库输出 `前缀:`；普通模式更新仓库 `git status -sb` 首行不含 `[behind` | 通过→4；单仓库失败且超级仓库仍干净→R4 用 `--repo` 只重跑失败项一次；失败后超级仓库出现未提交残留→R2 异常终止并列出人工清理项；仍失败→R6 升级 |
| 4. 校验与交付（自由度：中） | 3 | 目标：核对同步结果并交付报告；输入：脚本输出、超级仓库或目标目录；边界：不手工改写仓库内容或提交 | subtree 模式对每个前缀运行 `git -C <超级仓库> ls-tree -r --name-only HEAD -- :(literal)<前缀>` 与 `git -C <超级仓库> log -1 --oneline`；普通模式对每个仓库运行 `git -C <目标目录>/<仓库名> log -1 --oneline` 与 `git -C <目标目录>/<仓库名> status -sb`；核对目标目录、模式、仓库数量、HEAD 与脚本输出一致；把模式、动作、分支、HEAD、失败原因写入交付报告 | 报告仓库数等于清单数；subtree 模式每个前缀 `ls-tree` 退出码 0 且输出行数 ≥1，超级仓库 HEAD 非空并与脚本输出一致；普通模式每个仓库 `git log -1 --oneline` 退出码 0 且输出非空，`git status -sb` 首行含 `origin/`；目标目录与模式与第 2 步一致；无未说明的失败项 | 通过→R1 正常终止；缺项→R3 补齐后重验本任务；无法解决→R6 升级 |

**D 执行**

按依赖顺序推进关键任务：依赖满足后执行行动，每个关键任务内部走内层操控循环

**C 检查**

对照整体终态条件做整体验收，并核对约束与规则（触碰约束→R2；违反规则→R3 或 R6），记录事前判断与实际结果的偏差（哪里符合、哪里不符、为什么）

**A 改进**

整体通过则按任务 4 交付并总结，偏差与总结回灌修订框架、规则或脚本时须人工核实，不能静默修改；未通过按全局转向条件路由

全局转向条件（表内转向条件留空时沿用）：

- R1 正常终止：四个关键任务全部完成且整体终态条件验收通过时，输出逐仓库报告并结束
- R2 异常终止：仓库清单为空、URL 无法识别、目标目录冲突且用户未确认、超级仓库脏且无法清理、模式所需 git 能力不可用（如缺少 git subtree）或 git 不可用时停止并列出待确认问题
- R3 修正（内层）：验收条件不满足且原因明确，或违反规则但可最小修正时，最小修正后重验该关键任务
- R4 重试（内层）：脚本或网络出现明确失败且有新假设时，用 `--repo` 只重跑失败仓库一次
- R5 重新规划（回外层 P）：关键任务、依赖、整体终态条件或边界有缺陷或需变更时，回 P 修正关键任务表与整体终态条件后重新推进
- R6 升级（跳出双层循环）：同一仓库同一验收项连续 3 轮仍不通过，或违反规则且无法自行修正时停止，报告错误输出、已尝试命令与需要的人工决策

### 约束

边界与硬约束：边界是哪些代价不能用来换取结果，硬约束是无条件执行的整体限制（如法律法规、时间、空间、信息、能量等）

- 边界：不覆盖或替换目标位置已有内容——目标位置存在未被超级仓库跟踪的非空目录、前缀已被跟踪但缺少 `git-subtree-dir` 或 `git-subtree-split` 标记、或同名路径不是目录时，不执行 add/pull；唯一例外是 `subtree add` 前清理目标位置已存在的空目录
- 边界：不丢弃本地改动——不运行 `git reset --hard`、`git clean`、`git checkout --force`、`git stash drop` 或 `git push`；超级仓库或子树目录有未提交改动时只报告，不提交、不清理
- 边界：不自动清理失败残留——subtree 或 clone 命令失败后只报告可能残留的未提交改动、目录或部分内容，不自动执行 reset、clean 或 checkout 清理
- 边界：不手工创建提交——除 `git subtree add/pull` 自动产生的提交外，不运行 `git commit`、`merge`、`rebase`、`push`
- 边界：不扩大同步范围——不 clone 清单外仓库，除非用户明确给出 URL；不把仓库放进技能目录内部，除用户显式传 `--target` 外目标只能是 sync-meta-skills 技能目录的上级目录
- 硬约束（真实性）：不把失败或冲突说成成功；脚本退出码非 0 或仓库 HEAD 为空时如实报告
- 硬约束（安全）：不写入或索取凭据；复用本机 git 凭据，不在命令、脚本或报告中写入 Token、密码
- 硬约束（技术）：只使用 Python 3.7+ 标准库，不引入第三方依赖；只调用本机 git 2.x 及其 git subtree

### 规则

- 目标目录默认取 sync-meta-skills 技能目录的上级目录（按 `<技能目录>/scripts/..` 推导，与当前工作目录无关）；用户显式传 `--target` 时以用户为准
- 模式由目标目录位置决定：目标目录或其最近已存在上级位于某个 Git 工作区时用 git subtree，超级仓库取 `git rev-parse --show-toplevel` 的结果；否则用普通 clone/pull，不自动执行 `git init`
- 目录名取仓库 URL 末段并去掉 `.git`，不另起别名；subtree 前缀取“目标目录相对超级仓库根”的路径加仓库名，统一使用正斜杠
- subtree 一律使用 `--squash`：新增为 `git -C <超级仓库> subtree add --prefix=<前缀> <url> <默认分支> --squash`，更新为 `git -C <超级仓库> subtree pull --prefix=<前缀> <url> <默认分支> --squash`；新增与更新统一使用 squash，避免同一前缀混用两种历史形态
- 判断“已加入过”以超级仓库提交信息为准：同一提交必须同时出现 `git-subtree-dir: <前缀>` 与 `git-subtree-split:` 标记才视为可用 `subtree pull` 的子树；前缀已被跟踪但缺标记时按冲突处理，不猜测迁移
- 主分支以 `git ls-remote --symref <url> HEAD` 返回的 `ref: refs/heads/<分支>` 为准，缺失时依次回退 `main`、`master`；都无法确定时按失败处理
- 普通模式更新使用 `git fetch` → 切到 origin 默认分支 → `git pull --ff-only`；origin 默认分支以 `refs/remotes/origin/HEAD` 为准，缺失时依次回退 `main`、`master`；不做 merge 或 rebase
- Windows 长路径：所有 git 调用统一带 `-c core.longpaths=true`，使深层路径技能文件（如 dynamic-soft-linking-skill）在 subtree 检出与普通 clone 中正常落地
- 逐仓库独立处理：一个仓库失败不阻塞其余仓库，最终汇总成功、失败与冲突计数
- 机械动作由 `scripts/sync_meta_skills.py` 承担；模型只负责确认清单、运行脚本、核对输出与报告，不手工改写仓库内容
- 交付报告逐仓库列出模式（git subtree 或普通）、动作（SUBTREE_ADD/SUBTREE_PULL/CLONE/UPDATE）、分支、HEAD 短哈希与状态；失败项附原因与下一步
- 脚本退出码语义固定：0 全部成功（含已是最新）、1 至少一个仓库失败或冲突、2 参数、目标路径或环境错误
