# Changelog

All notable changes to SocraCode will be documented in this file.
The format is based on Keep a Changelog.

## [Unreleased] - Ready to go live - 2026-12-23

### Added
- Hosting on one Ubuntu server: `docker-compose.yml`, `deploy/setup.sh` and the guide `docs/go-live.md`.
- `npm run release` in `extension/` builds the package for the VS Code Marketplace.
- `ml/scripts/evaluate.py` tests the complete tutor with 36 new hand-written programs and writes `docs/evaluation.md`.
- `docs/hci-evaluation.md`: plan, questionnaire and empty result tables for the user study.
- `docs/user-study/`: the four test programs for the user study, with task cards, order and answers.
- `python -m app.admin`: backup and new password for someone who forgot it.
- `/health` tells whether the trained model is loaded.
- The website shows how to get the VS Code extension.
- Hints recognise a counter that starts at 0 and never goes up (Python, Java and C++). Level 5 now adds the counting instead of a check for zero.
- Seven more mistakes get their own hints: a calculated value that is not kept, an unused function answer, a list that is never filled, a largest/smallest search that starts at 0, a `;` that ends a loop or `if` too early (Java, C++), a missing `break` (Java, C++) and a loop step that only runs inside an `if`.
- After level 5, a student whose program has more mistakes can ask for the whole program corrected (`POST /attempts/{id}/whole-program`).
- After a run without errors, the website asks whether the result is right. "No, get help" starts the expected output from what was printed.
- `ages.get(...)` that finds nothing is explained with the key and the dictionary.
- Hints for wrong results say how the result differs, and (Python) how often the line ran and which values it read.
- `ml/scripts/train_certainty.py` trains a model that tells real corrections from lucky ones; `ml/scripts/check_fixes.py` tests it with 28 new programs.
- 61 more training programs for the repair ranker.

### Changed
- Level 5 corrects only the mistake the hints were about. The next mistake gets its own hints from level 1.
- A change that prints the expected output is only shown when it is probably no coincidence. Otherwise level 5 says that no solution is proven.
- The public site brings its own copy of the code editor and has a Content-Security-Policy.
- The public site loads faster: the editor's files are announced early, compressed in advance and kept by the browser, and the server uses BBR.

### Removed
- The first dataset generator (`generate_bugs.py`), its 12 programs and its dataset. Training has not used them since the models learn from real errors.

### Fixed
- Programs with a menu: when the program starts again after a syntax error, the page says at once that the mistake is corrected. While a program waits for an answer, the hint ladder says so instead of showing a button that does nothing.
- `students.remove(name)` inside a loop over records is corrected to remove the whole record. Before, the fix only hid the error.
- Long programs with several wrong results no longer keep the student waiting: a 155-line program took 101 seconds to analyse and now takes about 4.
- Correcting one of several wrong results starts new hints. Before, the hints of the corrected mistake could stay.
- For long output, the hint shows the lines that differ instead of the first three.
- The website stops waiting for the server after 60 seconds and says so.
- Level 5 no longer lets a loop variable change by 1 when the program does not show that step. It then says what is missing.
- Text without its last quote mark is closed before the value that follows it (`"Hello + name)`), with the space in between.
- The same kind of mistake on another line counts as a new mistake, so it gets its own hints.
- Python programs from the extension with several syntax errors get a level 5 solution.
- On Linux, programs in the sandbox could not open their own file.
- Many programs at once can no longer use up the server's memory (`SOCRA_MAX_PROGRAMS`).

## [Unreleased] - Instant instructor sign-up - 2026-12-23

### Changed
- Instructors register without a code or approval. `SOCRA_INSTRUCTOR_CODE` is optional.
- Before joining a class, students see its instructor and what that person will see. On the website and in VS Code.

### Added
- Students can leave a class.

### Security
- Trying out class codes is limited.

## [Unreleased] - Complete VS Code extension - 2026-12-23

### Added
- Extension: open assignments and join a class, programs that ask for input, wrong results (with the correct output or a contradicting label), the hinted line marked in the code, "Use this code in my file", the instructor's solution at level 5.
- Extension: installable package (`npm run package`), a guide, and an end-to-end test in a real VS Code (`npm run test:vscode`).

