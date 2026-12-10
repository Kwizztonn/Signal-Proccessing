---
name: warn-silent-failure
enabled: true
event: file
pattern: filterwarnings\(\s*["']ignore|verify\s*=\s*False|_create_unverified_context|except\s*:|except\s+(Base)?Exception\s*:\s*(pass|\.\.\.)
---

This hides failures: a bare `except`, a swallowed exception, silenced warnings or disabled certificate
checks. The rules require a specific exception with the offending value and no silent fallback. Use a
narrow exception type, or tell Burak why this one is needed.
