---
name: warn-claude-md-edit
enabled: true
event: file
conditions:
  - field: file_path
    operator: regex_match
    pattern: (^|[\\/])CLAUDE\.md$
---

CLAUDE.md contains only `@AGENTS.md` (Kwizztonn/Agents rules). Put rules for every agent in the AGENTS.md
"This repo" section (global rules: Kwizztonn/Agents), personal notes in `.claude.local.md` (gitignored), and
corrected mistakes in `.claude/napkin.md`. Undo this edit unless Burak asked for it.