### Changed
- Extension: programs run in the folder of their file, so they find the files next to it.
- Extension: with the correct output or the input you typed, these are sent too when you ask for help. The privacy texts say so.

### Fixed
- Extension: a slow compiler is no longer taken for an endless loop, and typed text is kept when the panel changes.
- Extension: folder names are removed from error text before it is sent.
- A calculation inside the print line, such as `print("Addition =", a - b)`, is now compared with its label.
- A program that already works can no longer get hints through an earlier attempt.

## [Unreleased] - Settings and complete instructor pages - 2026-12-23

### Added
- Settings page: theme, editor text size, changeable keyboard shortcuts (with a check for keys that are already used), privacy statement, delete my history, delete my account.
- Instructors can edit and delete assignments, open a page per student, and see the time to fix per student, attempt and assignment, also in the CSV file.

### Changed
- A new hint limit also counts for students who are already working on the assignment.
- Shortcuts work in the whole practice page. Tooltips, the tour and the guide show the chosen keys.
- On small screens the theme is chosen in the settings.

### Security
- Names in the CSV file cannot become spreadsheet formulas.

## [Unreleased] - More mistakes, wrong results in all languages, retrained models - 2026-12-23

### Added
- Exact hints and repairs for more mistakes: missing `self`, values not stored on the object, changing a tuple or text, removing items during a loop, unpacking, missing files, recursion without an end, non-static methods, constants, null and more.
- Wrong results in Java and C++, using the expected output. For Python, also programs with two mistakes.
- The full solution corrects calculations that contradict the program's own labels, such as `print("Addition =", a - b)`.

- Programs that ask for input run like in a terminal: the question appears in the Output tab, the student types the answer there, and the program continues. With Stop and "No more input".
- Hints for programs that run without an error but whose calculation contradicts its own label.

### Security
- Programs run in the Docker sandbox by default. Without Docker they do not run at all.
- Only members of a class can get hints for its assignments.
- Instructor accounts need `SOCRA_INSTRUCTOR_CODE`.
- Wrong passwords are limited (8 in 15 minutes), and so are new accounts. Invented `X-Forwarded-For` addresses no longer avoid any limit.
- No built-in signing key: a random one is made, and production needs its own. Everybody has to sign in again once.
- The website no longer keeps the session where scripts can read it.
- Typed input reaches sandboxed programs unchanged on Windows servers.

### Changed
- C++ runs in the Docker sandbox by itself when Windows blocks compiled programs and the sandbox is available.
- Short Python programs are recognised when another language is selected.
- Errors outside the catalogue get a neutral hint instead of a misleading one.
- Classifier and repair ranker retrained on 122 programs in three languages and measured on unseen programs. The earlier 100% score was wrong and is gone (see `docs/datasets.md`).
- A full solution says that only the given input was tested.

### Fixed
- Line numbers were doubled for programs with Windows line endings (line 34 was reported as line 67).

## [Unreleased] - Logo and clean-up - 2026-12-22

### Added
- Logo: an S made of the code brackets `<` and `>`, in the header, footer, browser tab and VS Code sidebar.

### Changed
- New colour scheme for both themes: navy header, footer and output console, green Run button, and a colour for each hint level. Code inside hints is shown as code.
- Redesigned code area: separate rounded panels, Run in the toolbar, a status bar, a helpful empty editor, matching editor colours, and program input beside expected output.
- Both dashboards use the shared design system instead of inline styles. The web API client uses one request helper.
- An ended session is now noticed on every signed-in request.
- `requirements.txt` is UTF-8, and `pyproject.toml` lists the machine learning packages the backend needs.

### Removed
- Unused starter files and styles, the old ladder preview, unused imports and functions.
- `docker-compose.yml`, which referred to Dockerfiles that do not exist. The code sandbox (`sandbox/Dockerfile`) is not affected.

## [Unreleased] - Sign-in for hints and new interface - 2026-12-22

