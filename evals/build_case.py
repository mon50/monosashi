#!/usr/bin/env python3
"""題材1件分の練習用 repo を組み立てる。

使い方: python3 build_case.py <題材のフォルダ> <組み立てる先>

- 土台は fixtures/<言語>/booking-app（言語は題材の名前の頭の ts- か py-）。
  fixtures/<言語>/history.json の順に、人が書いた形の commit を main に積む
- 題材の変更は files/commits.json の順に、files/<overlay> を重ねて commit する。
  commits.json が無ければ files/overlay を1つの commit にする。ブランチ名は files/branch.txt
- main に足す決まり（REVIEW.md など）は files/base に置く。その後に関係のない commit を積むなら files/base-after と base-after-message.txt。PR.md と files/extra（前回のレビューなど）は repo の外に置く。組み立てる先の名前は、答えが読めない名前（case-07 など）にする
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def git(repo, *args, env=None):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)


def commit(repo, author, date, message):
    # 写したファイルの大きさと時刻が前と同じだと git が変更を見落とすので、索引を読み直す
    subprocess.run(["git", "-C", str(repo), "update-index", "-q", "--really-refresh"], capture_output=True)
    name, email = author.split(" <")
    env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email.rstrip(">"),
               GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=email.rstrip(">"),
               GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    git(repo, "add", "-A", env=env)
    git(repo, "commit", "-q", "-m", message, env=env)


def main():
    if len(sys.argv) != 3:
        sys.exit("使い方: python3 build_case.py <題材のフォルダ> <組み立てる先>")
    case = Path(sys.argv[1]).resolve()
    dest = Path(sys.argv[2]).resolve()
    lang = case.name.split("-", 1)[0]
    base = HERE / "fixtures" / lang / "booking-app"
    history = json.loads((HERE / "fixtures" / lang / "history.json").read_text())
    if not base.exists():
        sys.exit(f"土台がありません: {base}（題材の名前は ts- か py- で始める）")
    repo = dest / "booking-app"
    if repo.exists():
        sys.exit(f"すでにあります: {repo}")
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    done = set()
    for step in history:
        for rel in step["paths"]:
            src = base / rel
            if src.is_dir():
                shutil.copytree(src, repo / rel, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
            else:
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(src, repo / rel)
            done.add(rel)
        commit(repo, step["author"], step["date"], step["message"])
    rest = [p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts
            and not any(str(p.relative_to(base)).startswith(d) for d in done)]
    if rest:
        sys.exit("history.json に入っていないファイルがあります: " + ", ".join(str(p.relative_to(base)) for p in rest))
    files = case / "files"
    if (files / "base").exists():
        shutil.copytree(files / "base", repo, dirs_exist_ok=True, copy_function=shutil.copy)
        msg = (files / "base-message.txt").read_text().strip() if (files / "base-message.txt").exists() else "決まりを足す"
        commit(repo, "Ken Sato <ken@example.jp>", "2026-11-25T11:20:00+09:00", msg)
    if (files / "base-after").exists():
        # base の直後に関係のない commit を置く。PR の差分が base の打ち消しだと、履歴だけで答えが読めないようにするため
        shutil.copytree(files / "base-after", repo, dirs_exist_ok=True, copy_function=shutil.copy)
        msg = (files / "base-after-message.txt").read_text().strip()
        commit(repo, "Mika Tanaka <mika@example.jp>", "2026-11-26T16:05:00+09:00", msg)
    branch = (files / "branch.txt").read_text().strip() if (files / "branch.txt").exists() else "feature/change"
    git(repo, "checkout", "-q", "-b", branch)
    commits_file = files / "commits.json"
    commits = json.loads(commits_file.read_text()) if commits_file.exists() else [
        {"overlay": "overlay", "message": (files / "PR.md").read_text().splitlines()[0].lstrip("# ").strip()}]
    for i, c in enumerate(commits):
        shutil.copytree(files / c["overlay"], repo, dirs_exist_ok=True, copy_function=shutil.copy)
        for rel in c.get("delete", []):
            (repo / rel).unlink()
        commit(repo, c.get("author", "Yui Kondo <yui@example.jp>"), c.get("date", f"2026-11-27T1{i}:{17 + i * 9}:00+09:00"), c["message"])
    if (files / "previous-result.json").exists():
        # 前回のレビューの結果を、monosashi が自動で見つける置き場所（題材の中の monosashi-home）に残す
        home = dest / "monosashi-home"
        tmp = dest / ".previous-result.json"
        shutil.copy(files / "previous-result.json", tmp)
        script = HERE.parent / "skills/monosashi/scripts/monosashi.py"
        subprocess.run([sys.executable, str(script), "save", str(tmp), "--repo", str(repo)], check=True, capture_output=True,
                       env=dict(os.environ, MONOSASHI_HOME=str(home)))
        tmp.unlink()
    shutil.copy(files / "PR.md", dest / "PR.md")
    if (files / "extra").exists():
        shutil.copytree(files / "extra", dest, dirs_exist_ok=True)
    print(repo, branch)


if __name__ == "__main__":
    main()
