#!/usr/bin/env python3
"""Report each skill's review state, real use and installs on one page. Changes nothing.

Usage:
    python3 lifecycle_report.py [--include-private] [--projects DIR ...] [--depth N]
                                [--library DIR] [--out FILE] [--no-usage]
                                [--today YYYY-MM-DD] [--stale-days N] [--new-days N]
                                [--bulk N] [--keep-days N] [--cache FILE]

For every skill in the library this file belongs to (or --library), shows:
  - review state, from the same metadata check_reviews.py reads
  - last use by Codex and by Claude Code, read from their local session files
  - where it is installed: each agent's skills folder, plus any `.agents/skills`
    or `.claude/skills` folder found under --projects
and lists retire candidates and install drift (copies, broken links, links that
leave the library). A skill whose metadata has `keep: "YYYY-MM-DD"` was kept by
a person's decision on that day. The decision lasts --keep-days (default 180):
until then the skill is listed under "Kept on purpose", and after that it is a
retire candidate again until a person renews the date or retires it. A kept
skill still needs its reviews. A session that names more than --bulk skills (default 15) is
library upkeep, not use, and is left out of the use counts. Private skills are included only with --include-private, so
the report then names them: keep that output out of public places.

Reading the session files is slow the first time. Results per file are kept in
--cache (default ~/.cache/skill-lifecycle/usage.json) and reused while the
file's size and modification time stay the same. Standard library only; zstd
session files need Python 3.14 or the `zstd` command.
"""

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_meta import read  # noqa: E402

CACHE_VERSION = 1
SKILL_PATH = re.compile(rb"([A-Za-z0-9_.\-]+)/SKILL\.md")
CODEX_CALLS = (b'"type":"function_call"', b'"type":"custom_tool_call"', b'"type":"local_shell_call"')
ROLLOUT_DAY = re.compile(r"rollout-(\d{4}-\d{2}-\d{2})")
MAX_LINE = 3_000_000
PRUNE = {"node_modules", ".git", ".venv", "worktrees", "dist", "build", "__pycache__"}


def norm(name: str) -> str:
    return name.replace("_", "-").lower()


# ---------------------------------------------------------------- library

def library_skills(library: Path, include_private: bool) -> list[dict]:
    found = []
    for path in sorted((library / "skills").glob("*/*/SKILL.md")):
        found.append({"area": "public", "label": f"{path.parent.parent.name}/{path.parent.name}", "path": path})
    if include_private:
        for path in sorted((library / "private").glob("*/SKILL.md")):
            found.append({"area": "private", "label": f"private/{path.parent.name}", "path": path})
    for item in found:
        item["name"] = item["path"].parent.name
        item["real"] = item["path"].parent.resolve()
        try:
            skill = read(item["path"])
            item["origin"] = skill.origin or "?"
            item["created"] = skill.meta.get("created", "")
            item["keep"] = kept_on(skill.meta.get("keep", ""))
            item["problems"] = skill.problems()
            item["due"] = skill.due()
        except (OSError, UnicodeError):
            item.update(origin="?", created="", keep="", problems=["cannot read metadata"], due=None)
    return found


def kept_on(value: str) -> str:
    """The day in a skill's `keep` line, or "" when it has none or it is not a date."""
    try:
        return value if date.fromisoformat(value).isoformat() == value else ""
    except ValueError:
        return ""


def review_state(item: dict, today: date, soon: date) -> str:
    if item["problems"]:
        return "MISSING"
    if item["due"] < today:
        return "OVERDUE"
    return "DUE SOON" if item["due"] <= soon else "OK"


# ---------------------------------------------------------------- installs

def install_roots(home: Path, projects: list[Path], depth: int) -> list[tuple[str, Path]]:
    roots = [(f"~/.{agent}/skills", home / f".{agent}" / "skills") for agent in ("codex", "claude", "agents")]
    for top in projects:
        top = top.expanduser().resolve()
        base = len(top.parts)
        for current, dirs, _ in os.walk(top):
            here = Path(current)
            for agent_dir in (".agents", ".claude"):
                candidate = here / agent_dir / "skills"
                if candidate.is_dir():
                    roots.append((short(candidate, home), candidate))
            level = len(here.parts) - base
            dirs[:] = [] if level >= depth else [d for d in dirs if d not in PRUNE and not d.startswith(".")]
    seen, unique = set(), []
    for label, root in roots:
        try:
            real = root.resolve()
        except OSError:
            continue
        if root.is_dir() and real not in seen:
            seen.add(real)
            unique.append((label, root))
    return unique


def short(path: Path, home: Path) -> str:
    try:
        return "~/" + path.relative_to(home).as_posix()
    except ValueError:
        return path.as_posix()


