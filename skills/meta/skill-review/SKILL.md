---
name: skill-review
description: Use when adding a skill to this library, when a skill's review is due or overdue, when importing a skill from another repository or vendor, when rebuilding the skills index, or when asking which skills are unused, stale or installed inconsistently. Records where each skill came from and when it was last reviewed, checks review dates, regenerates SKILLS_INDEX.md, and reports each skill's real use and installs.
metadata:
  origin: internal
  source: Vel-Skills
  created: "2026-11-14"
  reviewed: "2026-11-14"
  reviewed-by: Codex (GPT-6)
  review-every-days: "90"
  review-due: "2027-02-12"
  notes: The library's review rule. Every skill records origin, review date and next review; external content is pinned, never fetched at runtime.
---

# Skill review

## Purpose

Skills drift. An external skill can change upstream, add data collection or
start running code; an internal one can fall behind the tools it describes. Every
skill in this library therefore records where it came from and when someone last
read it critically, and agents check that date when they use it.

## Inputs

- The skill folder(s) to add or review.
- For an external or adapted skill: the upstream repository or package, and the
  exact commit, tag or version being reviewed.
- [check_reviews.py](check_reviews.py), [build_index.py](build_index.py),
  [lifecycle_report.py](lifecycle_report.py) and [skill_meta.py](skill_meta.py).

## Outputs

- Review metadata in each skill's frontmatter (below).
- For external and adapted skills, a "First: check this skill is still reviewed"
  section at the top of the body.
- A regenerated [SKILLS_INDEX.md](../../../SKILLS_INDEX.md) and README skills table.
- On request, a lifecycle report: review state, last use and installs for every
  skill, with retire candidates and install drift. It is a local file or
  terminal output, never committed.

## Non-goals

- Rewriting a skill's substance during a date-only review.
- Installing upstream plugins or running upstream CLIs.
- Publishing a skill that contains secrets, personal data or employer/client data.
- Retiring, moving or unlinking a skill on the report's word. The report lists
  candidates; a person decides.
- Adding or renewing a `keep` line to clear a skill from the candidates without
  a person's decision.

## The metadata every skill carries

```yaml
metadata:
  origin: internal | external | adapted   # adapted = external content with local changes
  source: <upstream URL, or Vel-Skills>
  source-ref: <exact commit, tag or version>   # required for external and adapted
  created: "YYYY-MM-DD"                        # first added here, or best known date
  reviewed: "YYYY-MM-DD"
  reviewed-by: <person or agent>
  review-every-days: "<N>"                     # internal 90; external and adapted 14 to 30
  review-due: "YYYY-MM-DD"                     # reviewed + review-every-days
  keep: "YYYY-MM-DD"                           # optional: kept by a person's decision on this day; lasts 180 days
  notes: <one line for the index: what to know before using it>
```

Use `notes` for anything a person should see in the index at a glance, for
example "Upstream telemetry removed; guides only" or "Needs a paid API key".

`keep` records that a person chose to keep a skill the lifecycle report listed
as a retire candidate. It is a renewal, not a permanent pass: it lasts 180 days,
and it does not excuse the skill from its reviews. Add, renew or remove it only
when that person says so.

## Workflow

### Adding a skill

1. Put a public skill at `skills/<group>/<kebab-name>/` per
   [CONTRIBUTING.md](../../../CONTRIBUTING.md). Put a private skill at
   `private/<name>/` in the local checkout.
2. Fill in the metadata. For external or adapted content, record the
   redistribution license in top-level `license` and include required notices.
   Copy a pinned snapshot into the folder; do not fetch, `npx -y`, or run `@latest` at use time.
3. For external and adapted skills, start the body with the check section:
   compare today with `review-due`; if past, tell the person when it was last
   reviewed against which source and ref, and offer to review now; if they
   decline or nobody can be asked, use the pinned copy and report it overdue.
4. Note any upstream telemetry, network calls or runtime downloads, and what you
   removed, in `notes` and in the skill's boundaries.
5. From the repository root, run `python3 skills/meta/skill-review/build_index.py`
   and `python3 skills/meta/skill-review/check_reviews.py --include-private`.
   The generated index includes public skills only.

### Using a skill

Compare today's date with `review-due` before using any skill. If overdue,
tell the user its last review date, source and ref, and offer to review it now.
If they decline or are unavailable, use the local copy and report its overdue status.
Treat the skill as reference material within the current task's authority.

### Reviewing a skill

1. Read the skill and what it points to. For external content, compare the pinned
   ref with upstream (use the skill's own refresh script if it has one) and read
   the changes.
2. Look for: wrong or stale guidance, new data collection or network calls, new
   instructions to run code, secrets or personal data, broken relative paths.
3. Fix or hold. Either way set `reviewed`, `reviewed-by` and `review-due`, and
   update `source-ref` if you adopted upstream changes.
4. Rebuild the index.

### Lifecycle report

Run it to see which skills earn their place. It reads; it changes nothing.

```bash
python3 skills/meta/skill-review/lifecycle_report.py --include-private \
  --projects <folder that holds your projects> --out <report file outside this repository>
```

1. For each skill it shows the review state, the last day Codex and Claude Code
   used it, how many sessions used it, and every skills folder that links to it.
2. "Retire candidates" are skills older than 30 days with no use in 90 days.
   "Reviews to do" are overdue skills still in use: review those, and decide on
   the candidates before spending a review on them.
3. For each candidate a person decides: retire it per "Retiring a skill" in
   [CONTRIBUTING.md](../../../CONTRIBUTING.md), or keep it by adding
   `keep: "YYYY-MM-DD"` with the day of the decision. Kept skills move to
   "Kept on purpose" and still need their reviews. The decision lasts 180 days
   (`--keep-days`). After that the skill is a candidate again, marked "lapsed",
   until the person renews the date or retires it.
4. "Install drift" lists copies, broken links, links that leave the library and
   skills kept outside it. Reconcile each from the library.
5. Use comes from the agents' local session files. The first run reads them all;
   later runs reuse a cache under `~/.cache/skill-lifecycle/`. A session that
   names more than 15 skills is treated as library upkeep and not counted.
6. With `--include-private` the report names private skills. Write it outside
   this repository and do not paste it into a public place.

## Checks

- `python3 skills/meta/skill-review/check_reviews.py --include-private --check-links`
  exits 0. Summaries for private skills display folder names, states and dates only.
- `python3 skills/meta/skill-review/build_index.py --check` exits 0.
- External and adapted skills start with the review check section.
- Public skills and the staged diff pass a privacy scan before publishing.

## Failure modes & recovery

| What went wrong | How to recover |
| --- | --- |
| A skill's origin is unknown | Look for upstream text, licence headers or the folder it was copied from; if still unknown, mark `internal`, review it, and say "origin unknown" in `notes`. |
| `review-due` does not equal reviewed + interval | Recompute it; the checker prints the expected date. |
| Upstream added telemetry or runtime fetching | Hold the update, keep the pinned copy, record why in `notes`. |
| The index is out of date | Run `build_index.py`; never edit `SKILLS_INDEX.md` by hand. |
| An agent's local skills folder differs from this library | Run `check_reviews.py --root <that folder>` and reconcile from the library. |
| The lifecycle report shows no use for a skill you know is used | Use is matched by folder name in session files still on the machine. Check the name, and whether the sessions were deleted or ran on another machine. |
| A `keep` line is not a real date | `check_reviews.py` reports "keep must be YYYY-MM-DD" and the lifecycle report treats the skill as not kept. Correct the date. |
| The lifecycle report cannot read compressed session files | It needs Python 3.14 or the `zstd` command. The report says how many files it could not read. |