### Changed
- Hints, attempts and progress need an account, in the web app and the extension. Writing and running code does not. Students can only reach their own attempts.
- New practice screen: the hint ladder has its own full-height column next to the code, can be expanded or resized by dragging, and remembers its width. The output sits below the code. After signing in, help continues with the last failed run.
- The practice page scrolls. Below the workspace: example programs with one mistake each, common questions and keyboard shortcuts. "Practise this" in My progress opens a matching example.
- Editor: save a copy, copy the code, change the text size. Output: copy and clear. Each locked hint level says what it will give.
- Plain wording, larger text and buttons, one accent colour, undo for replaced code, a draft per language, and accessible dialogs, tabs and forms.

### Fixed
- `Ctrl + Enter` in the editor used the first version of the code instead of the current one.
- Skipping the reflection now still records the bug as fixed.
- A failed hint request now shows a message.

### Removed
- Anonymous hint sessions (`user_id` and `guest_id` parameters). Old anonymous attempts stay in the database but belong to no account.

## [Unreleased] - Hints from the student's current code - 2026-12-22

### Added
- `backend/app/diagnosis/`: finds the exact mistake (70 kinds) and builds levels 1-5 from the student's own names, lines and values.
- Level 4 shows a similar program with the mistake and corrected. Level 5 shows the full corrected program and how it was checked, or says that no certain fix exists.
- Hints for Python programs that run but print the wrong result, using the optional expected output.
- `POST /attempts/{id}/code`, used by the web app and extension, so hints follow edits without losing the hint level.
- Repair ranker trained from scratch (`ml/scripts/train_ranker.py`), measured on unseen programs.

### Changed
- `attempts` table: new `stdin` and `expected_output` columns, added to existing databases on start.
- Problems that are not the student's mistake (no input given, blocked or missing compiler, server down) no longer start the hint ladder.

## [Step 6] - Weeks 12-13: VS Code Extension Thin Client - 2026-12-03

