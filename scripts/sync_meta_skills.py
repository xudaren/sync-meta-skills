#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把元技能代码仓库作为 git subtree 或普通 clone 同步到 sync-meta-skills 技能的同级目录。

用法:
    python sync_meta_skills.py [--repo URL ...] [--target DIR] [--dry-run]

不传 --repo 时同步默认仓库:
    https://github.com/xudaren/create-skill.git
    https://github.com/xudaren/dynamic-soft-linking-skill.git

不传 --target 时，目标目录为 sync-meta-skills 技能目录的上级目录（即技能同级目录）:
按脚本位置 <技能目录>/scripts/sync_meta_skills.py 推导，与当前工作目录无关。

运行模式（按目标目录位置自动判定）:
    - git subtree: 目标目录（或其最近已存在的上级目录）位于某个 Git 仓库工作区内。
      以该仓库为超级仓库，前缀 = 目标目录相对仓库根的路径 + 仓库名；
      缺失时 git subtree add --prefix=... --squash，
      已加入时 git subtree pull --prefix=... --squash。
      要求超级仓库工作区与索引无未提交改动（git subtree 的硬性要求）。
    - 普通 clone/pull: 目标目录不在任何 Git 仓库内。
      缺失时 git clone；已有仓库 fetch 后切默认分支并 git pull --ff-only。

Windows 长路径:
    所有 git 调用统一附加 -c core.longpaths=true，
    避免 dynamic-soft-linking-skill 等深层路径文件在检出时失败。

退出码:
    0 全部成功（含已是最新）
    1 至少一个仓库失败或冲突
    2 参数错误、未找到 git、目标路径不是目录或缺少 git subtree
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

DEFAULT_REPOS = [
    "https://github.com/xudaren/create-skill.git",
    "https://github.com/xudaren/dynamic-soft-linking-skill.git",
]

NETWORK_TIMEOUT = 600
LOCAL_TIMEOUT = 60


class GitError(Exception):
    """git 无法执行或超时。"""


def run_git(args: List[str], timeout: int = LOCAL_TIMEOUT):
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        return subprocess.run(
            # core.longpaths 让 Windows 上路径较深的技能文件（如
            # dynamic-soft-linking-skill 的需求文档）也能检出；
            # -c 会通过环境变量传递给 git subtree 内部调用的 git 子进程
            ["git", "-c", "core.longpaths=true"] + args,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            env=env,
            timeout=timeout,
        )
    except FileNotFoundError:
        raise GitError("未找到 git 可执行文件")
    except subprocess.TimeoutExpired:
        raise GitError("git 命令超时：" + " ".join(args))


def stderr_tail(result) -> str:
    text = (result.stderr or result.stdout or "").strip()
    if not text:
        return "退出码 " + str(result.returncode)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "；".join(lines[-3:])


def normalize_url(url: str) -> str:
    value = url.strip().rstrip("/")
    if value.endswith(".git"):
        value = value[:-4]
    if value.startswith("git@") and ":" in value:
        host, path = value[4:].split(":", 1)
        value = "https://" + host + "/" + path
    return value.lower()


