# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

SocraCode is a Socratic debugging tutor for beginners in Python, Java and C++. One FastAPI backend serves two clients, a React web portal and a VS Code extension. Instead of fixing a program, it unlocks hints one at a time: 1 Nudge, 2 Concept, 3 Location, 4 Similar Example, 5 Full Solution.

## Non-negotiable rules

These come from the original project brief, including the changes the project owner approved later. If a request would break one, stop and say so.

- **No AI service and no pretrained weights.** Models are trained from scratch in `ml/`. They only classify or rank; hint text always comes from templates, never from a model.
- **The backend enforces the level gate.** Clients cannot choose or skip a level. Hints need an account; editing and running code do not.
- **Levels 1-3 never contain the correction.** They may name the student's own variables and values.
- **Never guess a fix.** Level 5 shows only a fix that was checked (and says how), or the instructor's reference solution. Otherwise it says that no certain fix exists.
- **Reference solutions stay on the server.** Assignment responses omit them, even for the instructor who is editing. The only exception is level 5 of an assignment whose `max_level_allowed` is 5.
- **Student code runs only in the Docker sandbox.** If Docker is unavailable, refuse to run; never fall back to the local runner. Code with `source="extension"` is never run on the server.
- **Low classifier confidence** gives a generic level 1 question instead of a guessed category.

Ask before adding a dependency, or changing the API contract, the data model or any rule above.

## Commands

Commands use Windows paths; the virtual environment is `backend/.venv`.

### Backend (run in `backend/`)

```powershell
docker build -t socracode-sandbox:latest ../sandbox      # once; needed to run student programs
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
.\.venv\Scripts\python.exe -m pytest tests/test_hints.py # one file
.\.venv\Scripts\python.exe -m pytest tests/test_diagnosis.py -k "never_contain"
.\.venv\Scripts\python.exe -m pytest                     # everything, almost 3 minutes
```

`$env:RUNNER_TYPE = "local"` runs programs without a sandbox, for your own code only. All settings are in `.env.example` and `app/config.py`; they are read from environment variables, and the backend does not load a `.env` file itself.

About tests:
- `tests/conftest.py` selects the local runner, so `javac`, `java` and `g++` are used from this computer. `test_runner_docker.py` is skipped without Docker and the sandbox image.
- Tests without their own database write to `backend/socracode.db`, the development database. Set `SOCRA_DB_PATH` to a temporary file to avoid that.
- To run the whole suite in about half the time, start groups in parallel, each with its own `SOCRA_DB_PATH` and `-p no:cacheprovider`. The two slow files are `test_diagnosis.py` and `test_diagnosis_examples.py`; give each its own group.

### Web (run in `web/`)

```powershell
npm run dev      # http://localhost:5173, expects the backend on port 8000 (VITE_API_BASE_URL)
npm run build    # type check and build
npm run lint     # oxlint
npm test
npx vitest run tests/hintLadder.test.tsx
```

### Extension (run in `extension/`)

```powershell
npm test                                                 # compiles, then runs node:test
npm run compile; node --test out/test/runCheck.test.js   # one file; tests run from out/
npm run test:vscode   # end to end in a real VS Code window; needs the backend's .venv and Docker
npm run package       # builds the .vsix
```

`npm run release -- <server/api> <publisher>` rewrites `package.json` and needs a live server.

### Models and evaluation (run from the repository root)

```powershell
backend\.venv\Scripts\python.exe ml\scripts\train_ranker.py   # first: train.py uses the ranker
backend\.venv\Scripts\python.exe ml\scripts\train.py          # --reuse-errors, --measure-only
backend\.venv\Scripts\python.exe ml\scripts\train_certainty.py  # after the ranker; about 7 minutes
backend\.venv\Scripts\python.exe ml\scripts\check_fixes.py   # are fixes for wrong results real or lucky?
backend\.venv\Scripts\python.exe ml\scripts\evaluate.py       # whole tutor; needs Docker; writes docs/evaluation.md
```

Training overwrites the files the server loads: `ranker.json`, `certainty.json`, and `model.pt` with `vectorizer.joblib`, all in `backend/app/ml/`. Keep a retrained model only if it scores better on unseen programs (adding `extra_programs.py` helped the ranker but made the classifier worse, so `model.pt` is still the older one). New programs go at the end of `PROGRAMS`, because `training_errors.json` refers to them by number. `ml/data/heldout/` is only for testing: never train on it. If a mistake found with `student_programs.json` leads to a change in the tutor, new test programs are needed for the next honest number.

## Architecture

### From a failing program to a hint

