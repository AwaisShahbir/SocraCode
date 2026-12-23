import secrets
import string
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.db.database import get_db_connection, init_db


def _generate_join_code(length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class BaseRepository:
    """Shared SQLite connection and schema initialization helper."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        if self.db_path:
            init_db(self.db_path)
        else:
            init_db()

    def _get_connection(self):
        if self.db_path:
            return get_db_connection(self.db_path)
        return get_db_connection()


class AttemptRepository(BaseRepository):
    """Data access repository for student attempts and hint events."""

    def create_attempt(
        self,
        language: str,
        source: str,
        code: str,
        error_text: str,
        category: str,
        concept: str,
        buggy_line: int,
        confidence: float,
        user_id: Optional[str] = None,
        assignment_id: Optional[str] = None,
        max_level_allowed: int = 3,
        stdin: Optional[str] = None,
        expected_output: Optional[str] = None,
    ) -> Dict[str, Any]:
        attempt_id = str(uuid.uuid4())
        started_at = datetime.now(timezone.utc).isoformat()

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO attempts (
                    id, user_id, assignment_id, language, source, code, error_text,
                    category, concept, buggy_line, confidence, current_level,
                    max_level_allowed, started_at, stdin, expected_output
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    user_id,
                    assignment_id,
                    language,
                    source,
                    code,
                    error_text,
                    category,
                    concept,
                    buggy_line,
                    confidence,
                    0,  # starts at level 0 (no hints unlocked yet)
                    max_level_allowed,
                    started_at,
                    stdin,
                    expected_output,
                ),
            )

        return self.get_attempt(attempt_id)  # type: ignore

    def get_attempt(self, attempt_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def list_attempts_for_class(self, class_id: str) -> List[Dict[str, Any]]:
        """List attempts linked either via class assignments or enrolled students."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT DISTINCT a.*, u.name AS student_name, u.email AS student_email,
                       asg.title AS assignment_title
                FROM attempts a
                LEFT JOIN users u ON a.user_id = u.id
                LEFT JOIN assignments asg ON a.assignment_id = asg.id
                LEFT JOIN enrollments e ON e.student_id = a.user_id AND e.class_id = ?
                WHERE asg.class_id = ? OR e.class_id = ?
                ORDER BY a.started_at DESC
                """,
                (class_id, class_id, class_id),
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_attempt_code(
        self, attempt_id: str, code: str, error_text: str, buggy_line: int,
        stdin: Optional[str] = None, expected_output: Optional[str] = None,
    ) -> None:
        """The student edited the program but still has the same mistake: keep the attempt, refresh its code."""
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE attempts SET code = ?, error_text = ?, buggy_line = ?, stdin = ?, expected_output = ? WHERE id = ?",
                (code, error_text, buggy_line, stdin, expected_output, attempt_id),
            )

    def update_attempt_level(self, attempt_id: str, new_level: int) -> None:
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE attempts SET current_level = ? WHERE id = ?",
                (new_level, attempt_id),
            )

    def record_hint_event(
        self,
        attempt_id: str,
        level: int,
        template_id: str,
        hint_text: str,
    ) -> Dict[str, Any]:
        event_id = str(uuid.uuid4())
        shown_at = datetime.now(timezone.utc).isoformat()

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO hint_events (id, attempt_id, level, template_id, hint_text, shown_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (event_id, attempt_id, level, template_id, hint_text, shown_at),
            )

        return {
            "id": event_id,
            "attempt_id": attempt_id,
            "level": level,
            "template_id": template_id,
            "hint_text": hint_text,
            "shown_at": shown_at,
            "helpful": None,
        }

    def get_hint_events(self, attempt_id: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM hint_events WHERE attempt_id = ? ORDER BY level ASC",
                (attempt_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def record_hint_feedback(self, hint_id: str, helpful: bool, user_id: str) -> bool:
        """Save the rating if the hint belongs to one of this student's attempts."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                UPDATE hint_events SET helpful = ?
                WHERE id = ? AND attempt_id IN (SELECT id FROM attempts WHERE user_id = ?)
                """,
                (1 if helpful else 0, hint_id, user_id),
            )
            return cursor.rowcount > 0

    def resolve_attempt(self, attempt_id: str, reflection: Optional[str] = None) -> bool:
        resolved_at = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                "UPDATE attempts SET resolved_at = ?, reflection = ? WHERE id = ?",
                (resolved_at, reflection, attempt_id),
            )
            return cursor.rowcount > 0


class UserRepository(BaseRepository):
    """Data access repository for users and role records."""

    def set_password_hash(self, email: str, password_hash: str) -> bool:
        with self._get_connection() as conn:
            return conn.execute("UPDATE users SET password_hash = ? WHERE email = ?", (password_hash, email.strip().lower())).rowcount > 0

    def create_user(
        self,
        name: str,
        email: str,
        password_hash: str,
        role: str = "student",
    ) -> Dict[str, Any]:
        user_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        normalized_email = email.strip().lower()

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, name.strip(), normalized_email, password_hash, role, created_at),
            )

        return self.get_by_id(user_id)  # type: ignore

    def get_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def delete_history(self, user_id: str) -> None:
        """Remove every program, hint and statistic of this person. The account stays."""
        with self._get_connection() as conn:
            self._delete_history(conn, user_id)

    def delete_account(self, user_id: str) -> None:
        """Remove the person and everything they made, in one transaction."""
        with self._get_connection() as conn:
            self._delete_history(conn, user_id)
            # An instructor's classes disappear, but what students did in them is the students' own history.
            conn.execute(
                """
                UPDATE attempts SET assignment_id = NULL WHERE assignment_id IN (
                    SELECT a.id FROM assignments a JOIN classes c ON a.class_id = c.id WHERE c.instructor_id = ?
                )
                """,
                (user_id,),
            )
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))  # classes and enrollments follow (ON DELETE CASCADE)

    @staticmethod
    def _delete_history(conn: Any, user_id: str) -> None:
        conn.execute("DELETE FROM attempts WHERE user_id = ?", (user_id,))  # their hints follow
        conn.execute("DELETE FROM concept_stats WHERE user_id = ?", (user_id,))

    @staticmethod
    def to_public_dict(user: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "created_at": user["created_at"],
        }


class ClassRepository(BaseRepository):
    """Data access repository for classes and student enrollments."""

    def create_class(self, instructor_id: str, name: str) -> Dict[str, Any]:
        class_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        join_code = _generate_join_code()

        with self._get_connection() as conn:
            # Ensure join_code uniqueness
            while conn.execute(
                "SELECT 1 FROM classes WHERE join_code = ?", (join_code,)
            ).fetchone():
                join_code = _generate_join_code()

            conn.execute(
                """
                INSERT INTO classes (id, instructor_id, name, join_code, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (class_id, instructor_id, name.strip(), join_code, created_at),
            )

        return self.get_class(class_id)  # type: ignore

    def get_class(self, class_id: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM classes WHERE id = ?", (class_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_class_by_join_code(self, join_code: str) -> Optional[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM classes WHERE join_code = ?",
                (join_code.strip().upper(),),
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def list_classes_for_instructor(self, instructor_id: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT c.*, COUNT(DISTINCT e.student_id) AS student_count
                FROM classes c
                LEFT JOIN enrollments e ON c.id = e.class_id
                WHERE c.instructor_id = ?
                GROUP BY c.id
                ORDER BY c.created_at DESC
                """,
                (instructor_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def list_classes_for_student(self, student_id: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT c.*, u.name AS instructor_name, e.enrolled_at
                FROM enrollments e
                JOIN classes c ON e.class_id = c.id
                JOIN users u ON c.instructor_id = u.id
                WHERE e.student_id = ?
                ORDER BY e.enrolled_at DESC
                """,
                (student_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def enroll_student(self, class_id: str, student_id: str) -> Dict[str, Any]:
        enrollment_id = str(uuid.uuid4())
        enrolled_at = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            existing = conn.execute(
                "SELECT * FROM enrollments WHERE class_id = ? AND student_id = ?",
                (class_id, student_id),
            ).fetchone()
            if existing:
                return dict(existing)

            conn.execute(
                """
                INSERT INTO enrollments (id, class_id, student_id, enrolled_at)
                VALUES (?, ?, ?, ?)
                """,
                (enrollment_id, class_id, student_id, enrolled_at),
            )
        return {
            "id": enrollment_id,
            "class_id": class_id,
            "student_id": student_id,
            "enrolled_at": enrolled_at,
        }

    def remove_student(self, class_id: str, student_id: str) -> bool:
        with self._get_connection() as conn:
            return conn.execute("DELETE FROM enrollments WHERE class_id = ? AND student_id = ?", (class_id, student_id)).rowcount > 0

    def list_enrolled_students(self, class_id: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT u.id, u.name, u.email, e.enrolled_at
                FROM enrollments e
                JOIN users u ON e.student_id = u.id
                WHERE e.class_id = ?
                ORDER BY u.name ASC
                """,
                (class_id,),
            )
            return [dict(row) for row in cursor.fetchall()]


class AssignmentRepository(BaseRepository):
    """Data access repository for assignments (reference_solution is strictly server-only)."""

    PUBLIC_COLUMNS = (
        "id, class_id, title, language, description, starter_code, "
        "constraints, max_level_allowed, created_at"
    )

    def create_assignment(
        self,
        class_id: str,
        title: str,
        language: str,
        description: str,
        starter_code: str = "",
        reference_solution: Optional[str] = None,
        constraints: str = "",
        max_level_allowed: int = 4,
    ) -> Dict[str, Any]:
        assignment_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        bounded_max = max(1, min(5, max_level_allowed))

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO assignments (
                    id, class_id, title, language, description, starter_code,
                    reference_solution, constraints, max_level_allowed, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assignment_id,
                    class_id,
                    title.strip(),
                    language.lower().strip(),
                    description.strip(),
                    starter_code,
                    reference_solution,
                    constraints.strip(),
                    bounded_max,
                    created_at,
                ),
            )

        return self.get_public_assignment(assignment_id)  # type: ignore

    def update_assignment(self, assignment_id: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        """Save new values. `reference_solution` is only touched when it is among the changes."""
        columns = ["title", "language", "description", "starter_code", "constraints", "max_level_allowed", "reference_solution"]
        used = [c for c in columns if c in changes]
        with self._get_connection() as conn:
            conn.execute(
                f"UPDATE assignments SET {', '.join(f'{c} = ?' for c in used)} WHERE id = ?",
                (*(changes[c] for c in used), assignment_id),
            )
            # The new hint limit also counts for students who are working on it now.
            conn.execute(
                "UPDATE attempts SET max_level_allowed = ? WHERE assignment_id = ? AND resolved_at IS NULL",
                (changes["max_level_allowed"], assignment_id),
            )
        return self.get_public_assignment(assignment_id)  # type: ignore

    def delete_assignment(self, assignment_id: str) -> None:
        """Remove the assignment. What students did stays in their history."""
        with self._get_connection() as conn:
            conn.execute("UPDATE attempts SET assignment_id = NULL WHERE assignment_id = ?", (assignment_id,))
            conn.execute("DELETE FROM assignments WHERE id = ?", (assignment_id,))

    def get_public_assignment(self, assignment_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve assignment metadata WITHOUT reference_solution (Constraint 6)."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                f"""
                SELECT {self.PUBLIC_COLUMNS},
                       CASE WHEN reference_solution IS NOT NULL AND reference_solution != ''
                            THEN 1 ELSE 0 END AS has_reference_solution
                FROM assignments WHERE id = ?
                """,
                (assignment_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            data = dict(row)
            data["has_reference_solution"] = bool(data["has_reference_solution"])
            return data

    def get_internal_assignment(self, assignment_id: str) -> Optional[Dict[str, Any]]:
        """Server-only lookup including reference_solution; never serialize directly to clients."""
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def list_public_assignments_for_class(self, class_id: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                f"""
                SELECT {self.PUBLIC_COLUMNS},
                       CASE WHEN reference_solution IS NOT NULL AND reference_solution != ''
                            THEN 1 ELSE 0 END AS has_reference_solution
                FROM assignments
                WHERE class_id = ?
                ORDER BY created_at DESC
                """,
                (class_id,),
            )
            items = []
            for row in cursor.fetchall():
                item = dict(row)
                item["has_reference_solution"] = bool(item["has_reference_solution"])
                items.append(item)
            return items

    def list_public_assignments_for_user(self, user_id: str, role: str) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            if role == "instructor":
                query = f"""
                    SELECT a.id, a.class_id, a.title, a.language, a.description, a.starter_code,
                           a.constraints, a.max_level_allowed, a.created_at,
                           c.name AS class_name,
                           CASE WHEN a.reference_solution IS NOT NULL AND a.reference_solution != ''
                                THEN 1 ELSE 0 END AS has_reference_solution
                    FROM assignments a
                    JOIN classes c ON a.class_id = c.id
                    WHERE c.instructor_id = ?
                    ORDER BY a.created_at DESC
                """
            else:
                query = f"""
                    SELECT a.id, a.class_id, a.title, a.language, a.description, a.starter_code,
                           a.constraints, a.max_level_allowed, a.created_at,
                           c.name AS class_name,
                           CASE WHEN a.reference_solution IS NOT NULL AND a.reference_solution != ''
                                THEN 1 ELSE 0 END AS has_reference_solution
                    FROM assignments a
                    JOIN classes c ON a.class_id = c.id
                    JOIN enrollments e ON e.class_id = c.id
                    WHERE e.student_id = ?
                    ORDER BY a.created_at DESC
                """
            cursor = conn.execute(query, (user_id,))
            items = []
            for row in cursor.fetchall():
                item = dict(row)
                item["has_reference_solution"] = bool(item["has_reference_solution"])
                items.append(item)
            return items
