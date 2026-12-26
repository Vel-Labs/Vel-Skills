# Contributing

Each public skill lives at `skills/<group>/<kebab-name>/`.

`<group>` is a short topic name such as `media`. `<kebab-name>` is lowercase words separated by hyphens, and it matches the `name` in that skill's frontmatter.

## Working copy

Clone this library as your local skills folder. Store private skills under
ignored `private/<name>/`. Link agent skill folders to the corresponding skill
directories in the checkout and leave vendor-managed installs in place. Check
review metadata for both locations with `check_reviews.py --include-private`.

## SKILL.md

`SKILL.md` starts with YAML frontmatter. `name` is the folder name. `description` says when to use the skill, so an agent can match it to a task.

```yaml
---
name: kebab-name
description: When to use this skill.
metadata:
  origin: internal              # internal | external | adapted
  source: Vel-Skills            # upstream URL for external and adapted
  source-ref: <commit or tag>   # external and adapted only
  created: "YYYY-MM-DD"
  reviewed: "YYYY-MM-DD"
  reviewed-by: <person or agent>
  review-every-days: "90"       # 14 to 30 for external and adapted
  review-due: "YYYY-MM-DD"      # reviewed + review-every-days
  keep: "YYYY-MM-DD"            # optional: kept by a person's decision on this day; lasts 180 days
  notes: <one line shown in the index>
---
```

The review fields are explained in [skills/meta/skill-review](skills/meta/skill-review/SKILL.md).
Record the redistribution license in top-level `license` and retain required
notices for external and adapted skills. These skills are pinned copies: never fetch, `npx -y` or run `@latest`
upstream code at use time, and start the body with the review check section.

The body defines these sections:

- Purpose
- Inputs
- Outputs
- Non-goals
- Workflow
- Checks
- Failure modes & recovery

Helper files (scripts, styles, timelines, notes) sit in the same folder. Refer to them by relative path, such as `./edit_demo.sh` or `FRONTEND_STYLE.md`. Do not point at a path outside the skill folder.

Copy [templates/SKILL_TEMPLATE.md](templates/SKILL_TEMPLATE.md) when starting a skill.

## Secrets and portability

No secrets, tokens, personal data, or employer/client data anywhere in a skill: not in `SKILL.md`, not in examples, not in timelines, not in comments.

Scripts must be portable (no absolute machine paths). Prefer paths relative to the skill file, a temporary directory from the standard library, and flags the caller passes in. Do not commit virtualenvs, bytecode caches, or screen recordings. A sample video belongs under `examples/` only (see `.gitignore`).

## Retiring a skill

A person decides to retire a skill. What happens to its folder depends on who holds the original.

- **Internal skills** (`origin: internal`) exist only here, so they are archived. Move the folder with `git mv` to `archive/<group>/<kebab-name>/`. `archive/` sits outside `skills/`, so the index and the review check skip it. Never link an archived skill into an agent's skills directory. To bring one back, move it into `skills/` again and review it.
- **External and adapted skills** are deleted, not archived. The vendor holds the original, and a pinned copy that nobody reviews only goes out of date. Add an entry to [RETIRED.md](RETIRED.md) with the skill's name, its `source` and `source-ref`, the date, the reason, and what our copy changed. To bring one back, adopt the vendor's current version as a new skill.
- **Private skills** move to a folder in `private/archive/` named for the day they were retired, as that folder's own README says.

To keep a skill that the lifecycle report lists as a retire candidate, add `keep: "YYYY-MM-DD"` to its metadata with the day of the decision. The report then lists it under "Kept on purpose".

A keep decision is a renewal, not a permanent pass. It lasts 180 days. After that the skill is a retire candidate again until a person either renews it, by setting `keep` to the day of the new decision, or retires it. A kept skill still follows its review cycle, so it is brought up to date like any other. Only a person adds, renews or removes this line.

For each retired skill:

1. Remove its links from every agent skills directory. A link to a moved or deleted folder breaks.
2. Search the library for its name and fix or remove each reference.
3. Run `build_index.py` and `check_reviews.py`, then open a pull request as for any other change.

## New-skill checklist

- [ ] Folder is `skills/<group>/<kebab-name>/`, and `name` in the frontmatter matches `<kebab-name>`.
- [ ] `description` says when to use the skill.
- [ ] Body includes Purpose, Inputs, Outputs, Non-goals, Workflow, Checks, and Failure modes & recovery.
- [ ] Every helper is referenced by a relative path, and those files are in the folder.
- [ ] No secrets, tokens, personal data, or employer/client data.
- [ ] Scripts are portable: no absolute machine paths.
- [ ] `bash -n` passes on each `.sh`. `python3 -m py_compile` passes on each `.py`. Caches from that check are not committed.
- [ ] `.sh` and `.py` files that are meant to be run are executable.
- [ ] Review metadata is filled in, and `review-due` equals `reviewed` plus `review-every-days`.
- [ ] External and adapted skills: `source` and an exact `source-ref`, a pinned copy, upstream telemetry or runtime fetching noted in `notes`, and the review check section first in the body.
- [ ] On a branch, run `build_index.py` and `check_reviews.py` before committing. Stage explicit paths and scan the staged changes for private data. Open a pull request and merge only with the person's authorization.
- [ ] No `__pycache__/`, `.venv/`, or stray `*.mp4` (samples only under `examples/`).
