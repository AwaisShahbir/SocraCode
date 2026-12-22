from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.categories import CATEGORY_DEFINITIONS
from app.db.repository import BaseRepository

# Map canonical concept slugs to friendly labels and a representative BugCategory
CONCEPT_DISPLAY_MAP: Dict[str, Dict[str, str]] = {
    meta.concept: {
        "display_name": meta.display_name,
        "category": cat.value,
    }
    for cat, meta in CATEGORY_DEFINITIONS.items()
}


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _format_fixed_delta(current: int, previous: int) -> str:
    if current == 0 and previous == 0:
        return "No bugs fixed yet this week"
    diff = current - previous
    if diff > 0:
        unit = "bug" if diff == 1 else "bugs"
        return f"{diff} more {unit} than last week"
    if diff < 0:
        abs_diff = abs(diff)
        unit = "bug" if abs_diff == 1 else "bugs"
        return f"{abs_diff} fewer {unit} than last week"
    return "Same as last week"


def _format_hints_delta(current: float, previous: Optional[float]) -> str:
    if previous is None:
        return "No earlier week to compare" if current > 0 else "No hints recorded yet"
    diff = round(current - previous, 1)
    if diff < 0:
        return f"{abs(diff):.1f} fewer hints than last week"
    if diff > 0:
        return f"{diff:.1f} more hints than last week"
    return "Same average as last week"


def _format_time_delta(current_sec: Optional[float], previous_sec: Optional[float]) -> str:
    if current_sec is None:
        return "Resolve an attempt to measure"
    if previous_sec is None:
        return "No earlier week to compare"
    diff = round(current_sec - previous_sec)
    if diff < 0:
        return f"{abs(diff)}s faster than last week"
    if diff > 0:
        return f"{diff}s slower than last week"
    return "Same pace as last week"


