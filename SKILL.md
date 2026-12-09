---
name: sync-meta-skills
description: 当用户提到“克隆元技能仓库”“更新元技能仓库”“把元技能仓库作为 git subtree 同步到技能同级目录”“用 git subtree pull 更新 create-skill 或 dynamic-soft-linking-skill”，或需要初始化、更新与 sync-meta-skills 技能目录同级的公共技能仓库时使用。产出：目标同级目录位于 Git 仓库内时，缺失仓库以 git subtree add、已加入仓库以 git subtree pull（均 --squash）更新到上游主分支最新；不在任何 Git 仓库内时回退普通 clone 与 fast-forward 更新；两种模式都附逐仓库动作、分支与 HEAD 报告。不要用于新建、修改或评审 SKILL.md（用 create-skill），不要用于搭建或更新整个工程队技能集合（用 init-or-update-engineering-team），也不要用于执行某个技能自身的业务任务
---

# sync-meta-skills

## 是什么

本技能把外部元技能代码仓库同步到 sync-meta-skills 技能的同级目录：同级目录位于 Git 仓库工作区内时，以该仓库为超级仓库、把每个仓库作为 git subtree 加入或更新；不在任何 Git 仓库内时回退为普通 clone 与 fast-forward 更新

| 要素 | 说明 |
| --- | --- |
| 输入 | 仓库 URL 清单（默认 `create-skill`、`dynamic-soft-linking-skill` 两项）、目标目录（默认 sync-meta-skills 技能的同级目录，即技能目录的上级目录）、本机 git 凭据 |
| 输出 | 目标目录下的仓库内容（git subtree 前缀或普通 clone 目录）；逐仓库的“模式/动作/分支/HEAD/状态”报告 |
| 角色 | 工作空间维护者提出并验收；执行 Agent 运行脚本并核对结果 |
| 调用方式 | 模型按 description 自动触发；用户也可显式输入 `/sync-meta-skills` 调用 |
| 工具/资源 | `scripts/sync_meta_skills.py`（Python 3.7+ 标准库，调用本机 git 2.x 及其 git subtree）；无需第三方依赖 |
| 状态 | 待确认 → 已盘点并判定模式 → 已同步 → 已校验并交付 |

**连接关系**：仓库清单 + sync-meta-skills 技能同级目录 → 脚本判定 git subtree 或普通模式并 dry-run 盘点 → subtree add/pull 或 clone/fast-forward → 逐仓库校验 → 交付报告

## 为什么

帮团队里的工作空间维护者在初始化环境和日常更新时，把公共技能仓库可靠地放进技能同级目录并保持最新

- **场景**：新工作空间初始化，或隔一段时间把同级目录下的元技能仓库批量更新到上游主分支最新时；工作空间仓库需要以子树方式跟踪元技能内容，或工作空间本身不是 Git 仓库时
- **问题**：手工逐个 clone/pull 容易漏仓库、放错路径、忘记切回主分支；普通 clone 的内容游离在超级仓库之外，无法随工作空间一起提交；手工配 git subtree 又容易把前缀、分支和 --squash 写错，或把旧的普通 clone 目录误当子树更新
- **价值**：可预测（模式由目录位置决定，盘点→同步→校验固定）、安全（冲突与脏工作区只报告不改动）、可维护可复用（仓库清单与前缀规则可扩展）

## 怎么做

### 流程

按顺序执行；每一步的验收条件全部满足才能进入下一步；不满足时按本步转向条件与全局转向规则处理

**运行模式**：第 2 步按目标目录位置判定，第 3~4 步按模式取用

| 模式 | 判定条件 | 关键差异 |
| --- | --- | --- |
| git subtree | 目标目录（或最近的已存在上级目录）位于某个 Git 仓库工作区内 | 以仓库根为超级仓库，前缀取目标目录相对仓库根的路径加仓库名；新增用 `git subtree add --squash`，更新用 `git subtree pull --squash`；要求超级仓库无未提交改动 |
| 普通 clone/pull | 目标目录不在任何 Git 仓库工作区内 | 缺失仓库 `git clone`；已有仓库 `fetch` 后切默认分支并 `pull --ff-only` |

