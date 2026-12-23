# SocraCode: Architecture Specification

## 1. System Overview

SocraCode provides pedagogical debugging assistance without revealing immediate code solutions. The architecture decouples client interfaces from analysis engines via a single unified FastAPI backend.

```text
+-----------------------------+       +-------------------------------+
| React Web Portal (Monaco)   |       | VS Code Extension (Webview)   |
+-----------------------------+       +-------------------------------+
               \                             /
                \                           /
                 v                         v
       +---------------------------------------------+
       |           FastAPI Shared REST Backend       |
       |  (Auth, Runner, Parsers, Rules, Classifier) |
       +---------------------------------------------+
               /              |               \
              v               v                v
      +--------------+  +-----------+   +-------------------+
      | Code Sandbox |  | SQLite DB |   | Hint Ladder Engine|
      | (Runner)     |  |           |   | (Templates/Rules) |
      +--------------+  +-----------+   +-------------------+
```

---

## 2. Core Modules

Online, one server runs two containers: `web` (Caddy: HTTPS, the built website, and `/api` passed on) and `backend`. Every student program gets a third, short-lived container (`docs/go-live.md`).

### 2.1 Backend (`backend/app/`)
- `api/`: REST endpoints handling authentication, code execution (`/runs`), attempt lifecycle (`/attempts`), hint progression (`/attempts/{id}/hint`), and analytics.
- `runner/`: Execution environment enforcing strict execution timeouts, memory bounds, and output limits. Uses a pluggable interface (`CodeRunner`) with `DockerRunner` (the default) and `LocalSubprocessRunner` (only with `RUNNER_TYPE=local`, no isolation). `DockerRunner` uses (`socracode-sandbox:latest` with `--network=none`, `--read-only`, `--cap-drop=ALL`, `--memory=256m`, `--pids-limit=64`, and 5s timeout kill).
- `parser/`: Parses runtime tracebacks and compiler diagnostics into normalized error records (ErrorType, Message, LineNumber, ColumnNumber).
- `rules/`: Deterministic expert-system checks for common unambiguous mistakes (syntax, undefined variables, missing colons).
- `ml/`: Custom model inference (trained from scratch) predicting bug category and outputting confidence scores.
- `diagnosis/`: Finds the exact mistake in the student's current code and builds the hints from it.
  1. `python_detector.py` and `c_family_detector.py` combine the source, the error and (Python, web only) the real variable values from `tracing.py` into one `Diagnosis`: mistake, line, facts.
  2. For a Python program that runs but prints the wrong result, `candidates.py` lists small edits, our own network (`ranking.py`) orders them, and they are run to find one that prints the expected output.
  3. `writer.py` fills short sentences from `catalogue.py` with those facts for levels 1-3, picks a similar program from `examples.py` for level 4, and explains the corrected program for level 5.
  4. `engine.repair()` applies a fix, runs or compiles it and diagnoses again, up to 6 times. Level 5 says how the fix was checked, or says that no certain fix exists.
  If there is no clear evidence, the general templates in `hints/` are used. Code sent by the extension is never run on the server.
- `retrieval/`: TF-IDF similarity matcher over a curated catalog of worked examples for Level 4 hints.
- `hints/`: Hint templates, template hydration, and backend level-gate enforcer preventing clients from bypassing lower hint tiers.
- `student_model/`: Tracks struggle frequencies, hints used, and concept recency per user.
- `db/`: SQLite models and repositories for users, attempts, assignments, and hint interactions.

### 2.2 Web Portal (`web/`)
- React + TypeScript + Vite.
- Monaco Editor: Configured with Python syntax rules, line error markers, and theme synchronization.
- Hint Ladder Stepper: Displays the 5 progressive tiers (Nudge, Concept, Location, Example, Full Solution) with strict state gates (`done`, `current`, `locked`).
- Output Console: Real-time stdout, stderr, run time, and execution status.
- Design System: Custom CSS properties adhering to WCAG 2.2 AA contrast standards with Light, Dark, and System modes.

### 2.3 VS Code Extension (`extension/`)
- Strict TypeScript extension with zero runtime dependencies (`tsc` + `node:test`, built-in `fetch`, VS Code Extension Host API).
- Local Runner (`extension/src/localRunner.ts`): Executes Python, Java, and C++ locally on the student's machine with a 5-second timeout before submitting diagnostics (Constraint 7).
- Thin API Client (`extension/src/apiClient.ts`): Submits only `{ language, source: "extension", code, error_text, timed_out }` and optional Bearer token stored in `vscode.SecretStorage`.
- Theme-Inherited Hint Ladder Webview (`extension/src/sidebarProvider.ts`, `extension/media/webview.css`): Renders the 5-level ladder using `--vscode-*` CSS variables for automatic Light, Dark, and High Contrast parity, Level 5 deliberate confirmation (`Keep trying` default focus), `aria-live="polite"` announcements, feedback controls, and optional reflection on resolution.

---

## 3. Communication Contract

All communications between interfaces and the backend take place via JSON over HTTP.
- Web runs are processed via server-side sandboxing (`POST /runs`).
- Extension runs execute on the student's local toolchain, submitting only `{ code, error_text, language }` to `POST /attempts`, or to `POST /attempts/{id}/code` after an edit.
- Hint progression is managed via `POST /attempts/{id}/hint`, returning solely the template for the authorized level.