def repo_name(url: str) -> str:
    value = url.strip().rstrip("/")
    if value.startswith("git@") and ":" in value:
        value = value.split(":", 1)[1]
    name = value.rsplit("/", 1)[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return name


def valid_repo_url(url: str) -> bool:
    """接受 git 常见远程地址形式，并要求能推导出非空目录名。"""
    value = url.strip()
    if value.startswith(("https://", "http://", "ssh://", "git://", "file://")):
        rest = value.split("://", 1)[1].strip("/")
        return "/" in rest and bool(repo_name(value))
    if value.startswith("git@"):
        return ":" in value and bool(repo_name(value))
    return False


def default_target() -> Path:
    # 本文件位于 <技能目录>/scripts/sync_meta_skills.py：
    # 上两级是技能目录，再上一级即与技能目录同级的集合目录
    return Path(__file__).resolve().parent.parent.parent


def same_path(left: str, right: Path) -> bool:
    try:
        return Path(left.strip()).resolve() == right.resolve()
    except OSError:
        return False


def find_existing(path: Path) -> Optional[Path]:
    current = path
    while True:
        if current.exists():
            return current
        parent = current.parent
        if parent == current:
            return None
        current = parent


def detect_superproject(target: Path) -> Optional[Path]:
    """返回包含目标目录的 Git 仓库根；目标目录不在任何仓库内时返回 None。"""
    base = find_existing(target)
    if base is None:
        return None
    result = run_git(["-C", str(base), "rev-parse", "--show-toplevel"])
    if result.returncode != 0 or not result.stdout.strip():
        return None
    top = Path(result.stdout.strip()).resolve()
    try:
        target.resolve().relative_to(top)
    except ValueError:
        return None
    except OSError:
        return None
    return top


def subtree_available() -> bool:
    result = run_git(["subtree"])
    text = ((result.stderr or "") + (result.stdout or "")).lower()
    return "not a git command" not in text


def superproject_dirty(top: Path) -> bool:
    status = run_git(
        ["-C", str(top), "status", "--porcelain", "--untracked-files=no"]
    )
    if status.returncode != 0:
        raise GitError("无法读取超级仓库状态：" + stderr_tail(status))
    return bool(status.stdout.strip())


def literal_pathspec(prefix: str) -> str:
    return ":(literal)" + prefix


def is_squash_subtree(top: Path, prefix: str) -> bool:
    """按提交信息判断前缀是否以 git subtree 方式加入过（同一提交需同时含两种标记）。"""
    result = run_git(
        [
            "-C",
            str(top),
            "log",
            "--format=%B%x00",
            "--fixed-strings",
            "--grep=git-subtree-dir: " + prefix,
        ]
    )
    if result.returncode != 0:
        return False
    dir_line = "git-subtree-dir: " + prefix
    for block in result.stdout.split("\x00"):
        lines = [line.strip() for line in block.splitlines()]
        has_dir = any(line in (dir_line, dir_line + "/") for line in lines)
        has_split = any(line.startswith("git-subtree-split:") for line in lines)
        if has_dir and has_split:
            return True
    return False


def classify_subtree(
    top: Path, dest: Path, prefix: str
) -> Tuple[str, str]:
    """返回 (动作, 原因)；动作为 add / pull / conflict。"""
    tracked = run_git(
        [
            "-C",
            str(top),
            "ls-tree",
            "-r",
            "--name-only",
            "HEAD",
            "--",
            literal_pathspec(prefix),
        ]
    )
    if tracked.returncode != 0:
        return "conflict", "无法读取超级仓库 HEAD"
    if tracked.stdout.strip():
        if is_squash_subtree(top, prefix):
            return "pull", ""
        return (
            "conflict",
            "前缀已被超级仓库跟踪，但缺少 git-subtree-dir/git-subtree-split 标记（不是 git subtree）",
        )
    indexed = run_git(
        [
            "-C",
            str(top),
            "ls-files",
            "--",
            literal_pathspec(prefix),
        ]
    )
    if indexed.returncode == 0 and indexed.stdout.strip():
        return "conflict", "前缀已在超级仓库索引中但尚未提交"
    if dest.exists():
        if not dest.is_dir():
            return "conflict", "同名路径不是目录"
        try:
            if any(dest.iterdir()):
                return (
                    "conflict",
                    "同名目录已存在且未被超级仓库跟踪，可能不是 git subtree",
                )
        except OSError:
            return "conflict", "无法读取同名目录"
    return "add", ""


def subtree_prefix(top: Path, dest: Path) -> Optional[str]:
    try:
        rel = os.path.relpath(str(dest), str(top))
    except ValueError:
        return None
    if rel == ".." or rel.startswith(".." + os.sep):
        return None
    return rel.replace(os.sep, "/")


def detect_upstream_branch(url: str) -> Optional[str]:
    result = run_git(
        ["ls-remote", "--symref", url, "HEAD"], timeout=NETWORK_TIMEOUT
    )
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            if line.startswith("ref: refs/heads/") and line.endswith("\tHEAD"):
                ref = line[5:].split("\t", 1)[0]
                return ref.rsplit("/", 1)[-1]
    for candidate in ("main", "master"):
        probe = run_git(
            ["ls-remote", "--exit-code", url, "refs/heads/" + candidate],
            timeout=NETWORK_TIMEOUT,
        )
        if probe.returncode == 0 and probe.stdout.strip():
            return candidate
    return None


def detect_default_branch(dest: Path) -> Optional[str]:
    ref = run_git(
        ["-C", str(dest), "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"]
    )
    if ref.returncode == 0 and ref.stdout.strip():
        return ref.stdout.strip().rsplit("/", 1)[-1]
    for candidate in ("main", "master"):
        probe = run_git(
            ["-C", str(dest), "rev-parse", "--verify", "--quiet", "origin/" + candidate]
        )
        if probe.returncode == 0:
            return candidate
    return None


def current_branch(dest: Path) -> Optional[str]:
    result = run_git(
        ["-C", str(dest), "symbolic-ref", "--quiet", "--short", "HEAD"]
    )
    return result.stdout.strip() if result.returncode == 0 else None


def head_short(dest: Path) -> str:
    result = run_git(["-C", str(dest), "rev-parse", "--short", "HEAD"])
    return result.stdout.strip() if result.returncode == 0 else ""


def classify(dest: Path, url: str) -> Tuple[str, str]:
    """普通模式：返回 (动作, 原因)；动作为 clone / update / conflict。"""
    if not dest.exists():
        return "clone", ""
    if dest.is_dir() and not any(dest.iterdir()):
        return "clone", ""
    if not dest.is_dir():
        return "conflict", "同名路径不是目录"
    top = run_git(["-C", str(dest), "rev-parse", "--show-toplevel"])
    if top.returncode != 0 or not same_path(top.stdout, dest):
        return "conflict", "同名目录不是 Git 仓库根目录"
    origin = run_git(["-C", str(dest), "remote", "get-url", "origin"])
    if origin.returncode != 0 or not origin.stdout.strip():
        return "conflict", "仓库缺少 origin 远程"
    if normalize_url(origin.stdout) != normalize_url(url):
        return "conflict", "origin 不匹配：" + origin.stdout.strip()
    return "update", ""


def clone_repo(url: str, dest: Path) -> Tuple[bool, str, str, str]:
    """返回 (成功, 错误, 分支, HEAD)。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = run_git(["clone", "--", url, str(dest)], timeout=NETWORK_TIMEOUT)
    if result.returncode != 0:
        message = "git clone 失败：" + stderr_tail(result)
        try:
            if dest.exists() and any(dest.iterdir()):
                message += "；目标目录可能残留部分内容，请人工检查"
        except OSError:
            pass
        return False, message, "", ""
    branch = current_branch(dest) or ""
    head = head_short(dest)
    if not head:
        return False, "克隆后无法读取 HEAD", branch, head
    return True, "", branch, head


def update_repo(dest: Path, url: str) -> Tuple[bool, str, dict]:
    """返回 (成功, 错误, 详情)。"""
    status = run_git(["-C", str(dest), "status", "--porcelain"])
    if status.returncode != 0:
        return False, "无法读取工作区状态：" + stderr_tail(status), {}
    if status.stdout.strip():
        return False, "工作区存在未提交改动，已跳过更新", {}

    fetch = run_git(["-C", str(dest), "fetch", "origin"], timeout=NETWORK_TIMEOUT)
    if fetch.returncode != 0:
        return False, "git fetch 失败：" + stderr_tail(fetch), {}

    branch = detect_default_branch(dest)
    if not branch:
        return False, "无法确定 origin 默认分支", {}

    switched = False
    if current_branch(dest) != branch:
        checkout = run_git(["-C", str(dest), "checkout", branch])
        if checkout.returncode != 0:
            return False, "切换分支 " + branch + " 失败：" + stderr_tail(checkout), {}
        switched = True

    before = head_short(dest)
    pull = run_git(
        ["-C", str(dest), "pull", "--ff-only", "origin", branch],
        timeout=NETWORK_TIMEOUT,
    )
    if pull.returncode != 0:
        return False, "fast-forward 更新失败：" + stderr_tail(pull), {}
    after = head_short(dest)
    if not after:
        return False, "更新后无法读取 HEAD", {}

    detail = {
        "branch": branch,
        "before": before,
        "after": after,
        "switched": switched,
    }
    return True, "", detail


def subtree_sync(
    top: Path, prefix: str, url: str, branch: str, action: str
) -> Tuple[bool, str, dict]:
    """执行 git subtree add/pull --squash；返回 (成功, 错误, 详情)。"""
    before = head_short(top)
    subcommand = "add" if action == "add" else "pull"
    result = run_git(
        [
            "-C",
            str(top),
            "subtree",
            subcommand,
            "--prefix=" + prefix,
            url,
            branch,
            "--squash",
        ],
        timeout=NETWORK_TIMEOUT,
    )
    if result.returncode != 0:
        message = "git subtree " + subcommand + " 失败：" + stderr_tail(result)
        try:
            if superproject_dirty(top):
                message += (
                    "；超级仓库可能残留未提交改动，"
                    "请先用 git status 检查并人工清理"
                )
        except GitError:
            pass
        return False, message, {}
    after = head_short(top)
    if not after:
        return False, "同步后无法读取超级仓库 HEAD", {}
    return True, "", {"branch": branch, "before": before, "after": after}


def report_header(
    target: Path,
    repos: List[str],
    dry_run: bool,
    top: Optional[Path],
    dirty: bool,
) -> None:
    print("目标目录: " + str(target))
    print("仓库清单: " + str(len(repos)) + " 个")
    if top is None:
        print("管理模式: 普通 clone/pull（目标目录不在 Git 仓库内）")
    else:
        print("管理模式: git subtree")
        print("超级仓库: " + str(top))
        print(
            "超级仓库状态: "
            + (
                "有未提交改动（执行阶段将拒绝 subtree 操作）"
                if dirty
                else "干净"
            )
        )
    if dry_run:
        print("模式: dry-run（只盘点，不改动磁盘）")
    print("")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把元技能代码仓库作为 git subtree 或普通 clone 同步到 sync-meta-skills 技能的同级目录。"
    )
    parser.add_argument(
        "--repo",
        action="append",
        default=None,
        help="仓库 URL，可重复；不传时使用默认两项",
    )
    parser.add_argument(
        "--target",
        default=None,
        help="目标目录；默认取 sync-meta-skills 技能目录的上级目录（即技能同级目录）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只输出每个仓库的计划动作，不执行 subtree/clone/pull",
    )
    args = parser.parse_args()

    if shutil.which("git") is None:
        print("[FAIL] 未找到 git 可执行文件", file=sys.stderr)
        return 2

    repos = args.repo if args.repo else list(DEFAULT_REPOS)
    if not repos:
        print("[FAIL] 仓库清单为空", file=sys.stderr)
        return 2
    invalid = [url for url in repos if not valid_repo_url(url)]
    if invalid:
        print(
            "[FAIL] 仓库 URL 格式不可识别（需 https://、git@ 等 git 地址）："
            + "、".join(invalid),
            file=sys.stderr,
        )
        return 2

    target = Path(args.target).expanduser() if args.target else default_target()
    target = target.resolve()
    if target.exists() and not target.is_dir():
        print("[FAIL] 目标路径不是目录：" + str(target), file=sys.stderr)
        return 2

    try:
        top = detect_superproject(target)
    except GitError as exc:
        print("[FAIL] " + str(exc), file=sys.stderr)
        return 2

    dirty = False
    if top is not None:
        if not subtree_available():
            print(
                "[FAIL] 未找到 git subtree，无法使用子树模式；请升级 Git 或改用普通模式的目标目录",
                file=sys.stderr,
            )
            return 2
        try:
            dirty = superproject_dirty(top)
        except GitError as exc:
            print("[FAIL] " + str(exc), file=sys.stderr)
            return 2

    report_header(target, repos, args.dry_run, top, dirty)

    if top is not None and dirty and not args.dry_run:
        print(
            "[FAIL] 超级仓库存在未提交改动（git subtree 要求工作区与索引干净）："
            + str(top)
        )
        return 1

    success = 0
    failed = 0
    conflicts = 0
    names = set()
    branch_cache: Dict[str, Optional[str]] = {}

    for index, url in enumerate(repos, 1):
        name = repo_name(url)
        dest = target / name
        prefix = subtree_prefix(top, dest) if top is not None else None
        print("[" + str(index) + "/" + str(len(repos)) + "] " + name)

        if name in names:
            print("  计划: CONFLICT" if args.dry_run else "  动作: CONFLICT")
            print("  原因: 清单内目录名重复：" + name)
            print("")
            conflicts += 1
            continue
        names.add(name)

        if top is not None and prefix is None:
            print("  计划: FAIL" if args.dry_run else "  动作: FAIL")
            print("  原因: 无法计算子树前缀，目标目录不在超级仓库内")
            print("")
            failed += 1
            continue

        try:
            if top is not None:
                action, reason = classify_subtree(top, dest, prefix or "")
            else:
                action, reason = classify(dest, url)
        except GitError as exc:
            print("  计划: FAIL" if args.dry_run else "  动作: FAIL")
            print("  原因: " + str(exc))
            print("")
            failed += 1
            continue

        if args.dry_run:
            if action == "conflict":
                print("  计划: CONFLICT")
                print("  原因: " + reason)
            else:
                label = action.upper()
                if top is not None:
                    label = "SUBTREE_" + label
                print("  计划: " + label)
            print("  目录: " + str(dest))
            if top is not None:
                print("  前缀: " + (prefix or ""))
            print("")
            if action == "conflict":
                conflicts += 1
            continue

        if action == "conflict":
            print("  动作: CONFLICT")
            print("  原因: " + reason + "；请人工确认，脚本未改动该目录")
            print("  目录: " + str(dest))
            if top is not None:
                print("  前缀: " + (prefix or ""))
            print("")
            conflicts += 1
            continue

        try:
            if top is not None:
                if action == "pull":
                    status = run_git(
                        [
                            "-C",
                            str(top),
                            "status",
                            "--porcelain",
                            "--",
                            literal_pathspec(prefix or ""),
                        ]
                    )
                    if status.returncode != 0:
                        raise GitError(
                            "无法读取子树目录状态：" + stderr_tail(status)
                        )
                    if status.stdout.strip():
                        print("  动作: SUBTREE_PULL")
                        print("  结果: FAIL  子树目录存在未提交改动，已跳过更新")
                        print("")
                        failed += 1
                        continue

                if url not in branch_cache:
                    branch_cache[url] = detect_upstream_branch(url)
                branch = branch_cache[url]
                if not branch:
                    print(
                        "  动作: " + ("SUBTREE_ADD" if action == "add" else "SUBTREE_PULL")
                    )
                    print("  结果: FAIL  无法确定上游默认分支")
                    print("")
                    failed += 1
                    continue

                if action == "add" and dest.exists() and dest.is_dir():
                    if any(dest.iterdir()):
                        print("  动作: SUBTREE_ADD")
                        print("  结果: FAIL  目标目录在盘点后变为非空，已跳过")
                        print("")
                        failed += 1
                        continue
                    dest.rmdir()

                ok, error, detail = subtree_sync(
                    top, prefix or "", url, branch, action
                )
                if ok:
                    print(
                        "  动作: "
                        + ("SUBTREE_ADD" if action == "add" else "SUBTREE_PULL")
                    )
                    print("  目录: " + str(dest))
                    print("  前缀: " + (prefix or ""))
                    line = (
                        "  结果: OK  分支="
                        + detail["branch"]
                        + "  HEAD="
                        + detail["before"]
                        + " → "
                        + detail["after"]
                    )
                    if detail["before"] == detail["after"]:
                        line += "  （已是最新）"
                    print(line)
                    success += 1
                else:
                    print(
                        "  动作: "
                        + ("SUBTREE_ADD" if action == "add" else "SUBTREE_PULL")
                    )
                    print("  结果: FAIL  " + error)
                    failed += 1
            else:
                if action == "clone":
                    ok, error, branch, head = clone_repo(url, dest)
                    if ok:
                        print("  动作: CLONE")
                        print("  目录: " + str(dest))
                        print("  结果: OK  分支=" + branch + "  HEAD=" + head)
                        success += 1
                    else:
                        print("  动作: CLONE")
                        print("  结果: FAIL  " + error)
                        failed += 1
                else:
                    ok, error, detail = update_repo(dest, url)
                    if ok:
                        print("  动作: UPDATE")
                        print("  目录: " + str(dest))
                        line = (
                            "  结果: OK  分支="
                            + detail["branch"]
                            + "  HEAD="
                            + detail["before"]
                            + " → "
                            + detail["after"]
                        )
                        if detail["switched"]:
                            line += "  （已切换到默认分支）"
                        if detail["before"] == detail["after"]:
                            line += "  （已是最新）"
                        print(line)
                        success += 1
                    else:
                        print("  动作: UPDATE")
                        print("  结果: FAIL  " + error)
                        failed += 1
        except GitError as exc:
            print("  结果: FAIL  " + str(exc))
            failed += 1
        print("")

    print(
        "汇总: 成功 "
        + str(success)
        + "，失败 "
        + str(failed)
        + "，冲突 "
        + str(conflicts)
        + "（共 "
        + str(len(repos))
        + "）"
    )
    if conflicts or failed:
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())