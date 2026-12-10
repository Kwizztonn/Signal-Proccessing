---
name: warn-force-push-or-merge
enabled: true
event: bash
pattern: git\s+push\b.*(--force|--force-with-lease|\s-f\b)|git\s+push\s+\S+\s+(\S+:)?(main|master)\b|git\s+merge\b
---

Changes go to a branch and a draft PR; nothing is merged, force-pushed or pushed to main without Burak's
explicit approval in this conversation. If he has not approved this exact command, stop and ask.