def read_installs(roots, library: Path, by_real: dict) -> tuple[dict, list[tuple[str, str, str]]]:
    """Return {skill real path: [place labels]} and drift rows (kind, place, entry)."""
    places = defaultdict(list)
    drift = []
    lib_real = library.resolve()
    names = {norm(item["name"]) for item in by_real.values()}
    for label, root in roots:
        for entry in sorted(root.iterdir()):
            if entry.name.startswith(".") or entry.name == "synced":
                continue
            if entry.is_symlink():
                if not entry.exists():
                    drift.append(("broken link", label, entry.name))
                    continue
                real = entry.resolve()
                if real in by_real:
                    places[real].append(label)
                    target = Path(os.readlink(entry))
                    target = target if target.is_absolute() else entry.parent / target
                    direct = Path(os.path.normpath(target))
                    homes = {library / "private", lib_real / "private"}
                    groups = {library / "skills", lib_real / "skills"}
                    if direct.parent not in homes and direct.parent.parent not in groups:
                        drift.append(("linked through an old path", label, entry.name))
                elif not real.is_relative_to(lib_real):
                    drift.append(("link leaves the library", label, entry.name))
            elif (entry / "SKILL.md").is_file():
                kind = "copy of a library skill" if norm(entry.name) in names else "skill kept outside the library"
                drift.append((kind, label, entry.name))
    return places, drift


# ---------------------------------------------------------------- usage

def open_lines(path: str):
    if not path.endswith(".zst"):
        return open(path, "rb")
    try:
        from compression import zstd
        raw = zstd.open(path, "rb", options={zstd.DecompressionParameter.window_log_max: 31})
        return io.BufferedReader(raw, buffer_size=1 << 20)
    except ImportError:
        exe = shutil.which("zstd")
        if not exe:
            raise OSError("no zstd reader")
        return subprocess.Popen([exe, "-dc", "--long=31", path], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL).stdout


def scan_codex(path: str) -> dict[str, str]:
    match = ROLLOUT_DAY.search(path)
    day = match.group(1) if match else date.fromtimestamp(os.path.getmtime(path)).isoformat()
    names = set()
    with open_lines(path) as lines:
        for line in lines:
            if len(line) > MAX_LINE or b"SKILL.md" not in line:
                continue
            head = line[:260]
            if any(kind in head for kind in CODEX_CALLS):
                names.update(found.decode("utf-8", "replace") for found in SKILL_PATH.findall(line))
    return {norm(name): day for name in names}


def scan_claude(path: str) -> dict[str, str]:
    fallback = date.fromtimestamp(os.path.getmtime(path)).isoformat()
    hits: dict[str, str] = {}
    with open(path, "rb") as lines:
        for line in lines:
            if len(line) > MAX_LINE or b'"tool_use"' not in line:
                continue
            if b'"name":"Skill"' not in line and not (b'"name":"Read"' in line and b"SKILL.md" in line):
                continue
            try:
                record = json.loads(line)
                blocks = record["message"]["content"]
            except (ValueError, KeyError, TypeError):
                continue
            day = str(record.get("timestamp") or "")[:10] or fallback
            for block in blocks if isinstance(blocks, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                given = block.get("input") or {}
                name = None
                if block.get("name") == "Skill" and ":" not in str(given.get("skill", ":")):
                    name = str(given["skill"])
                elif block.get("name") == "Read" and str(given.get("file_path", "")).endswith("/SKILL.md"):
                    name = Path(given["file_path"]).parent.name
                if name:
                    hits[norm(name)] = max(hits.get(norm(name), ""), day)
    return hits


def scan_one(job: tuple[str, str]):
    agent, path = job
    try:
        stat = os.stat(path)
        hits = scan_codex(path) if agent == "codex" else scan_claude(path)
        return agent, path, [stat.st_size, int(stat.st_mtime)], hits
    except (OSError, EOFError, ValueError):
        return agent, path, None, {}


def session_files(home: Path) -> list[tuple[str, str]]:
    jobs = []
    for folder in (home / ".codex" / "sessions", home / ".codex" / "archived_sessions"):
        if folder.is_dir():
            jobs += [("codex", str(p)) for p in folder.rglob("rollout-*") if p.name.endswith((".jsonl", ".jsonl.zst"))]
    folder = home / ".claude" / "projects"
    if folder.is_dir():
        jobs += [("claude", str(p)) for p in folder.rglob("*.jsonl")]
    return jobs


def read_usage(home: Path, cache_file: Path, bulk: int) -> dict:
    """Return {agent: {"files", "unread", "bulk", "sessions": {name: n}, "last": {name: day}}}."""
    try:
        cache = json.loads(cache_file.read_text())
        entries = cache["files"] if cache.get("version") == CACHE_VERSION else {}
    except (OSError, ValueError, KeyError):
        entries = {}
    jobs = session_files(home)
    todo, kept = [], {}
    for agent, path in jobs:
        entry = entries.get(path)
        try:
            stat = os.stat(path)
        except OSError:
            continue
        if entry and entry["stat"] == [stat.st_size, int(stat.st_mtime)]:
            kept[path] = entry
        else:
            todo.append((agent, path))
    unread = defaultdict(int)
    if todo:
        print(f"Reading {len(todo)} new or changed session files ({len(kept)} from cache)...", file=sys.stderr)
        with ProcessPoolExecutor() as pool:
            for agent, path, stat, hits in pool.map(scan_one, todo, chunksize=8):
                if stat is None:
                    unread[agent] += 1
                else:
                    kept[path] = {"agent": agent, "stat": stat, "hits": hits}
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps({"version": CACHE_VERSION, "files": kept}))
        except OSError as error:
            print(f"Could not write the usage cache: {error}", file=sys.stderr)
    usage = {a: {"files": 0, "unread": unread[a], "bulk": 0, "sessions": defaultdict(int), "last": {}}
             for a in ("codex", "claude")}
    for entry in kept.values():
        agent = usage[entry["agent"]]
        agent["files"] += 1
        if len(entry["hits"]) > bulk:
            agent["bulk"] += 1
            continue
        for name, day in entry["hits"].items():
            agent["sessions"][name] += 1
            agent["last"][name] = max(agent["last"].get(name, ""), day)
    return usage


