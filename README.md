<img src="web/public/favicon.svg" alt="" width="64" height="64">

# SocraCode: Socratic AI Debugging Tutor

SocraCode is an educational AI tutor for beginner programmers learning **Python, Java, and C++**. Instead of handing over completed fixes, SocraCode delivers graded hints through a strict **five-level hint ladder**, guiding students to diagnose their own bugs and master programming concepts.

---

## Key Features

- **Five-Level Hint Ladder**:
  1. *Nudge*: A targeted guiding question to prompt code re-reading.
  2. *Concept*: Identifies the underlying computer science concept (e.g., off-by-one, variable scope).
  3. *Location*: Narrows down the bug to a specific line or code block.
  4. *Similar Example*: A worked, non-identical example illustrating the fix pattern.
  5. *Full Solution*: Unlocks only on deliberate confirmation with comprehensive reasoning (never guessed).
- **Backend-Enforced Level Gate**: Clients cannot skip levels; hints unlock sequentially.
- **Dual Client Support**: React web portal (with Monaco editor) and VS Code extension.
- **Two Operating Modes**:
  - *Instructor Mode*: Course assignments with hidden reference solutions and class struggle dashboards.
  - *Free-Practice Mode*: Independent coding with personal diagnostic history and concept tracking.
- **Zero External AI Services**: No LLM API calls; all diagnosis is performed by custom models, rule systems, and syntax parsers trained from scratch.
- **Accounts**: Writing and running code is open to everyone; hints and progress need an account.
- **Sandboxed Execution**: Isolated runner with strict CPU, memory, and execution timeouts.

---

## Repository Structure

```text
socraCode/
├── backend/          # FastAPI REST API, runner, parser, rules, and hint engine
│   ├── app/
│   └── tests/
├── web/              # React + TypeScript + Vite web portal
│   └── src/
├── extension/        # VS Code extension
├── ml/               # Bug injection dataset generator, model training, evaluation
│   ├── data/
│   └── scripts/
├── docs/             # Architecture, API contracts, datasets
├── sandbox/          # Docker sandbox specifications
├── DECISIONS.md      # Architecture and design decision log
└── CHANGELOG.md      # Chronological release log
```

---

## Quickstart (Step 1)

### 1. Code sandbox
Student programs run in Docker. Start Docker Desktop, then build the sandbox once:
```bash
docker build -t socracode-sandbox:latest sandbox
```
Without it, the site opens but refuses to run programs. For your own code only, you can switch the sandbox off with `RUNNER_TYPE=local`.

### 2. Backend Setup
```bash
# Navigate to backend
cd backend

# Activate virtual environment (Windows)
.\.venv\Scripts\Activate.ps1

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```
Server runs at `http://127.0.0.1:8000`. Swagger API docs available at `http://127.0.0.1:8000/docs`.

**Instructor accounts** are open to everyone and need no approval. An instructor sees only students who joined one of their classes, and every student sees whose class it is before joining. If your institution wants to control who becomes an instructor, set a code before you start the server (PowerShell):
```powershell
$env:SOCRA_INSTRUCTOR_CODE = "choose-a-code"
```
The sign-up form then asks for it. All settings are listed in `.env.example`.

**To put SocraCode online**, follow `docs/go-live.md`.

### 3. Frontend Setup
```bash
# Navigate to web portal
cd web

# Install dependencies and start Vite dev server
npm install
npm run dev
```
Web app runs at `http://localhost:5173`.

### VS Code extension

```powershell
cd extension
npm install
npm run package
code --install-extension socracode-vscode-0.2.0.vsix
```
Then set **SocraCode > Backend Url** in the VS Code settings to the address of your server. See `extension/README.md` for how to use it.

Tests in `extension/`: `npm test`, and `npm run test:vscode` for the end-to-end test. It opens a separate VS Code window for about a minute and needs the backend's virtual environment and Docker.

### Evaluation

`backend\.venv\Scripts\python.exe ml\scripts\evaluate.py` tests the complete tutor with programs it has never seen and writes `docs/evaluation.md` (needs Docker, about 90 seconds). The plan for the user study is in `docs/hci-evaluation.md`.