### Added
- Code-aware hint context analyzer (`backend/app/hints/context_analyzer.py`, `level_gate.py`, `backend/tests/test_context_analyzer.py`) deriving exact sub-bug types (`missing_semicolon`, `stream_gap`, `missing_colon`, `unmatched_brace`, `unmatched_paren`, `typo_variable`, `off_by_one_loop`, `assignment_in_condition`, etc.), statement roles (`output statement`, `input stream statement`, `loop header`, etc.), and previous-line focus adjustment across L1–L4, plus streamlined L5 UI (`HintLadderPanel.tsx`) focusing on the automated verified fix unless an instructor reference solution is attached.
- Enriched multi-language Hint Ladder (`backend/app/hints/templates.py`, `templates_java.py`, `templates_cpp.py`, `level_gate.py`, `web/src/types/runner.ts`, `web/src/features/ladder/HintLadderPanel.tsx`): added structured self-check questions, common causes, detected error signal (L2), exact column hints (L3), comparison checklist (L4), manual debugging checklist fallback (L5), and dual Level 5 sections showing **Option 1: Automated Verified Fix** alongside **Option 2: Teacher Provided Solution** (only when an assignment allows Level 5).
- Tree-sitter AST syntax error parsing for Java and C++ (`backend/app/parser/treesitter_helper.py`, `java_parser.py`, `cpp_parser.py`, `backend/tests/test_parser_treesitter.py`) providing line/column localization when compiler diagnostics are missing or generic, and updated `backend/pyproject.toml` + pinned `backend/requirements.txt`.
- Web automated UI test suite (`web/vitest.config.ts`, `web/tests/hintLadder.test.tsx`, `web/tests/outputConsole.test.tsx`, `web/tests/apiClient.test.ts`) using Vitest, React Testing Library, and jsdom (`7/7` passing).
- SonarQube security fixes (`extension/media/webview.js`, `extension/src/localRunner.ts`, `web/src/lib/api.ts`, `backend/requirements.txt`): replaced `.innerHTML` with safe DOM creation, added `window` message origin verification, added strict `safePathSegment` + origin-validated `buildApiUrl` + `crypto.getRandomValues`, resolved `taskkill.exe` via fixed `System32` path, and generated pinned `backend/requirements.txt`; removed unused `.qodo/` folder from root.
- API rate limiting (`backend/app/api/rate_limit.py`, `routes_run.py`, `routes_attempts.py`, `backend/tests/test_rate_limit.py`) enforcing sliding-window limits on `POST /runs` (`30/min`) and `POST /attempts/{id}/hint` (`60/min`) with HTTP `429` and `Retry-After` headers.
- Hardened `DockerRunner` timeout container removal (`docker rm -f` timeout guard) and eliminated all 9 `oxlint` warnings across `web/src/` (`0 errors, 0 warnings`).
- Professional high-contrast UI & HCI pass (`web/src/index.css`, `web/src/components/Header.tsx`, `web/src/App.tsx`): removed neon gradients, enabled vertical scrolling with a sticky header and a 3-card below-the-fold workspace section (Diagnostic Focus, Session Practice Log, Shortcuts & Sandbox), and removed all hardcoded Python/Java/C++ buggy presets in favor of a clean editor + Open File uploader.
- Multi-language Docker sandbox (`sandbox/Dockerfile`, `backend/app/runner/docker_runner.py`, `backend/app/runner/__init__.py`, `backend/tests/test_runner_docker.py`) supporting Python, Java, and C++ under unprivileged `sandbox_user` with `--network=none`, `--read-only`, `--cap-drop=ALL`, `--memory=256m`, `--pids-limit=64`, and timeout container termination (`RUNNER_TYPE=docker`).
- Balanced 8-category multi-language bug injection (`ml/scripts/generate_bugs.py`, `ml/data/raw/binary_search.*`), 24-case held-out evaluation set (`ml/data/heldout/heldout_cases.json`), retrained scratch PyTorch NN + Random Forest baseline (`100%` synthetic & held-out accuracy in `ml/data/generated/model_metrics.json`), ML fallback routing in `backend/app/api/routes_attempts.py`, and Constraint 8 low-confidence generic Level 1 nudge in `backend/app/hints/level_gate.py`.
- VS Code extension scaffold (`extension/package.json`, `extension/tsconfig.json`, `extension/media/socracode-icon.svg`) registering the SocraCode Activity Bar sidebar (`socracode.hintView`), commands (`Help me`, `Get next hint`, `Sign in`, `Sign out`), `Ctrl/Cmd+Shift+H` shortcut, toolchain path settings, and explicit privacy notice (Section 8).
- Local execution runner (`extension/src/localRunner.ts`) running Python, Java (`javac` + `java`), and C++ (`g++`) on the student's machine with 5-second timeout enforcement and bounded output (Constraint 7).
- Thin API client (`extension/src/apiClient.ts`) and strict privacy payload builder (`extension/src/privacy.ts`) calling `POST /attempts` (`source="extension"`), sequential `/hint`, `/resolve`, `/hints/{id}/feedback`, and `/auth/login` with Bearer tokens stored via `vscode.SecretStorage`.
- Sidebar Webview Provider (`extension/src/sidebarProvider.ts`, `extension/media/webview.css`, `extension/media/webview.js`) inheriting Light/Dark/High Contrast themes via VS Code CSS variables, enforcing Level 5 confirmation (`Keep trying` default focus), `aria-live="polite"` updates, thumbs-up/down feedback, line navigation once Level 3 is unlocked, and reflection capture on resolution.
- Strict TypeScript unit test suite (`extension/test/apiClient.test.ts`, `extension/test/localRunner.test.ts`, `extension/test/privacy.test.ts`) using `node:test`, plus backend `source="extension"` integration test (`backend/tests/test_attempts_api.py`).

## [Step 5] - Weeks 10-11: Student Dashboard, Instructor Views & Free Practice Complete - 2026-12-02

