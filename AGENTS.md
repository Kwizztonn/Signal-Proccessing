# Project rules

Burak's default rules for every current and future GitHub repository and all general coding work, for Codex,
Claude Code and any agent that reads this file. The user's current request comes first, then more specific
repository instructions, then this file. A repository owns its thresholds, critical-function list, unit
system and frozen files. Apply the engineering Python rules to Python, FEM, simulation and experimental-data
work; adapt the checks to other languages.

Single source of truth: `AGENTS.md` in the private repository Kwizztonn/Agents, installed as
`~/.codex/AGENTS.md`; `~/.claude/CLAUDE.md` imports it with `@~/.codex/AGENTS.md`. Edit the repository copy,
commit it, then copy it to `~/.codex/AGENTS.md`; never edit the installed copy directly. Each repository keeps
a self-contained copy plus its own "This repo" section, because cloud agents, CI and collaborators cannot see
this file.

## Communication
- Talk to me in Turkish. Code, comments, docstrings, configuration and commit messages: English.
- State important assumptions and evaluate engineering tradeoffs directly. Confirm consequential claims with
  current evidence and say which checks could not run (environment, license, missing fixture).

## Interview before work
- Before any non-trivial task (new feature, new module, refactor, analysis), interview me first: one question
  at a time, each with your recommended answer. Cover goal, inputs/outputs and units, constraints, edge cases,
  how success is verified, and what is out of scope. Use the grill-me skill if available. Reuse decisions I
  have already confirmed instead of asking again.
- Stop when we agree; write the result as a short spec (docs/specs/<topic>.md or the PR description) and only
  then start coding.
- Skip the interview only for trivial, unambiguous changes (typo, rename, one-line fix) or when I say
  "no interview".

## Selecting skills
- Use the installed or repository skill whose description matches the task; load its references when needed.
- Literature: `academic-source-scout` (finding and synthesis), `scientific-db-openalex-database` (OpenAlex
  mechanics), `scientific-thinking-scholar-evaluation` (judging a known work).
- Engineering code: `scientific-python-scripts` (implementation), `scientific-python-testing` (verification),
  `engineering-ml-small-data` with `ml-pipeline` (ML on experimental data), `pytorch-patterns` (PyTorch),
  `search-first` (build vs reuse), `source-driven-development` (version-specific docs).
- A routine task may proceed directly when a specialised workflow adds little.

## Design principles: DRY and YAGNI
- DRY: one source of truth for every formula, constant, unit conversion and material property. Extract repeated
  logic on its third occurrence (rule of three); keep two similar pieces separate if merging needs flags or
  special cases.
- YAGNI: no feature, option, parameter, abstraction or dependency that the agreed scope does not need. No
  "for later" code.
- When they conflict, YAGNI wins for new abstractions, DRY wins for duplicated physics or constants.

## Architecture
- Follow the existing layout. New reusable packages: src/<pkg>/{common,core,io,app} is the minimum skeleton,
  not a limit. Add packages and subpackages whenever a responsibility grows (viz/, core/materials/,
  core/failure/, core/buckling/, io/abaqus/, io/testdata/, app/gui/, app/cli/). Every package has one
  responsibility and a declared place in the hierarchy.
  - common: units.py, constants.py, exceptions.py, types.py; imports nothing else from <pkg>.
  - core (+ subpackages): pure calculations; imports only common. No Qt, Abaqus or file I/O in core.
  - io: readers/writers (test data, ODB, config); imports core, common.
  - viz: plotting; imports core, common; independent of io.
  - app: CLI, PyQt6 GUI, Abaqus scripts; may import everything below.
- Imports point downward only. NO circular dependencies; `lint-imports` must pass. Every new package is added
  to the import-linter contracts in the same change (siblings on one layer as "pkg.viz | pkg.io"; internal
  order of a package with subpackages via a `containers` contract).
- Absolute imports only; no relative imports, no `import *`.
- One responsibility per module; modules ≲ 400 lines, functions ≲ 50 lines, cyclomatic complexity ≤ 10.
  Follow explicit, documented repository exceptions.
- Public API via `__all__`; internal helpers prefixed `_`.

