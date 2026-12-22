# Agent instructions — KimiStudio (Grok Build)

## Always read the README

Before changing scripts, generating files, or suggesting commands, read `README.md` in this folder.

It is the source of truth for scripts, CLI options, folder layout, providers, and where outputs go. Prefer it over chat memory when they disagree.

## Input vs output — never overwrite originals

| Folder | Role |
|---|---|
| `input\` | Source material only (briefs, sample posters, reference files). **Read, do not overwrite.** |
| `output\` | All generated files (`output\decks`, `output\posters`, `output\certificates`, `output\standees`, `output\drafts`, `output\docs`, …). |
| `data\` | Saved model replies and facts for redraw — not a substitute for `output\` deliverables. |

- Never write generated files over anything under `input\`.
- Never use `--out` (or a regen path) under `input\`.
- Put revisions under `output\` (paths as in the README / `config.json`).
- Prefer time-suffixed or new names so earlier outputs stay available for comparison when the README says so.

## Scripts

Use the script named in the README for the task. Do not invent a parallel pipeline unless the user asks for a new script.