| 运转步骤（Guides） | 做什么（Action） | 验收条件（Sensors） | 转向条件（Steering） |
| --- | --- | --- | --- |
| 1. 确认清单与目标目录 | 从用户消息提取仓库 URL；未提供时用默认两项；确认目标目录：默认取 sync-meta-skills 技能目录的上级目录（即技能同级目录），用户显式给出路径时以用户为准；运行 `git --version` 与 `python --version` | 仓库清单计数 ≥1 且每项为 `https://` 或 `git@` 形式；目标目录路径可解析，未显式指定时与 sync-meta-skills 技能目录的上级目录一致；两条版本命令退出码均为 0 | 通过→2；清单为空或 URL 不可识别→异常终止并列出待确认项；git/Python 缺失→异常终止 |
| 2. 盘点目录、模式与冲突 | 运行 `python scripts/sync_meta_skills.py --dry-run`；核对输出首行 `目标目录:` 等于 sync-meta-skills 技能目录的上级目录；读取 `管理模式:` 行（git subtree 或普通 clone/pull）；subtree 模式再核对 `超级仓库:` 路径与 `超级仓库状态: 干净`；逐项确认计划动作（SUBTREE_ADD/SUBTREE_PULL/CLONE/UPDATE）与目录名 | dry-run 退出码 0；输出含 `管理模式:` 行且取值为两种模式之一；每个仓库恰好有 1 条 `计划:` 行；汇总行含 `冲突 0`；subtree 模式下含 `超级仓库:` 与 `超级仓库状态: 干净` 两行；普通模式下无 `超级仓库:` 行 | 通过→3；目标目录或模式不符→修正路径后重试本步；出现 `CONFLICT`→向用户确认或异常终止；`超级仓库状态` 非干净→先提交或清理后重试本步（修正）；参数错误→修正命令后重试本步 |
| 3. 执行同步 | 运行脚本并去掉 `--dry-run`；subtree 模式对缺失仓库执行 `git subtree add --squash`、对已加入仓库执行 `git subtree pull --squash`；普通模式对缺失仓库 clone、对已有仓库 fetch 后切默认分支并 `pull --ff-only`；单个仓库失败时继续处理其余仓库 | 脚本退出码 0；汇总行含 `失败 0` 与 `冲突 0`；每个仓库输出 `结果: OK`；subtree 模式每个仓库输出 `前缀:` 且 `结果:` 行含 `HEAD=`；普通模式更新仓库 `git status -sb` 首行不含 `[behind` | 通过→4；单仓库失败且超级仓库仍干净→按错误信息用 `--repo` 只重跑失败项一次；失败后超级仓库出现未提交残留→按报告人工检查并清理后再从本步重试，无法清理→异常终止；仍失败→在 4 记录后异常终止 |
| 4. 校验与交付 | subtree 模式对每个前缀运行 `git -C <超级仓库> ls-tree -r --name-only HEAD -- :(literal)<前缀>` 与 `git -C <超级仓库> log -1 --oneline`；普通模式对每个仓库运行 `git -C <目标目录>/<仓库名> log -1 --oneline` 与 `git -C <目标目录>/<仓库名> status -sb`；核对目标目录、模式、仓库数量、HEAD 与脚本输出一致；把模式、动作、分支、HEAD、失败原因写入交付报告 | 报告仓库数等于清单数；subtree 模式每个前缀 `ls-tree` 退出码 0 且输出行数 ≥1，超级仓库 HEAD 非空并与脚本输出一致；普通模式每个仓库 `git log -1 --oneline` 退出码 0 且输出非空，`git status -sb` 首行含 `origin/`；目标目录与模式与第 2 步一致；无未说明的失败项 | 通过→正常终止；缺项→修正后重验本步；无法解决→升级 |