## No backward-compatibility layers
- Preserve API behaviour unless a breaking change is agreed. For an agreed change, update every call site in
  the same change and record it in CHANGELOG.md.
- Never add compatibility aliases, re-export shims, deprecated wrappers, `try/except ImportError` fallbacks
  for old names, or `*args/**kwargs` kept for old signatures.

## Units and constants
- One unit system per project, stated at the top of each module (SI, or consistent mm-N-MPa for FE).
- All conversions go through common/units.py (explicit functions or one shared pint registry). Convert only
  at boundaries (input read, output write/display); the calculation layer never converts.
- Every conversion function has a test against a cited reference value (e.g. NIST SP 811).
- No magic numbers: constants live in common/constants.py with units in their names.

## Code quality
- ruff (format + check) and mypy are dev dependencies; `mypy --strict` must pass on common, core and io.
- Type arrays with numpy.typing according to their actual dtype (NDArray[np.float64] for float data).
- Parameters are frozen dataclasses (or other immutable, validated objects) checked on creation; never mutate
  input arrays unless the name says `_inplace`.
- Exception hierarchy in common/exceptions.py. No bare `except`, no silent fallback values: raise a specific
  error with the offending value.
- logging, not print (except the final output of quick scripts).
- No dead or commented-out code in commits; no TODO without an issue link.

## Sources and bibliography
- Every equation, model and algorithm cites its source in the docstring (author, year, title, equation or
  section, DOI) with a key from docs/references.bib.
- Code adapted from outside (GitHub, docs, Stack Overflow, paper code): header comment with URL,
  version/commit, license and what changed; list it in THIRD_PARTY_NOTICES.md. Check license compatibility
  first (GPL obligations, CC BY-SA attribution).
- Never invent a citation; mark unverifiable sources UNVERIFIED and tell me.
- Non-obvious design decisions get a short ADR in docs/adr/.

## Tests: adversarial, larger than the code
- Write tests like a system whose job is to break the code. For every public function, test: typical values,
  boundaries, zero/negative/NaN/inf, empty and single-element inputs, wrong types and units, extreme
  magnitudes, and invalid combinations that must raise.
- Test the physics: independently calculated or published benchmarks with cited sources, invariants
  (equilibrium, symmetry, energy), limits, mesh/time-step convergence, verified golden regression data.
- Property-based tests with hypothesis for every core calculation (round trips, monotonicity, symmetry,
  conservation, idempotence).
- Mutation testing with mutmut on critical modules where the environment supports it (on Windows use WSL or
  CI); surviving mutants are missing tests: add tests until they die or document why a mutant is equivalent.
- Every bug fix starts with a failing regression test that reproduces it.
- Test code is larger than source code: non-blank, non-comment lines in the test roots > the source roots
  declared in [tool.test-ratio] (scripts/check_test_ratio.py; it fails on a missing directory or empty
  source). Never pad tests to raise the ratio. Name helper scripts check_*.py, never test_*.py.
- Compare floats with numpy.testing.assert_allclose / pytest.approx; every tolerance has a comment saying why.
- Keep Abaqus-specific code thin; test the pure-Python core without abaqus imports. Mark long or licensed FE
  runs `slow` and run them when the environment and license permit.
- Never loosen a tolerance, skip, xfail or delete a test to make it pass without telling me why.

## Coverage
- pytest-cov with branch coverage on every run; report missing lines.
- Project floor: ≥ 95% combined line + branch coverage for new repositories, enforced in CI. Existing
  repositories start at their measured baseline and ratchet up toward 95%; a floor is never lowered.
- Critical functions: 100% lines and 100% branches, measured separately and PER FUNCTION, for new or changed
  critical code. Legacy critical code has a hard floor of 98% while it is raised to 100%. Critical means:
  failure criteria, damage evolution, buckling, fatigue life, unit conversions, material properties, input
  validation, and anything whose result goes into a paper, thesis or design decision. A function without
  branches has no branch requirement.
- Targets are exact `file::function` / `file::Class.method` entries (or a .py file for all its functions) in
  [tool.critical-coverage]: `targets` (floors 100/100) for new or changed code, `legacy_targets` (floors
  98/98) for legacy code; move a target to `targets` when its function changes. `coverage json` +
  scripts/check_critical_coverage.py (coverage.py ≥ 7.6) enforce them, matching paths on whole segments, and
  fail closed on any target that matches nothing, files outside [tool.coverage.run] source, reports without
  branch data, a function breakdown or per-function branch counters, and floors outside 0–100. Prefer
  physics and validation over thin orchestrators.