### Added
- Level 5 deterministic fix synthesis upgrades (`backend/app/rules/fixer.py`, `backend/app/hints/level_gate.py`): forwarded rule engine `suggested_name` context into Level 5, added Python/Java/C++ index-bounds, missing-return, assignment-in-condition, and unambiguous C++ chained stream-gap fixes, and enforced compiler/AST validation before revealing Level 5 code.
- Authentication & session security (`backend/app/auth/security.py`, `backend/app/api/routes_auth.py`): `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /me` using stdlib `scrypt` password hashing and signed HttpOnly cookie + Bearer session tokens.
- Expanded SQLite schema (`backend/app/db/database.py`, `backend/app/db/repository.py`) with `users`, `classes`, `enrollments`, `assignments`, and `concept_stats`.
- Student model tracker (`backend/app/student_model/tracker.py`) and `GET /me/progress` (`backend/app/api/routes_progress.py`) computing weekly resolution figures, week-over-week deltas, ranked "Concepts to practise", and attempt history (supporting both signed-in and anonymous free-practice users).
- Instructor & Class endpoints (`backend/app/api/routes_classes.py`, `backend/app/api/routes_assignments.py`): class creation with join codes, student enrollment, server-only assignment reference solutions (Constraint 6), class concept heatmaps, explicit source-code drill-down (`GET /classes/{id}/attempts/{attempt_id}`), and CSV export (`GET /classes/{id}/export`).
- Student Dashboard UI (`web/src/features/dashboard/StudentDashboard.tsx`) with summary cards, Chart/Table view toggle, "Practise this" quick launch, class joining, and assignment launcher.
- Instructor Dashboard UI (`web/src/features/instructor/InstructorDashboard.tsx`) with assignment creator, hidden reference solution field, sortable/filterable student table, explicit "View attempt" modal, and CSV export.
- Auth Modal (`web/src/features/auth/AuthModal.tsx`), 3-step skippable Onboarding Tour (`web/src/features/auth/OnboardingTour.tsx`), Stdin input tab (`web/src/features/output/OutputConsole.tsx`), responsive grid stacking (< 900px), and WCAG 2.2 AA skip-to-content link.
- Static C++ diagnostic fallback in `local_runner.py` when `g++`/`clang++` is absent on host machines, plus lazy ML fallback (`SOCRA_DISABLE_ML`).

## [Step 4] - Weeks 8-9: Java and C++ Multi-Language Support - 2026-10-26

### Added
- Multi-language code execution in runner (`backend/app/runner/local_runner.py` and `backend/app/api/routes_run.py`) supporting Python, Java, and C++.
- Unified error parser dispatch (`backend/app/parser/__init__.py`) routing to `JavaErrorParser` (javac compiler errors & JVM stack traces) and `CppErrorParser` (GCC/Clang diagnostics & runtime faults).
- Java and C++ expert rule engines (`backend/app/rules/java_rules.py` and `backend/app/rules/cpp_rules.py`) mapping failure diagnostics to all 8 canonical bug categories.
- Canonical hint templates for Java (`backend/app/hints/templates_java.py`) and C++ (`backend/app/hints/templates_cpp.py`) with zero code leak verification for Levels 1–3.
- Language-aware hint template hydration and identifier extraction (`backend/app/hints/level_gate.py`).
- Multi-language Level 4 TF-IDF worked example retrieval (`backend/app/retrieval/tfidf_matcher.py` & `examples_library.py`) returning idiomatically correct parallel examples per language.
- Deterministic Level 5 fix synthesis for Java and C++ (`backend/app/rules/fixer.py`) with honest fallback for unverified bugs.
- Multi-language synthetic bug dataset and generation pipeline (`ml/data/raw/`, `ml/scripts/generate_bugs.py`, `ml/scripts/train.py`) training PyTorch neural network and Scikit-Learn baseline on multi-language corpus.
- Interactive multi-language switcher in frontend header (`web/src/components/Header.tsx`) with segmented buttons for Python, Java, and C++.
- Curated sample bug challenge presets for Python, Java, and C++ (`web/src/App.tsx`).
- Dynamic Monaco Editor syntax highlighting and tab label synchronization per language (`web/src/features/editor/CodeEditor.tsx`).
- 51 passing unit and integration tests across runner, parsers, rules, leak checks, retrieval, fixer, classifier, and attempts API.

## [Step 3] - Weeks 6-7: Full Ladder & Classifier - 2026-10-26