# ---------------------------------------------------------------- report

def use_state(item: dict, last: str, today: date, stale_days: int, new_days: int) -> str:
    try:
        if item["created"] and (today - date.fromisoformat(item["created"])).days < new_days:
            return "new"
    except ValueError:
        pass
    if not last:
        return "never used"
    return "in use" if (today - date.fromisoformat(last)).days <= stale_days else "not used lately"


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    if not rows:
        return ["None.", ""]
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |" for row in rows]
    return out + [""]


def build(args) -> str:
    today = date.fromisoformat(args.today)
    soon = today + timedelta(days=args.soon)
    home = Path.home()
    library = args.library.expanduser().resolve()
    items = library_skills(library, args.include_private)
    by_real = {item["real"]: item for item in items}
    roots = install_roots(home, args.projects or [], args.depth)
    places, drift = read_installs(roots, library, by_real)
    usage = None if args.no_usage else read_usage(home, args.cache.expanduser(), args.bulk)

    rows = []
    for item in items:
        key = norm(item["name"])
        codex = usage["codex"]["last"].get(key, "") if usage else ""
        claude = usage["claude"]["last"].get(key, "") if usage else ""
        sessions = (usage["codex"]["sessions"].get(key, 0) + usage["claude"]["sessions"].get(key, 0)) if usage else 0
        item.update(
            review=review_state(item, today, soon),
            codex=codex, claude=claude, sessions=sessions,
            use=use_state(item, max(codex, claude), today, args.stale_days, args.new_days) if usage else "not measured",
            places=places.get(item["real"], []),
        )
        rows.append(item)

    def line(item):
        return [item["label"], item["origin"], item["review"] + (f" ({item['due']})" if item["due"] else ""),
                item["use"], item["codex"] or "-", item["claude"] or "-", item["sessions"], len(item["places"])]

    header = ["Skill", "Origin", "Review", "Use", "Last in Codex", "Last in Claude", "Sessions", "Installs"]
    count = lambda test: sum(1 for item in rows if test(item))  # noqa: E731
    unused = [i for i in rows if i["use"] in ("never used", "not used lately")]
    for item in rows:
        item["renew"] = date.fromisoformat(item["keep"]) + timedelta(days=args.keep_days) if item["keep"] else None
    kept = [i for i in rows if i["renew"] and i["renew"] >= today]
    candidates = [i for i in unused if i not in kept]
    lapsed = [i for i in candidates if i["renew"]]
    late = [i for i in rows if i["review"] in ("OVERDUE", "MISSING")]
    out = [f"# Skills lifecycle report, {today}", ""]
    scope = "public and private" if args.include_private else "public only"
    out += [f"Library: {len(rows)} skills ({scope}). This report changes nothing.", ""]
    out += table(["Measure", "Count"], [
        ["Review OK", count(lambda i: i["review"] == "OK")],
        ["Review due within %d days" % args.soon, count(lambda i: i["review"] == "DUE SOON")],
        ["Review overdue or metadata missing", len(late)],
        ["In use (last %d days)" % args.stale_days, count(lambda i: i["use"] == "in use")],
        ["Not used lately", count(lambda i: i["use"] == "not used lately")],
        ["Never used", count(lambda i: i["use"] == "never used")],
        ["New (under %d days old, not judged)" % args.new_days, count(lambda i: i["use"] == "new")],
        ["New and not used yet", count(lambda i: i["use"] == "new" and not i["sessions"])],
        ["Retire candidates", len(candidates)],
        ["Kept on purpose", len(kept)],
        ["Keep decisions lapsed", len(lapsed)],
        ["Installed nowhere", count(lambda i: not i["places"])],
        ["Install drift findings", len(drift)],
    ])

    out += ["## Retire candidates", "",
            f"Not used in the last {args.stale_days} days, or never, and older than {args.new_days} days. "
            "Retiring is a person's decision. To keep one, add `keep: \"YYYY-MM-DD\"` to its metadata, "
            f"or renew the date if its keep decision lapsed. A keep decision lasts {args.keep_days} days.", ""]
    out += table(header + ["Keep decision"],
                 [line(i) + [f"lapsed {i['renew']}" if i["renew"] else "-"]
                  for i in sorted(candidates, key=lambda i: (i["codex"] or i["claude"], i["label"]))])

    out += ["## Kept on purpose", "",
            f"A person decided to keep these on the day shown. The decision lasts {args.keep_days} days: after "
            "\"Renew by\" the skill is a retire candidate again until a person renews the date or retires it. "
            "Kept skills still need their reviews. Remove the `keep` line once the skill is in use again.", ""]
    out += table(header + ["Kept since", "Renew by"],
                 [line(i) + [i["keep"], i["renew"]] for i in sorted(kept, key=lambda i: (i["renew"], i["label"]))])

    out += ["## Reviews to do", "", "Overdue or missing metadata, and in use, new or kept on purpose. "
            "Overdue skills that are also retire candidates are in that list instead.", ""]
    out += table(header, [line(i) for i in late if i not in candidates])

    out += ["## Install drift", ""]
    out += table(["Finding", "Where", "Entry"], [list(row) for row in sorted(drift)])

    out += ["## Installed nowhere", "", "In the library, but no agent or project folder links to them.", ""]
    out += table(header, [line(i) for i in rows if not i["places"]])

    out += ["## Where skills are installed", ""]
    per_place = defaultdict(int)
    for item in rows:
        for place in item["places"]:
            per_place[place] += 1
    out += table(["Place", "Library skills linked"], [[label, per_place.get(label, 0)] for label, _ in roots])

    out += ["## All skills", ""]
    out += table(header + ["Installed in"], [line(i) + [", ".join(i["places"]) or "-"] for i in rows])

    out += ["## How this was measured", ""]
    if usage:
        for agent, title in (("codex", "Codex"), ("claude", "Claude Code")):
            data = usage[agent]
            note = f" {data['unread']} could not be read." if data["unread"] else ""
            out.append(f"- {title}: {data['files']} session files read; {data['bulk']} named more than "
                       f"{args.bulk} skills and were left out as library upkeep.{note}")
        out += [
            "- Codex use: a tool call in a session names the skill's `SKILL.md`. An edit to one skill counts as use.",
            "- Claude Code use: the session invoked the skill, or read its `SKILL.md`. Plugin skills are not counted.",
            "- Use is matched by folder name, so two skills with one name share a count.",
            "- \"Never used\" means no use in the session files still on this machine.",
        ]
    else:
        out.append("- Use was not measured (--no-usage).")
    out += [f"- Installs: {len(roots)} skills folders checked. Pass --projects to look inside project folders.",
            "- Review state uses the same rules as `check_reviews.py`.", ""]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--library", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--projects", action="append", type=Path, help="folder to search for project skills folders")
    parser.add_argument("--depth", type=int, default=4, help="how deep to search under --projects (default 4)")
    parser.add_argument("--include-private", action="store_true")
    parser.add_argument("--no-usage", action="store_true", help="skip reading session files")
    parser.add_argument("--cache", type=Path, default=Path("~/.cache/skill-lifecycle/usage.json"))
    parser.add_argument("--today", default=date.today().isoformat())
    parser.add_argument("--soon", type=int, default=7)
    parser.add_argument("--stale-days", type=int, default=90)
    parser.add_argument("--new-days", type=int, default=30)
    parser.add_argument("--bulk", type=int, default=15, help="sessions naming more skills than this are not use")
    parser.add_argument("--keep-days", type=int, default=180, help="how long a keep decision lasts (default 180)")
    parser.add_argument("--out", type=Path, help="write the report here instead of printing it")
    args = parser.parse_args()
    report = build(args)
    if args.out:
        args.out.expanduser().write_text(report + "\n", encoding="utf-8")
        print(f"Wrote {args.out} at {datetime.now():%H:%M}.", file=sys.stderr)
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
