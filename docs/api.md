# SocraCode REST API Specification

Base URL: `http://127.0.0.1:8000`

---

## 1. System Endpoints

### `GET /health`
Returns system and runner operational status.

**Response `200 OK`**:
```json
{
  "status": "healthy",
  "version": "0.1.0",
  "runner": "local",
  "languages_supported": ["python", "java", "cpp"]
}
```

---

## 2. Code Execution (Web Portal)

### `POST /runs`
Compiles/interprets student code in an isolated environment with resource and execution timeouts.

**Request Body**:
```json
{
  "language": "python",
  "code": "print('Hello, SocraCode!')",
  "stdin": null
}
```

**Response `200 OK`**:
```json
{
  "stdout": "Hello, SocraCode!\n",
  "stderr": "",
  "exit_code": 0,
  "duration_ms": 42.1,
  "timed_out": false
}
```

**Response `200 OK` (Error / Exception)**:
```json
{
  "stdout": "",
  "stderr": "Traceback (most recent call last):\n  File \"script.py\", line 1, in <module>\n    print(x)\nNameError: name 'x' is not defined\n",
  "exit_code": 1,
  "duration_ms": 38.5,
  "timed_out": false
}
```

**Response `200 OK` (Execution Timeout)**:
```json
{
  "stdout": "",
  "stderr": "Execution timed out after 5.0 seconds. Possible infinite loop detected.",
  "exit_code": -1,
  "duration_ms": 5002.3,
  "timed_out": true
}
```

---

## 3. Hint Ladder & Attempts (Weeks 3+)

### `POST /attempts`
Creates an attempt session tracking a student's struggle with failing code.

### `POST /attempts/{id}/hint`
Unlocks and returns the next permissible hint level (Level 1 -> 5). Enforces that clients cannot jump ahead.

### `POST /attempts/{id}/resolve`
Marks an attempt resolved once the student has fixed their code.

### `GET /me/progress`
Retrieves student weekly summary figures, ranked concepts to practise, and recent attempts (supports authenticated session or `guest_id` for free practice).

---

## 4. Authentication, Classes & Instructor Views (Step 5)

### `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /me`
Account registration (`student` | `instructor`, optional `join_code`), login issuing HttpOnly session cookie + Bearer token, logout, and current profile lookup.

### `POST /classes`, `GET /classes`, `POST /classes/join`
Instructor class creation with unique join codes, class listing, and student enrollment.

### `POST /assignments`, `GET /assignments`, `GET /assignments/{id}`
Assignment creation and retrieval. `reference_solution` is stored server-side only and never returned in API responses.

### `GET /classes/{id}/dashboard`, `GET /classes/{id}/attempts/{attempt_id}`, `GET /classes/{id}/export`
Instructor class analytics (students, concept heat summary, attempt metadata without source code), explicit single-attempt source drill-down, and CSV export.
