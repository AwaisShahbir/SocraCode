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
  "runner": "docker",
  "model_loaded": true,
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

Every endpoint in this section needs a signed-in account (`401` otherwise). An attempt that belongs to someone else returns `404`. Running code (`POST /runs`) needs no account.

### Programs that ask for input
A program that reads input keeps running on the server while the student answers.
- `POST /runs/live`: same body as `POST /runs`. Returns `id`, `events`, `next`, `waiting` and `result`. Lines in `stdin` are typed one at a time whenever the program waits.
- `GET /runs/live/{id}?after=<next>&waiting=<last value>`: answers as soon as there is news. `events` are pieces of text of kind `out`, `err`, `in` (typed) or `note`. `result` is set when the program has ended.
- `POST /runs/live/{id}/input` with `{"text": "8\n"}`: types an answer.
- `POST /runs/live/{id}/end-input`: no more answers, like Ctrl+D.
- `DELETE /runs/live/{id}`: stops the program.

Limits: 5 seconds of processor time (waiting is free), 5 minutes without an answer, 3 programs per client. A program stops when its page is closed. Running programs live in memory, so use one server process.

### `POST /attempts`
Creates an attempt session tracking a student's struggle with failing code. Limited to 60 requests a minute (`SOCRA_RATE_LIMIT_ATTEMPTS`), because web code may be run again to read its values.

Optional fields:
- `stdin`: the program input used for the failing run.
- `contradicts_label`: the run was clean, but a calculation does not match its own label (`contradicts_label` in the run result). `error_text` then holds what it printed.
- `expected_output`: what a clean run should have printed. `error_text` then holds what it did print. Returns `400` if the two already match.

### `POST /attempts/{id}/code`
Same body as `POST /attempts`. Call it when the student edited the program and it still fails.
- Same mistake: returns the same attempt, with its hint level kept. The next hint uses the new code.
- Different mistake: returns a new attempt at level 0, so no level is skipped.

### `POST /attempts/{id}/hint`
Unlocks and returns the next permissible hint level (Level 1 -> 5). Enforces that clients cannot jump ahead.

### `POST /attempts/{id}/resolve`
Marks an attempt resolved once the student has fixed their code.

### `GET /me/progress`
Retrieves student weekly summary figures, ranked concepts to practise, and recent attempts (needs a signed-in account).

---

## 4. Authentication, Classes & Instructor Views (Step 5)

### `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /me`
Registration, sign-in, sign-out and the current profile.
- `role: "instructor"` needs `instructor_code` only when the server has a `SOCRA_INSTRUCTOR_CODE`. A wrong one gives 403. `GET /auth/options` answers `{"instructor_code_required": true|false}`.
- The session is an HttpOnly cookie and `access_token` is `null`. Only requests with the header `X-SocraCode-Client: extension` get a Bearer token instead.
- 429 with `Retry-After` after 8 wrong passwords in 15 minutes for one email from one address.

`POST /runs` and `POST /runs/live` answer 503 when the sandbox is not ready. `POST /attempts` answers 403 when `assignment_id` belongs to a class the user is not in.

### `DELETE /me/history`
Deletes all attempts, hints and statistics of the signed-in person. The account stays. Answers 204.

### `POST /me/delete`
Body: `password`. Deletes the account and everything in it, for an instructor also the classes and assignments. Attempts of their students stay as free practice. Answers 204, or 403 when the password is wrong (limited like sign-in).

### `POST /classes/lookup`, `DELETE /classes/{id}/membership`
`lookup` takes `join_code` and answers `name`, `instructor_name` and `instructor_email`, also without an account, so that a student can check the class before joining. After 60 wrong codes in 15 minutes an address gets 429. Leaving a class answers 204; the instructor then sees only the student's work on the assignments of that class.

### `POST /classes`, `GET /classes`, `POST /classes/join`
Instructor class creation with unique join codes, class listing, and student enrollment.

### `POST /assignments`, `GET /assignments`, `GET /assignments/{id}`
Assignment creation and retrieval. `reference_solution` is stored server-side only and never returned in API responses.

### `PUT /assignments/{id}`, `DELETE /assignments/{id}`
Only for the instructor of the class. `PUT` takes the same fields as `POST` without `class_id`. Without `reference_solution` the saved one stays; `remove_solution: true` removes it. It is never sent back. A new `max_level_allowed` also counts for unfinished attempts. `DELETE` keeps the students' attempts as free practice.

### `GET /classes/{id}/dashboard`, `GET /classes/{id}/attempts/{attempt_id}`, `GET /classes/{id}/export`
Instructor class analytics (students, concept heat summary, attempt metadata without source code), explicit single-attempt source drill-down, and CSV export.
