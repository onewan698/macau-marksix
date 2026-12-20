#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""安全推送脚本

用法：python scripts/push_safe.py "提交说明"

流程：
  1. git fetch origin
  2. 把 data/ 与 analysis/ 对齐到 origin/main —— 这两处是夜间定时任务自动写入的，
     手动推送时本地可能是旧的，直接提交会覆盖远端的新数据（曾导致线上数据回退）。
  3. 暂存所有改动并提交
  4. 与远端 rebase（不使用 -X ours，冲突则中止并提示）
  5. push
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC_DIRS = ["data", "analysis"]


def git(*args, check=True, quiet=False):
    p = subprocess.run(["git", *args], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 and check:
        if not quiet:
            print("git %s 失败:\n%s%s" % (" ".join(args), p.stdout, p.stderr))
        raise SystemExit(p.returncode)
    return p


def main():
    msg = sys.argv[1] if len(sys.argv) > 1 else "update"
    git("fetch", "origin")

    # 关键：先把夜间任务写入的数据目录对齐到远端
    existed = []
    for d in SYNC_DIRS:
        chk = git("ls-tree", "-d", "--name-only", "origin/main", d, check=False)
        if chk.returncode == 0 and chk.stdout.strip():
            existed.append(d)
    if existed:
        git("checkout", "origin/main", "--", *existed)
        print("已对齐远端:", " ".join(existed))
    else:
        print("远端没有数据目录，跳过对齐")

    git("add", "-A")
    staged = git("diff", "--cached", "--quiet", check=False)
    if staged.returncode == 0:
        print("没有需要提交的改动")
        return
    git("-c", "user.name=macau-deploy",
        "-c", "user.email=onewan698@users.noreply.github.com",
        "commit", "-m", msg)

    # 与远端同步：不用 -X ours，冲突就中止，让人（或 agent）处理
    r = git("rebase", "origin/main", check=False)
    if r.returncode != 0:
        print("rebase 冲突，已中止：\n%s%s" % (r.stdout, r.stderr))
        git("rebase", "--abort", check=False)
        raise SystemExit(1)

    p = git("push", "origin", "main", check=False)
    if p.returncode != 0:
        print("push 失败：\n%s%s" % (p.stdout, p.stderr))
        raise SystemExit(1)
    print("推送完成 ✅")


if __name__ == "__main__":
    main()
