---
name: warn-test-weakening
enabled: true
event: file
pattern: pytest\.mark\.(skip|skipif|xfail)|pytest\.(skip|xfail)\(|pragma:\s*no cover
---

You are skipping or xfailing a test, or excluding code from coverage. The rules allow this only with a
stated reason: `# pragma: no cover` only for unreachable defensive code, never to reach a threshold; never
skip, xfail or loosen a test to make it pass without telling Burak why. State the reason in your reply.
