#!/usr/bin/env python3
"""Which pages of a framework site are out of date, and what changed in the code they embed.

    python3 tools/stale_pages.py [DOCS_DIR]                 list FRESH / STALE / NO-STAMP pages
    python3 tools/stale_pages.py DOCS_DIR --diff            + the changed hunks that touch an embedded range
    python3 tools/stale_pages.py DOCS_DIR --apply-shift     rewrite embeds whose code only MOVED (lines added or
                                                            removed above them), then re-stamp those pages
    python3 tools/stale_pages.py DOCS_DIR --stamp PAGE...   record the current commit of every repository the page
                                                            embeds (after you re-checked the page); --stamp-all = every page

A page embeds code with `--8<-- "repo/path/file.py:A:B"`. Its front matter keeps the commit each repository
had when the page was last checked:

    ---
    verified_at:
      my_lib: 1a2b3c4
      my_app: 5d6e7f8
    ---

For each embedded file the script runs `git diff -U0 <commit> -- file` in that repository (the working tree is
included, so uncommitted edits count) and classifies every embed:
  same     nothing changed in the file
  moved    lines were added or removed ABOVE the embed: the code is the same, the range is not (can be fixed by --apply-shift)
  CHANGED  a hunk overlaps the embedded range: the code the page shows is different; read the diff, fix the page
  gone     the file was deleted or renamed
A page is FRESH when every embed is `same`, STALE otherwise, NO-STAMP when a repository has no commit recorded.
Repositories are found in REPOS_DIR (the Makefile passes it), else base_path in mkdocs.yml, else "..". When that
folder is itself a repository (a site of one repository), embed paths are relative to it and the stamp key is "repo".
SELF_REPO names the repository that holds the site: it is read from the site's parent folder.
Exit code 1 when any page is STALE, NO-STAMP or gone (so `make stale` can gate a release).
"""
import os
import re
import subprocess
import sys
from pathlib import Path

EMBED = re.compile(r'--8<-- "(?P<path>[^":]+):(?P<a>\d+):(?P<b>\d+)"')
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def repos_dir() -> Path:
    """The folder with every repository: REPOS_DIR, else the first base_path of mkdocs.yml, else '..'."""
    if os.environ.get("REPOS_DIR"):
        return Path(os.environ["REPOS_DIR"])
    config = Path("mkdocs.yml")
    match = re.search(r"base_path:\s*\[\s*[\"']([^\"']+)[\"']", config.read_text(encoding="utf-8")) if config.is_file() else None
    return Path(match.group(1)) if match else Path("..")


def locate(path: str, repos: Path) -> tuple[str, Path, str]:
    """(stamp key, repository root, file inside it) of an embed path."""
    repo, _, file = path.partition("/")
    if repo == os.environ.get("SELF_REPO"):
        return repo, Path(".."), file
    # one repository: the sources folder is the repository and the whole path is the file
    if not (repos / repo / ".git").exists() and (repos / ".git").exists():
        return "repo", repos, path
    return repo, repos / repo, file


def git(repo: Path, *args: str) -> str:
    """Output of a read-only git command in `repo` ('' when git fails)."""
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def read_stamps(text: str) -> dict[str, str]:
    """{repo: commit} from the `verified_at:` mapping of the front matter."""
    front = FRONT.match(text)
    stamps: dict[str, str] = {}
    if front:
        block = re.search(r"^verified_at:\s*\n((?:[ \t]+[\w.-]+:\s*\S+\n?)+)", front.group(1) + "\n", re.M)
        for line in (block.group(1).splitlines() if block else []):
            repo, _, sha = line.strip().partition(":")
            stamps[repo.strip()] = sha.strip()
    return stamps


def write_stamps(text: str, stamps: dict[str, str]) -> str:
    """The page text with `verified_at:` replaced (other front matter keys are kept)."""
    lines = "".join(f"  {repo}: {sha}\n" for repo, sha in sorted(stamps.items()))
    front = FRONT.match(text)
    if not front:
        return f"---\nverified_at:\n{lines}---\n{text}"
    rest = re.sub(r"^verified_at:\s*\n(?:[ \t]+[\w.-]+:\s*\S+\n?)+", "", front.group(1) + "\n", flags=re.M).strip("\n")
    body = (rest + "\n" if rest else "") + "verified_at:\n" + lines
    return f"---\n{body}---\n" + text[front.end():]


def classify(repo_dir: Path, sha: str, file: str, a: int, b: int) -> tuple[str, int, list[str]]:
    """(status, shift, hunk texts) of the embedded range a..b of `file` since commit `sha`."""
    names = git(repo_dir, "diff", "--name-status", "-M", sha, "--", file).strip()
    if not names:
        return "same", 0, []
    if names.startswith(("D", "R")):
        return "gone", 0, [names]
    patch = git(repo_dir, "diff", "-U0", sha, "--", file)
    shift, touched = 0, []
    for hunk in HUNK.finditer(patch):
        old_start, old_len = int(hunk[1]), int(hunk[2] if hunk[2] is not None else 1)
        new_len = int(hunk[4] if hunk[4] is not None else 1)
        # a pure insertion (old_len 0) lands AFTER old_start: it is inside the range only when a <= old_start < b
        inside = a <= old_start < b if old_len == 0 else (old_start <= b and old_start + old_len - 1 >= a)
        if inside:
            body = patch[hunk.start():]
            touched.append(body.split("\n@@", 1)[0])
        elif old_start < a:
            shift += new_len - old_len
    return ("CHANGED" if touched else "moved"), shift, touched


