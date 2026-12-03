# SocraCode Design Decisions Log

This document records architectural, algorithmic, and design decisions made throughout the project.
Format: `YYYY-MM-DD | Decision | Reason`

- 2026-10-25 | Pluggable runner architecture with local subprocess runner and Docker runner | Local Windows host does not have Docker in PATH; a clean `BaseRunner` abstraction allows immediate local development while preserving containerized sandbox deployment.
- 2026-10-25 | Dedicated Python virtual environment in `backend/.venv` | Isolates backend dependencies (`fastapi`, `uvicorn`, `pydantic`, `pytest`, `httpx`) from system Python.
- 2026-10-25 | Strict 5-second execution timeout and process tree termination | Protects runner against infinite loops and fork/runaway execution without hanging the server.
- 2026-10-25 | Pure CSS custom properties for theming (light/dark/system) | Adheres strictly to Section 9.2 design tokens without ad-hoc utility classes or unapproved UI frameworks.
- 2026-10-25 | Monaco Editor with lazy-loading and dynamic theme binding | Provides industry-standard code editing experience matching VS Code, syncing with the SocraCode design tokens.
- 2026-10-25 | Standardized 8 canonical bug categories in `backend/app/categories.py` | Guarantees consistency between backend diagnosis, hint templates, and dashboard concept tracking across all supported languages.
- 2026-10-25 | Synthetic AST and regex bug injection over clean algorithm seed corpus | Fulfills non-negotiable constraint of zero pre-trained weights by establishing a self-sufficient training pipeline.
- 2026-10-26 | Backend Level Gate with SQLite attempt tracking | Enforces non-negotiable constraint 4: clients cannot jump levels, and attempts are persisted with sequential unlocking.
- 2026-10-26 | Hybrid syntax parsing using ast.parse and regex traceback extraction | Provides exact line and column numbers for syntax errors while robustly extracting deepest user frame for runtime exceptions.
- 2026-10-26 | PyTorch Neural Network trained from scratch for bug classification | Adheres strictly to Non-negotiable Constraint 2 (zero pre-trained weights/APIs); trained on 2,400 synthetic AST/token samples extracted from clean seed algorithms.
- 2026-10-26 | TF-IDF Cosine Similarity Retriever for Level 4 parallel worked examples | Retrieves contextually parallel bug examples from an offline categorized catalog without requiring external embedding models or APIs.
- 2026-10-26 | Rule-verified AST code fix synthesis for Level 5 | Adheres to Non-negotiable Constraint 5: Level 5 only synthesizes code when 100% deterministically verified via AST reparsing; otherwise stops cleanly at Level 4 with guidance.
- 2026-10-26 | Client confirmation modal for Level 5 solution reveal | Fulfills Master Prompt Section 9.4 pedagogical requirement: warns students before showing full solutions to encourage problem-solving perseverance ("Keep Trying" vs "Show Solution").
- 2026-10-26 | Unified Multi-Language Error Parsing and Rule Engines for Python, Java, and C++ | Decouples language diagnostics across javac/JVM and GCC/Clang compilers while mapping to the 8 canonical categories.
- 2026-10-26 | Language-isolated Level 4 TF-IDF Example Retrieval | Ensures Java students receive Java worked examples and C++ students receive C++ worked examples, preserving language-specific idioms.
- 2026-10-26 | Multi-language synthetic dataset and offline PyTorch training across 3 languages | Injects controlled syntactic and semantic bugs into clean Java and C++ seeds alongside Python to train robust multi-language classification.
- 2026-10-26 | Interactive segmented language switcher with synchronized Monaco language mode | Seamlessly transitions the web workspace, challenge presets, and editor grammars between Python, Java, and C++ without page reloads.
- 2026-12-02 | Stdlib scrypt password hashing and HMAC-SHA256 HttpOnly session tokens | Satisfies Section 8 security requirements and Constraint 9 (zero new dependencies) using memory-hard scrypt and constant-time HMAC verification.
- 2026-12-02 | Pure-Python TF-IDF and lazy ML import fallback via SOCRA_DISABLE_ML | Preserves offline deterministic hint retrieval and instant test/startup paths when heavy native ML runtimes are disabled or unavailable.
- 2026-12-02 | Server-only assignment reference solutions and explicit instructor drill-down | Enforces Constraint 6 and Section 9.4: assignment endpoints omit reference_solution and class dashboards omit student source code until explicit View attempt action.
- 2026-12-02 | Accessible token-based SVG/CSS charts with mandatory Table View toggles | Implements Section 9.4 and 9.6 dashboard visualizations without adding third-party chart dependencies, with light/dark theme parity.
- 2026-12-03 | Compiler-verified multi-language Level 5 fix synthesis and rule context forwarding | Forwards rule engine context (such as typo suggestions) through LevelGate into RuleBasedFixer, expands deterministic rules for Python/Java/C++ (including unambiguous C++ stream gaps, bounds, missing returns, and assignment-in-condition), and verifies fixes via AST or compiler check without guessing.
- 2026-12-03 | Zero-runtime-dependency VS Code extension with local execution and SecretStorage auth | Executes student Python/Java/C++ programs locally with a 5s timeout (Constraint 7), uses Node built-in fetch and SecretStorage for Bearer auth, transmits only code and error text with source='extension' (Section 8), and inherits VS Code theme tokens via --vscode-* CSS variables (Section 9.3).
