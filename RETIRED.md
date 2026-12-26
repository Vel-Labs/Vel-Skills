# Retired vendor skills

External and adapted skills that were removed from this library. Their folders are deleted, not archived: the vendor holds the original, and a pinned copy that nobody reviews only goes out of date. This file keeps the record of what was tried and why it was dropped.

To bring one back, adopt the vendor's current version as a new skill under [CONTRIBUTING.md](CONTRIBUTING.md). Do not restore the old pin. The last column lists what our copy changed, so the same changes can be made again.

Retired internal skills are not listed here. They move to `archive/`; see "Retiring a skill" in [CONTRIBUTING.md](CONTRIBUTING.md).

## 2026-12-26

Seven skills, all overdue for review and never used in a working session. Last present at commit `b8f2c1c`.

From [openai/skills](https://github.com/openai/skills), `skills/.curated/`, pinned at `49f948faa9258a0c61caceaf225e179651397431`:

| Skill | Was at | Why retired | What our copy changed |
|---|---|---|---|
| cloudflare-deploy | `skills/web/` | Platform not in use | Preinstalled tooling only, usage metrics and error reporting off; removed implicit CLI downloads and a piped remote installer |
| netlify-deploy | `skills/web/` | Platform not in use | Preinstalled Netlify CLI only, telemetry off; removed implicit CLI downloads |
| render-deploy | `skills/web/` | Platform not in use | Preinstalled CLI with telemetry off, or a configured connector; removed the remote shell installer |
| chatgpt-apps | `skills/web/` | No ChatGPT Apps work | Unchanged copy |
| jupyter-notebook | `skills/data/` | No notebook work | Removed setup commands that can download runtimes or packages |

From [anthropics/skills](https://github.com/anthropics/skills), `skills/`, pinned at `ef740771ac901e03fbca3ce4e1c453a96010f30a`:

| Skill | Was at | Why retired | What our copy changed |
|---|---|---|---|
| canvas-design | `skills/design/` | Claude ships this skill built in | Removed runtime font fetching; replaced a fixed output location |
| internal-comms | `skills/meta/` | Claude ships this skill built in | Unchanged copy |

One more the same day, overdue for review and last used in August 2026. Last present at commit `82cfe2d`.

From [openai/skills](https://github.com/openai/skills), `skills/.curated/`, pinned at `49f948faa9258a0c61caceaf225e179651397431`:

| Skill | Was at | Why retired | What our copy changed |
|---|---|---|---|
| cli-creator | `skills/meta/` | Not used in four months | Unchanged copy |