def page_report(page: Path, repos: Path) -> tuple[str, list[str], list[tuple]]:
    """(status, message lines, embed rows) of one page."""
    text = page.read_text(encoding="utf-8")
    embeds = [(m["path"], int(m["a"]), int(m["b"])) for m in EMBED.finditer(text)]
    if not embeds:
        return "NO-EMBEDS", [], []
    stamps, rows, messages = read_stamps(text), [], []
    status = "FRESH"
    for path, a, b in embeds:
        repo, root, file = locate(path, repos)
        if not (root / ".git").exists():
            messages.append(f"  {path}: {repo} is not a git repository")
            status = "NO-GIT" if status == "FRESH" else status
            continue
        if repo not in stamps:
            if status in ("FRESH", "NO-GIT"):
                status = "NO-STAMP"
            messages.append(f"  {repo}: no verified_at commit")
            continue
        kind, shift, hunks = classify(root, stamps[repo], file, a, b)
        rows.append((path, a, b, kind, shift, hunks))
        if kind != "same":
            status = "STALE"
            note = f" (now lines {a + shift}-{b + shift})" if kind == "moved" else ""
            messages.append(f"  {path}:{a}-{b} {kind}{note}")
    return status, messages, rows


def apply_shift(page: Path, rows: list[tuple]) -> int:
    """Rewrite the range, linenums and title of every `moved` embed; returns how many were changed."""
    text, count = page.read_text(encoding="utf-8"), 0
    for path, a, b, kind, shift, _ in rows:
        if kind != "moved" or shift == 0:
            continue
        na, nb = a + shift, b + shift
        old = f'--8<-- "{path}:{a}:{b}"'
        # the fence line just above the embed: linenums="a" and "lines a-b" in the title
        pattern = re.compile(r'(?P<fence>^[ \t]*```[^\n]*\n)(?P<ind>[ \t]*)' + re.escape(old), re.M)

        def fix(match):
            fence = match["fence"].replace(f'linenums="{a}"', f'linenums="{na}"').replace(f"lines {a}-{b}", f"lines {na}-{nb}")
            return f'{fence}{match["ind"]}--8<-- "{path}:{na}:{nb}"'

        text, n = pattern.subn(fix, text)
        count += n
    page.write_text(text, encoding="utf-8")
    return count


def stamp(page: Path, repos: Path) -> list[str]:
    """Record the current commit of every repository this page embeds."""
    text = page.read_text(encoding="utf-8")
    stamps, notes = read_stamps(text), []
    for match in EMBED.finditer(text):
        repo, root, file = locate(match["path"], repos)
        sha = git(root, "rev-parse", "--short", "HEAD").strip()
        if not sha:
            continue
        # the stamp is a commit: an uncommitted edit of an embedded file would be lost from the comparison
        if git(root, "status", "--porcelain", "--", file).strip():
            notes.append(f"{repo}: {file} has uncommitted changes, commit first (not stamped)")
            continue
        stamps[repo] = sha
    if stamps:
        page.write_text(write_stamps(text, stamps), encoding="utf-8")
    return [f"{repo}={sha}" for repo, sha in sorted(stamps.items())] + notes


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    docs = Path(args[0]) if args and Path(args[0]).is_dir() else Path("docs")
    pages_arg = [Path(a) for a in args if not Path(a).is_dir()]
    repos = repos_dir()
    pages = sorted(docs.rglob("*.md"))
    if "--stamp-all" in flags:
        for page in pages:
            done = stamp(page, repos)
            print(f"stamped {page}: {' '.join(done)}" if done else f"skipped {page} (no embeds)")
        return 0
    if "--stamp" in flags:
        for page in pages_arg:
            print(f"stamped {page}: {' '.join(stamp(page, repos)) or 'nothing to stamp'}")
        return 0
    bad = 0
    for page in pages:
        status, messages, rows = page_report(page, repos)
        if status == "NO-EMBEDS":
            continue
        if "--apply-shift" in flags and status == "STALE" and not any(r[3] in ("CHANGED", "gone") for r in rows):
            fixed = apply_shift(page, rows)
            print(f"FIXED  {page}: {fixed} embed(s) moved to their new lines; check the page, then --stamp it")
            continue
        if status != "FRESH":
            bad += 1
        print(f"{status:<8} {page}")
        for line in messages:
            print(line)
        if "--diff" in flags:
            for path, a, b, kind, shift, hunks in rows:
                for hunk in hunks if kind in ("CHANGED", "gone") else []:
                    print(f"    --- {path}:{a}-{b}\n" + "\n".join("    " + h for h in hunk.splitlines()[:30]))
    fresh = sum(1 for p in pages if page_report(p, repos)[0] == "FRESH")
    print(f"stale_pages: {len(pages)} pages, {fresh} fresh, {bad} to look at")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