1. **Run.** The web calls `POST /runs`, or `/runs/live` for programs that ask for input (long polling, state in `runner/live.py`). The extension runs the program on the student's computer (`extension/src/localRunner.ts`).
2. **`POST /attempts`** (`api/routes_attempts.py`) sets the category, concept, line and confidence. Priority: exact diagnosis (`diagnosis/`), then a rule match with confidence of at least 0.85 (`rules/`), then the classifier (`ml/`), then low confidence. For open-ended diagnoses the classifier picks the topic.
3. **`POST /attempts/{id}/hint`** calls `LevelGate.unlock_next_hint` (`hints/level_gate.py`). It diagnoses the stored code again (cached), builds exactly the next level, and records it.
4. **`POST /attempts/{id}/code`** handles an edited program that still fails. The same mistake keeps its level; a different one, or the same kind on another line, starts a new attempt at level 0.

A stored `error_text` whose first line is `WrongOutput` or `WrongLabel` marks a program that ran cleanly but printed the wrong result. The rest is what it printed.

### Two hint paths

- **Exact (preferred), `backend/app/diagnosis/`.** `engine.diagnose()` returns a `Diagnosis` (mistake, line, facts) or `None`. `python_detector.py` also uses real variable values from `tracing.py`; Java and C++ use `c_family_detector.py`. `slips.py` finds mistakes that the code itself shows (a value never kept, a stray `;`, a list never filled) for both crashes and wrong output; those in `SURE` are reported even when they do not explain the whole result. For other wrong output, `candidates.py` and `c_family_candidates.py` list small edits, `ranking.py` orders them, and running them finds those that print the expected output. One match can be luck, so `certainty.py` (a small trained model) decides whether it is shown; if not, the diagnosis is `wrong_output` with the fact `unproven`. `writer.py` fills the templates in `catalogue.py`, `examples.py` supplies level 4, and `engine.repair()` fixes and rechecks for level 5. Level 5 uses `one_mistake=True`, so it never gives away the program's other mistakes; `POST /attempts/{id}/whole-program` corrects all of them, only after level 5.
- **General (fallback), `backend/app/hints/` with `retrieval/` and `rules/fixer.py`.** Used when there is no clear evidence, or when `reveals_fix()` finds the correction in a level 1-3 hint.

To add a mistake: an entry in `catalogue.py`, detection in the detector or candidate files, a fix in `repairs.py` where one is certain, and examples in `examples.py`. `test_diagnosis_examples.py` really runs every example: the wrong version must show its mistake and the right one must work. `categories.py` holds the 8 broad categories shared by the classifier, templates and dashboards.

### Constraints that span files

- **One server process.** Live programs and rate limits are kept in memory, so do not add uvicorn workers.
- **Database.** Plain SQLite without an ORM. The schema is `SCHEMA_SQL` in `db/database.py`; a new column on an existing table also needs the in-place `ALTER TABLE` in `init_db`. Queries belong in `db/repository.py`.
- **Sessions.** The web uses an HttpOnly cookie and never sees a token. Only requests with `X-SocraCode-Client: extension` get a Bearer token, which is kept in VS Code's SecretStorage.
- **Privacy.** If the extension sends anything new, update every privacy text too, including `socracode.privacyNotice` in `extension/package.json`. Folder names are removed from errors before sending (`extension/src/privacy.ts`).
- **Dependencies.** The extension has no runtime dependencies. The web uses plain CSS variables in `web/src/index.css`, with no UI or chart library.

### Production

`docker-compose.yml` runs `web` (Caddy: HTTPS, the built site, and `/api` passed on) and `backend`, which starts a sandbox container per program through the Docker socket. The site and the API share one address so that the session cookie works. The public build serves Monaco itself. Setup and updates are in `docs/go-live.md`.

## Working agreements

- Record changes in `CHANGELOG.md`. The API is documented by the running backend at `/docs`.
- The project owner must be able to explain every line in an oral exam: prefer clear code to clever code, and comment the reasoning in the level gate, sandbox, classifier and leak checks.
- UI work must work in light and dark mode and by keyboard, and meet WCAG 2.2 AA. Colours have fixed meanings and always come with text or an icon. Text uses sentence case, plain words and one name per action, says how to fix a problem, and never blames the student.
- "Constraint N" and "Section N" in code comments refer to the original brief. It and the old design documents are only in Git history: `git show 83b6eb3:SocraCode_Master_Prompt.md`, and the same for `DECISIONS.md`, `docs/api.md`, `docs/architecture.md`, `docs/datasets.md` and `docs/hci-evaluation.md`. In a conflict, the later entry in `DECISIONS.md` wins over the brief.