### Added
- Feature extraction pipeline (`backend/app/ml/features.py`) extracting token n-grams and AST syntax characteristics without pretrained embeddings.
- Scratch-trained PyTorch multi-layer perceptron neural network (`backend/app/ml/model.py`) for bug category classification.
- Baseline Scikit-learn Random Forest classifier with comparative metrics (`backend/app/ml/baseline.py`).
- Standalone offline training pipeline (`ml/scripts/train.py`) with held-out validation and metrics export (`ml/data/generated/model_metrics.json`).
- Production ML classifier inference service (`backend/app/ml/classifier.py`) with confidence threshold fallback to expert rule engine.
- Parallel worked examples catalog (`backend/app/retrieval/examples_library.py`) covering all 8 bug categories.
- Level 4 TF-IDF cosine similarity example retriever (`backend/app/retrieval/tfidf_matcher.py`) matching student buggy code to parallel worked problems.
- Level 5 deterministic rule-based fix synthesizer (`backend/app/rules/fixer.py`) with AST syntax validation, diff generation, and pedagogical explanations.
- Extended Level Gate (`backend/app/hints/level_gate.py`) supporting full 5-level ladder (Level 4: Worked Example; Level 5: Solution + Explanation).
- Frontend confirmation modal for Level 5 ("Show Full Solution? Keep Trying vs Show Solution") per Section 9.4.
- Frontend Level 4 code block display and Level 5 fix viewer with "Apply Fix to Editor" and copy actions.
- 31 backend unit and integration tests passing (`test_runner`, `test_api`, `test_parser`, `test_rules`, `test_hints`, `test_leak_check`, `test_attempts_api`, `test_retrieval`, `test_fixer`, `test_classifier`).
- End-to-end browser subagent verification of the complete 5-level ladder, fix application, execution, and reflection flow.

## [Step 2] - Weeks 3-5: Python Engine & Core Hints (Levels 1 to 3) - 2026-10-26

### Added
- Python error parser (`backend/app/parser/python_parser.py`) for syntax errors, tracebacks, and heuristic line localization.
- Expert rule engine (`backend/app/rules/python_rules.py`) detecting the 8 bug categories and generating pedagogical context.
- SQLite database schema and repository (`backend/app/db/`) for attempt sessions and hint event persistence.
- Socratic hint templates for Python Levels 1-3 (`backend/app/hints/templates.py`) strictly avoiding code fix leaks.
- Backend Level Gate (`backend/app/hints/level_gate.py`) enforcing sequential hint unlocking (1 -> 2 -> 3) and template hydration.
- REST API endpoints (`backend/app/api/routes_attempts.py`) for `/attempts`, `/attempts/{id}/hint`, `/attempts/{id}/resolve`, and `/hints/{id}/feedback`.
- Automated leak check tests verifying that Levels 1 to 3 contain zero code fixes or solution keywords.
- Interactive Hint Ladder UI panel (`web/src/features/ladder/HintLadderPanel.tsx`) with collapsible history, thumbs up/down feedback, and line highlight buttons.
- Monaco Editor line inspection and navigation integration for Level 3 Location hints.
- Reflection dialog prompted upon successful bug resolution.
- 23 unit and integration tests passing in backend pytest suite.

## [Step 1] - Weeks 1-2: Learn and Design (Scaffolding & Python Runner) - 2026-10-25

### Added
- Repository scaffold: `backend/`, `web/`, `docs/`, `ml/`, `sandbox/`.
- System architecture specification (`docs/architecture.md`).
- REST API contracts (`docs/api.md`) including `/health` and `/runs`.
- Dataset and bug category taxonomy documentation (`docs/datasets.md`).
- Backend FastAPI app with health and code execution endpoints.
- Pluggable code execution engine with local isolated subprocess runner (timeout enforcement, output capture).
- Python unit tests for runner and API endpoints using pytest.
- Web front-end scaffold using React + TypeScript + Vite.
- Custom CSS design system implementing all Section 9.2 design tokens with light/dark/system theme support.
- Monaco Editor integration for Python with auto theme synchronization.
- Output & terminal console with stdout/stderr segregation and run duration metrics.
- Keyboard shortcut `Ctrl/Cmd + Enter` to run code.
- Initial bug generator script prototype (`ml/scripts/generate_bugs.py`) for bug injection.