class StudentModelTracker(BaseRepository):
    """Tracks per-student concept counts and recency, feeding the student dashboard."""

    def record_attempt_started(self, user_id: Optional[str], concept: str) -> None:
        if not user_id:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO concept_stats (user_id, concept, attempts, hints_used, resolved_count, last_seen)
                VALUES (?, ?, 1, 0, 0, ?)
                ON CONFLICT(user_id, concept) DO UPDATE SET
                    attempts = attempts + 1,
                    last_seen = excluded.last_seen
                """,
                (user_id, concept, now),
            )

    def record_hint_shown(self, user_id: Optional[str], concept: str) -> None:
        if not user_id:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO concept_stats (user_id, concept, attempts, hints_used, resolved_count, last_seen)
                VALUES (?, ?, 1, 1, 0, ?)
                ON CONFLICT(user_id, concept) DO UPDATE SET
                    hints_used = hints_used + 1,
                    last_seen = excluded.last_seen
                """,
                (user_id, concept, now),
            )

    def record_attempt_resolved(self, user_id: Optional[str], concept: str) -> None:
        if not user_id:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO concept_stats (user_id, concept, attempts, hints_used, resolved_count, last_seen)
                VALUES (?, ?, 1, 0, 1, ?)
                ON CONFLICT(user_id, concept) DO UPDATE SET
                    resolved_count = resolved_count + 1,
                    last_seen = excluded.last_seen
                """,
                (user_id, concept, now),
            )

    def get_student_progress(self, user_id: str) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        week_start = now - timedelta(days=7)
        prev_week_start = now - timedelta(days=14)

        with self._get_connection() as conn:
            attempt_rows = [
                dict(row)
                for row in conn.execute(
                    "SELECT * FROM attempts WHERE user_id = ? ORDER BY started_at DESC",
                    (user_id,),
                ).fetchall()
            ]
            stat_rows = [
                dict(row)
                for row in conn.execute(
                    "SELECT * FROM concept_stats WHERE user_id = ? ORDER BY last_seen DESC",
                    (user_id,),
                ).fetchall()
            ]

        this_week_resolved: List[Dict[str, Any]] = []
        last_week_resolved: List[Dict[str, Any]] = []
        this_week_attempts: List[Dict[str, Any]] = []
        last_week_attempts: List[Dict[str, Any]] = []

        recent_attempts: List[Dict[str, Any]] = []
        total_resolved = 0

        for row in attempt_rows:
            started_dt = _parse_iso(row["started_at"])
            resolved_dt = _parse_iso(row.get("resolved_at"))
            hints_used = int(row.get("current_level", 0))

            if resolved_dt:
                total_resolved += 1

            time_to_fix_seconds: Optional[int] = None
            if started_dt and resolved_dt:
                time_to_fix_seconds = max(1, int((resolved_dt - started_dt).total_seconds()))

            if started_dt:
                if started_dt >= week_start:
                    this_week_attempts.append(row)
                elif started_dt >= prev_week_start:
                    last_week_attempts.append(row)

            if resolved_dt:
                if resolved_dt >= week_start:
                    this_week_resolved.append({**row, "_fix_sec": time_to_fix_seconds})
                elif resolved_dt >= prev_week_start:
                    last_week_resolved.append({**row, "_fix_sec": time_to_fix_seconds})

            if len(recent_attempts) < 25:
                info = CONCEPT_DISPLAY_MAP.get(row["concept"], {})
                recent_attempts.append(
                    {
                        "id": row["id"],
                        "started_at": row["started_at"],
                        "resolved_at": row.get("resolved_at"),
                        "language": row["language"],
                        "category": row["category"],
                        "concept": row["concept"],
                        "concept_label": info.get(
                            "display_name", row["concept"].replace("_", " ").title()
                        ),
                        "hints_used": hints_used,
                        "time_to_fix_seconds": time_to_fix_seconds,
                        "status": "Fixed" if row.get("resolved_at") else "In progress",
                    }
                )

        bugs_this_week = len(this_week_resolved)
        bugs_last_week = len(last_week_resolved)

        avg_hints_this_week = (
            round(
                sum(int(a.get("current_level", 0)) for a in this_week_attempts)
                / len(this_week_attempts),
                1,
            )
            if this_week_attempts
            else 0.0
        )
        avg_hints_last_week = (
            round(
                sum(int(a.get("current_level", 0)) for a in last_week_attempts)
                / len(last_week_attempts),
                1,
            )
            if last_week_attempts
            else None
        )

        fix_times_this = [
            a["_fix_sec"] for a in this_week_resolved if a.get("_fix_sec") is not None
        ]
        fix_times_last = [
            a["_fix_sec"] for a in last_week_resolved if a.get("_fix_sec") is not None
        ]
        avg_time_this_week = (
            round(sum(fix_times_this) / len(fix_times_this), 1) if fix_times_this else None
        )
        avg_time_last_week = (
            round(sum(fix_times_last) / len(fix_times_last), 1) if fix_times_last else None
        )

        # Rank concepts to practise using struggle intensity (hints + unresolved) + recency
        concepts_to_practise: List[Dict[str, Any]] = []
        for stat in stat_rows:
            attempts_count = max(1, int(stat["attempts"]))
            hints_used = int(stat["hints_used"])
            resolved_count = int(stat["resolved_count"])
            avg_hints = round(hints_used / attempts_count, 1)
            unresolved_ratio = max(0.0, (attempts_count - resolved_count) / attempts_count)

            last_seen_dt = _parse_iso(stat["last_seen"])
            days_ago = max(0.0, (now - last_seen_dt).total_seconds() / 86400.0) if last_seen_dt else 7.0
            recency_weight = max(0.25, 1.0 - min(days_ago, 14.0) / 18.0)

            practice_score = round(
                (avg_hints * 1.5 + unresolved_ratio * 3.0 + min(attempts_count, 5) * 0.4)
                * recency_weight,
                2,
            )

            if unresolved_ratio > 0.5 or avg_hints >= 3.0:
                status_label = "Needs practice"
            elif avg_hints >= 1.5 or unresolved_ratio > 0.15:
                status_label = "Improving"
            else:
                status_label = "Steady"

            info = CONCEPT_DISPLAY_MAP.get(stat["concept"], {})
            concepts_to_practise.append(
                {
                    "concept": stat["concept"],
                    "display_name": info.get(
                        "display_name", stat["concept"].replace("_", " ").title()
                    ),
                    "recommended_category": info.get("category", "syntax_error"),
                    "attempts": attempts_count,
                    "hints_used": hints_used,
                    "resolved_count": resolved_count,
                    "avg_hints": avg_hints,
                    "practice_score": practice_score,
                    "status_label": status_label,
                    "last_seen": stat["last_seen"],
                }
            )

        concepts_to_practise.sort(key=lambda item: item["practice_score"], reverse=True)

        return {
            "user_id": user_id,
            "summary": {
                "bugs_fixed_this_week": bugs_this_week,
                "bugs_fixed_last_week": bugs_last_week,
                "bugs_fixed_delta_text": _format_fixed_delta(bugs_this_week, bugs_last_week),
                "avg_hints_per_bug": avg_hints_this_week,
                "avg_hints_last_week": avg_hints_last_week,
                "avg_hints_delta_text": _format_hints_delta(
                    avg_hints_this_week, avg_hints_last_week
                ),
                "avg_time_to_fix_seconds": avg_time_this_week,
                "avg_time_last_week_seconds": avg_time_last_week,
                "avg_time_delta_text": _format_time_delta(
                    avg_time_this_week, avg_time_last_week
                ),
                "total_attempts": len(attempt_rows),
                "total_resolved": total_resolved,
            },
            "concepts_to_practise": concepts_to_practise,
            "recent_attempts": recent_attempts,
        }
