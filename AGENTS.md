# Project rules

## Language
- Talk to me in Turkish. Code, comments, docstrings, commit messages: English.

## Architecture
- Modular, hierarchical package: src/<pkg>/{common,core,io,app}.
  - common: units.py, constants.py, exceptions.py, types.py — imports nothing else from <pkg>.
  - core: pure calculations — imports only common.
  - io: readers/writers (test data, ODB, config) — imports core, common.
  - app: CLI, PyQt6 GUI, Abaqus scripts — may import everything below.
- Imports point downward only. NO circular dependencies; `lint-imports` must pass.
- Absolute imports only; no relative imports, no `import *`.
- One responsibility per module; modules ≲ 400 lines, functions ≲ 50 lines, complexity ≤ 10.
- Public API via `__all__`; internal helpers prefixed `_`.

## No backward-compatibility layers
- When renaming or changing an API, update every call site in the same change.
- No compatibility aliases, re-export shims, deprecated wrappers, `try/except ImportError` fallbacks for old names, or `*args/**kwargs` kept for old signatures.
- Record breaking changes in CHANGELOG.md.

## Units
- One unit system per project, stated at the top of each module (SI, or consistent mm-N-MPa for FE).
- All conversions go through common/units.py (explicit functions or one shared pint registry).
- Convert only at boundaries (input read, output write/display). The calculation layer never converts.
- Every conversion function has a test against a cited reference value (e.g. NIST SP 811).
- No magic numbers: constants live in common/constants.py with units in their names.

## Code quality
- ruff (format + check) and mypy are dev dependencies; mypy --strict must pass on common, core, io.
- Type arrays as numpy.typing.NDArray[np.float64].
- Parameters are frozen dataclasses validated on creation; never mutate input arrays unless the name says `_inplace`.
- Exception hierarchy in common/exceptions.py; no bare except, no silent fallback values.
- logging, not print (except final output of quick scripts).
- No dead or commented-out code in commits; no TODO without an issue link.

## Tests (important)
- pytest. Test the physics: analytical benchmarks with cited sources, invariants (equilibrium, symmetry, energy), limits, mesh/time-step convergence, golden regression files.
- Compare floats with numpy.testing.assert_allclose / pytest.approx; every tolerance has a comment saying why.
- Keep Abaqus-specific code thin; test the pure-Python core without abaqus imports. Mark FE runs `slow`.
- Never loosen a tolerance or delete a test to make it pass without telling me why.
- Coverage threshold on core ≈ 90%.

## Sources and bibliography
- Every equation/model/algorithm cites its source in the docstring (author, year, title, eq./section, DOI) with a key from docs/references.bib.
- Code adapted from outside (GitHub, docs, Stack Overflow, paper code): header comment with URL, version/commit, license, what changed; list it in THIRD_PARTY_NOTICES.md. Check license compatibility (GPL obligations, CC BY-SA attribution).
- Never invent a citation; mark unverifiable ones UNVERIFIED and tell me.
- Non-obvious design decisions get a short ADR in docs/adr/.

## Precedence over minimal-code modes
- The rules in this file are explicitly requested scope. Ponytail, karpathy-guidelines or any "lazy"/minimal mode must NOT drop: tests per the Tests section, docstrings with units and sources, common/units.py conversions, the exception hierarchy, or type hints.
- Minimal means no unrequested features, options, abstractions or dependencies — not fewer tests or less documentation.

## Reproducibility
- Dependencies in pyproject.toml, pinned/locked for anything that feeds a paper or thesis.
- Seed all randomness; save config + git commit + environment with every result set.

## Workflow
- Before writing code, detect installed versions (Python, NumPy, SciPy, PyQt6, Abaqus via `abaqus python --version`) and check that version's docs.
- Minimal, surgical changes; state assumptions; define how success is verified.
- After changes: run ruff, mypy, lint-imports, fast tests; report results in 2–5 lines.

## This repo
- This repo predates these rules: flat scripts in the repo root, no `src/<pkg>` layout, no pyproject tooling. Apply the rules to every new or changed piece of code. Do not restructure the repo or add strict tooling (ruff, mypy, import-linter, pre-commit) unless I ask; when I do, propose the migration plan first.
- Several variants of the same tool live side by side (TRDSP_*, Son_*, *_Claude, *_GPT). Ask me which file is current before editing.
- This repository is public: never commit test data, credentials, or company-confidential material.