**全局转向规则**：正常终止=四步验收全部通过后输出逐仓库报告并结束；异常终止=清单为空、URL 无法识别、目标目录冲突且用户未确认、模式所需 git 能力不可用（如缺少 git subtree）或 git 不可用时停止并列出待确认问题；重试=脚本或网络出现明确失败且有新假设时，用 `--repo` 只重跑失败仓库一次；修正=验收条件不满足且原因明确时，最小修正后重验该步；升级=同一仓库连续 3 轮仍失败时停止，报告错误输出、已尝试命令与需要的人工决策

### 约束

- 不覆盖非 subtree 内容：目标位置存在未被超级仓库跟踪的非空目录、前缀已被跟踪但缺少 `git-subtree-dir` 或 `git-subtree-split` 标记、或同名路径不是目录时，不执行 add/pull，先报告并询问用户
- 不丢弃本地改动：不运行 `git reset --hard`、`git clean`、`git checkout --force`、`git push`；超级仓库或子树目录有未提交改动时只报告，不提交、不清理
- 不自动清理失败残留：subtree 命令失败后只报告可能残留的未提交改动，由使用者检查并人工清理；不自动执行 reset、clean 或 checkout 清理
- 不手工创建提交：除 `git subtree add/pull` 自动产生的提交外，不运行 `git commit`、`merge`、`rebase`、`push`
- 不删除或替换已有内容：唯一例外是 `subtree add` 前清理目标位置已存在的空目录
- 不写入或索取凭据：复用本机 git 凭据，不在命令、脚本或报告中写入 Token、密码
- 不 clone 清单外的仓库，除非用户明确给出 URL；默认清单只有两项
- 不把仓库放进技能目录内部：默认目标只能是 sync-meta-skills 技能目录的上级目录；除用户显式传 `--target` 外不改到其他位置
- 不把失败说成成功：脚本退出码非 0 或仓库 HEAD 为空时必须如实报告

### 规则

- 目标目录默认取 sync-meta-skills 技能目录的上级目录（按 `<技能目录>/scripts/..` 推导，与当前工作目录无关）；用户显式传 `--target` 时以用户为准
- 模式由目标目录位置决定：目标目录或其最近已存在上级位于某个 Git 工作区时用 git subtree，超级仓库取 `git rev-parse --show-toplevel` 的结果；否则用普通 clone/pull，不自动执行 `git init`
- 目录名取仓库 URL 末段并去掉 `.git`，不另起别名；subtree 前缀取“目标目录相对超级仓库根”的路径加仓库名，统一使用正斜杠
- subtree 一律使用 `--squash`：新增为 `git -C <超级仓库> subtree add --prefix=<前缀> <url> <默认分支> --squash`，更新为 `git subtree pull --prefix=<前缀> <url> <默认分支> --squash`；新增与更新统一使用 squash，避免同一前缀混用两种历史形态
- 判断“已加入过”以超级仓库提交信息为准：必须同时出现 `git-subtree-dir: <前缀>` 与 `git-subtree-split:` 标记才视为可用 `subtree pull` 的子树；前缀已被跟踪但缺标记时按冲突处理，不猜测迁移
- 主分支以 `git ls-remote --symref <url> HEAD` 返回的 `ref: refs/heads/<分支>` 为准，缺失时依次回退 `main`、`master`；都无法确定时按失败处理
- 普通模式更新使用 `git fetch` → 切到 origin 默认分支 → `git pull --ff-only`；origin 默认分支以 `refs/remotes/origin/HEAD` 为准，缺失时依次回退 `main`、`master`；不做 merge 或 rebase
- Windows 长路径：所有 git 调用统一带 `-c core.longpaths=true`，使深层路径技能文件（如 dynamic-soft-linking-skill）在 subtree 检出与普通 clone 中正常落地
- 逐仓库独立处理：一个仓库失败不阻塞其余仓库，最终汇总成功、失败与冲突计数
- 机械动作由脚本承担；模型只负责确认清单、运行脚本、核对输出与报告，不手工改写仓库内容
- 交付报告逐仓库列出模式（git subtree 或普通）、动作（SUBTREE_ADD/SUBTREE_PULL/CLONE/UPDATE）、分支、HEAD 短哈希与状态；失败项附原因与下一步