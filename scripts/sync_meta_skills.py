#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把元技能代码仓库 clone 或更新到 .claude/skills。

用法:
    python sync_meta_skills.py [--repo URL ...] [--target DIR] [--dry-run]

不传 --repo 时同步默认仓库:
    https://github.com/xudaren/create-skill.git
    https://github.com/xudaren/dynamic-soft-linking-skill.git

规则:
    - 目标目录不存在该仓库 -> git clone
    - 已存在 Git 仓库且 origin 匹配 -> fetch 后切到默认分支并 git pull --ff-only
    - 同名目录不是 Git 仓库、origin 不匹配或工作区有改动 -> 报告失败，不改动

退出码:
    0 全部成功（含已是最新）
    1 至少一个仓库失败或冲突
    2 参数错误或未找到 git
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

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
            ["git"] + args,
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
    name = value.rsplit("/", 1)[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return name


def default_target() -> Path:
    result = run_git(["rev-parse", "--show-toplevel"])
    if result.returncode == 0 and result.stdout.strip():
        root = Path(result.stdout.strip())
    else:
        root = Path.cwd()
    return root / ".claude" / "skills"


def same_path(left: str, right: Path) -> bool:
    try:
        return Path(left.strip()).resolve() == right.resolve()
    except OSError:
        return False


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
    """返回 (动作, 原因)；动作为 clone / update / conflict。"""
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
        return False, "git clone 失败：" + stderr_tail(result), "", ""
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


def report_header(target: Path, repos: List[str], dry_run: bool) -> None:
    print("目标目录: " + str(target))
    print("仓库清单: " + str(len(repos)) + " 个")
    if dry_run:
        print("模式: dry-run（只盘点，不改动磁盘）")
    print("")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把元技能代码仓库 clone 或更新到 .claude/skills。"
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
        help="目标目录；默认取 Git 工作区根下的 .claude/skills",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只输出每个仓库的计划动作，不执行 clone/pull",
    )
    args = parser.parse_args()

    if shutil.which("git") is None:
        print("[FAIL] 未找到 git 可执行文件", file=sys.stderr)
        return 2

    repos = args.repo if args.repo else list(DEFAULT_REPOS)
    if not repos:
        print("[FAIL] 仓库清单为空", file=sys.stderr)
        return 2
    invalid = [url for url in repos if not repo_name(url)]
    if invalid:
        print("[FAIL] 无法从 URL 推导目录名：" + "、".join(invalid), file=sys.stderr)
        return 2

    try:
        target = Path(args.target).expanduser() if args.target else default_target()
    except GitError as exc:
        print("[FAIL] " + str(exc), file=sys.stderr)
        return 2
    target = target.resolve()

    report_header(target, repos, args.dry_run)

    success = 0
    failed = 0
    conflicts = 0
    names = set()

    for index, url in enumerate(repos, 1):
        name = repo_name(url)
        dest = target / name
        print("[" + str(index) + "/" + str(len(repos)) + "] " + name)

        if name in names:
            print("  动作: CONFLICT")
            print("  原因: 清单内目录名重复：" + name)
            print("")
            conflicts += 1
            continue
        names.add(name)

        try:
            action, reason = classify(dest, url)
        except GitError as exc:
            print("  动作: FAIL")
            print("  原因: " + str(exc))
            print("")
            failed += 1
            continue

        if args.dry_run:
            if action == "conflict":
                print("  计划: CONFLICT")
                print("  原因: " + reason)
                conflicts += 1
            else:
                print("  计划: " + action.upper())
            print("  目录: " + str(dest))
            print("")
            continue

        if action == "conflict":
            print("  动作: CONFLICT")
            print("  原因: " + reason + "；请人工确认，脚本未改动该目录")
            print("  目录: " + str(dest))
            print("")
            conflicts += 1
            continue

        try:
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
                        "  结果: OK  "
                        + detail["branch"]
                        + "  "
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