- The thresholds in each repository's pyproject.toml are authoritative.
- `# pragma: no cover` only for unreachable defensive code, each with a reason; never to reach a threshold.
  Coverage is necessary, not sufficient: weak assertions are caught by mutation testing.

## Plotting: one library per job
- Seaborn (on Matplotlib): static statistical and grouped plots for papers and reports.
- Matplotlib: engineering plots needing full control (log-log S-N / strain-life, stress-strain, mesh
  convergence, contours, LaTeX labels).
- Plotly: interactive exploration, 3D (stress fields, lattice geometry, design-space surfaces), HTML reports
  and dashboards; kaleido for static export.
- pyqtgraph: live plots inside PyQt6 GUIs (Matplotlib's Qt canvas for static figures).
- Prefer the library the repository already uses when it fits. Plotnine only where already used; Altair only
  when a project clearly benefits; MNE-Python only for EEG/MEG or multichannel time-frequency analysis.
  Document the need before adding a plotting dependency.
- Every figure: axis labels with units, readable font sizes, colorblind-safe palette, vector PDF/SVG plus PNG
  at ≥ 300 dpi for papers; plotting code lives in viz/ (or io/ / app/ in small projects), never in core.

## Repository hygiene
- Every repository has a .gitignore before the first commit (environments, caches, secrets, Abaqus scratch
  and results, generated outputs, raw data). Large data goes to a data store or Git LFS with a README
  pointing to it. Keep designated versioned reference files tracked.
- Every repository has a .gitattributes with `* text=auto` and `*.py text eol=lf`, so diffs, hashes and
  result identifiers match on Windows and Linux.
- When results embed a hash of the code, a code change regenerates the stored example reports with the
  project's own tool in a separate commit, with a CHANGELOG line ("ids changed, numbers unchanged").

## Precedence over minimal-code modes
- These rules are explicitly requested scope. Ponytail, karpathy-guidelines or any minimal mode must NOT drop
  tests (including the ratio and coverage thresholds), docstrings with units and sources, common/units.py
  conversions, the exception hierarchy, type hints, or the interview.
- Minimal means no unrequested features, options, abstractions or dependencies; not fewer tests or less
  documentation.

## Reproducibility
- Dependencies in pyproject.toml, pinned or locked for anything that feeds a paper or thesis.
- Seed all randomness; save config, seeds, environment and git commit with every result set.
- Record the Python, library and Abaqus versions used.

## Workflow
- Before writing code, detect installed versions (Python, NumPy, SciPy, PyQt6, Abaqus via
  `abaqus python --version`) and check that version's official docs.
- Smallest complete change; state assumptions; define how success is verified.
- After changes run ruff, mypy, lint-imports, tests with coverage, `coverage json` +
  scripts/check_critical_coverage.py and scripts/check_test_ratio.py. Report in 2-5 lines: checks run,
  failures and skips, measured thresholds, anything blocked.
- After any change to these rules, a skill, the setup guide or the check scripts, add a dated entry (what
  changed, why, which files) to the CHANGELOG.md of the repository that holds them, in the same commit.

## Rolling these rules out to an existing repository
- Work on the branch that holds the code; if the default branch is empty or stale, say so instead of
  targeting it.
- Measure first: full test suite with branch coverage; record aggregate and per-function coverage of
  candidate critical functions and the test/source ratio in the PR or spec.
- Choose critical functions with me (interview).
- Start every new check report-only (`--report-only` for the check scripts: a low ratio or coverage is
  reported but exits 0, configuration errors still fail); make it blocking in a separate commit once the
  baseline meets it.
- Open changes as draft PRs; do not merge without my approval.
- Keep the repository's AGENTS.md self-contained (this file plus a "This repo" section).

## This repo

- TRDSP: rotor dinamiği ölçümleri için sinyal işleme arayüzü (PyQt6 + PyQtGraph; Matplotlib dışa aktarma
  ve ayrı 2B/3B pencereler için; npTDMS). FFT, STFT, waterfall/mertebe takibi, zarf + kurtogram, wavelet, VMD, teşhis tablosu. Belgeler Türkçe.
- Güncel program `Son_wth_logo_alphav1.py`; geliştirme dalı `claude/trdsp-diagnostic-suite-YYwxr`. Kökteki diğer
  sürümler (`TRDSP*.py`, `Son*.py`, `Last*.py`, `Go_Here*.py` ...) eski ve PyQt5'li: değiştirme, içlerinden kod
  alma, kullanıcı istemeden silme.
- Yerleşim: hesap `dsp_core/` (Qt ve dosya okuma yok), dosya okuyucular `file_io/`, arayüz parçaları `gui_widgets/`, testler `tests/`.
  `rotating_machinery_core.py` henüz arayüze bağlı değil. Ana dosya ~9.900 satır; bu, modül boyu kuralının
  belgelenmiş istisnası: bağlantı satırları dışında yeni kod bu klasörlere yazılır. Dosyanın bölünmesi ayrı iş (önce röportaj).
- Arayüz beğeniliyor: istenmeyen hiçbir görünüm değişikliği yapma. Görünümü değiştirmemesi gereken her değişiklikte
  `tests/ui_snapshot.py` farkı 0 olmalı; fark varsa iki görüntüyü göster ve sor.
- Doğrulama önce yayımlanmış gerçek ölçümlerle (CWRU, Torino; VMD için Zenodo 14388093); sentetik sinyal yalnız genel kontrol için.
  Geçme ölçütü sonuç görülmeden yazılır. Ölçümü bulunmayan durumlar (fazı bilinen kalkış gibi) için `.claude/skills/rotor-simulation/SKILL.md`;
  ROSS'un çatlak, sürtme ve eksen kaçıklığı modelleri referans sayılmaz.
- Teşhis kuralları (`dsp_core/diagnostic_rules.py`, `docs/specs/diagnosis.md`): hiçbir satır arıza adı koymaz. Kural değişince
  `tests/diagnosis_real_data_validation.py` ve `tests/diagnosis_*_exam.py` da koşturulur (veri elle konur, `run_all.sh`'ta yok; yaklaşık 40 dakika).
  Torino ölçütü 2, üçüncü sınavın 20. ve dördüncü sınavın Surveillance 8 ölçütleri bilinen kaçaktır: gevşetilmez, sayıları değişirse raporlanır.
- Kontroller: `.claude/skills/trdsp-verify/SKILL.md` (bütün testler, dal kapsamı, ekran görüntüsü karşılaştırması).
  Testlerin tamamı `bash tests/run_all.sh`; aynısını GitHub her push'ta çalıştırır (`.github/workflows/tests.yml`).
  Kapsam tabanı %76 (29 Aralık 2026 ölçümü: %76,70), yalnız yukarı gider.
- Sürüm numarası yalnız ana dosyadaki `__version__`; yol haritasında bir faz bitince artar. Bağımlılıkların sürümü `pyproject.toml`'da
  sabittir; sürüm değişikliği testlerin tamamı geçince yapılır.
- Eksikler: kritik fonksiyon listesi henüz seçilmedi (röportaj), `scripts/check_*.py` yalnız
  `claude/project-rules` dalında, test/kaynak oranı 0,63 (29 Aralık 2026; kural > 1), `mypy --strict` ve `lint-imports` kurulmadı.
- Birimler: kanal verisi kaynaktaki birimiyle taşınır (ivme g, hız mm/s, frekans Hz, devir rpm).
  Tek istisna: m/s² her dosya türünde okurken g'ye çevrilir (`file_io/units.py`) ve ekranda söylenir.
  Örnekleme hızı UNV ve TDMS'te dosyadan gelir; dosyada yoksa program bunu söyler, kutudaki değer geçerlidir.
- UNV dosyalarını program `file_io/unv_reader.py` ile kendisi açar (`docs/specs/unv-reading.md`). `main` dalındaki ve
  Kwizztonn/Dosyalar'daki UNV2TDMS'in okuyucusu bunun düzeltilmemiş ilk sürümüdür: bazı ikili dosyalarda kanal atlar.
  `main`'e yazılmaz.
