#!/usr/bin/env python3
"""題材1件分の練習用 repo を組み立てる。

使い方: python3 build_case.py <題材のフォルダ> <組み立てる先>

土台（fixtures/<言語>/booking-app。言語は題材の名前の頭の ts- か py-）を写して main に commit し、pr ブランチに題材の変更
（files/overlay と files/delete.txt）を commit する。PR.md は repo の外に置く。
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def main():
    if len(sys.argv) != 3:
        sys.exit("使い方: python3 build_case.py <題材のフォルダ> <組み立てる先>")
    case = Path(sys.argv[1]).resolve()
    dest = Path(sys.argv[2]).resolve()
    lang = case.name.split("-", 1)[0]
    base = HERE / "fixtures" / lang / "booking-app"
    if not base.exists():
        sys.exit(f"土台がありません: {base}（題材の名前は ts- か py- で始める）")
    repo = dest / "booking-app"
    if repo.exists():
        sys.exit(f"すでにあります: {repo}")
    shutil.copytree(base, repo, ignore=shutil.ignore_patterns('__pycache__', 'node_modules'))
    git(repo, "init", "-q", "-b", "main")
    git(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.com", "add", "-A")
    git(repo, "-c", "user.name=fixture", "-c", "user.email=fixture@example.com", "commit", "-q", "-m", "土台")
    git(repo, "checkout", "-q", "-b", "pr")
    overlay = case / "files" / "overlay"
    if overlay.exists():
        shutil.copytree(overlay, repo, dirs_exist_ok=True)
    deletes = case / "files" / "delete.txt"
    if deletes.exists():
        for line in deletes.read_text().splitlines():
            if line.strip():
                (repo / line.strip()).unlink()
    title = (case / "files" / "PR.md").read_text().splitlines()[0].lstrip("# ").strip()
    git(repo, "-c", "user.name=author", "-c", "user.email=author@example.com", "add", "-A")
    git(repo, "-c", "user.name=author", "-c", "user.email=author@example.com", "commit", "-q", "-m", title)
    shutil.copy(case / "files" / "PR.md", dest / "PR.md")
    print(repo)


if __name__ == "__main__":
    main()
