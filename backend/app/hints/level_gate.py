import re
from typing import Optional
from pydantic import BaseModel

from app.categories import BugCategory
from app.hints.context_analyzer import analyze_code_context, format_code_aware_addon
from app.hints.templates import get_template
from app.db.repository import AssignmentRepository, AttemptRepository
from app.diagnosis import MISTAKES, OPEN_ENDED, diagnose, make_failure, repair
from app.diagnosis.writer import reveals_fix, write_example, write_level, write_no_solution, write_solution
from app.parser import parse_error
from app.retrieval.tfidf_matcher import retrieve_worked_example
from app.rules import match_rules
from app.rules.fixer import RuleBasedFixer
from app.student_model import StudentModelTracker


def _extract_undefined_name(error_text: str) -> str:
    """Extract the missing symbol name across Python, Java, and C++ diagnostics."""
    if "name '" in error_text:
        try:
            return error_text.split("name '")[1].split("'")[0]
        except Exception:
            pass
    if "symbol:" in error_text:
        sym_match = re.search(r"symbol:\s*(?:variable|method)\s+([A-Za-z0-9_]+)", error_text)
        if sym_match:
            return sym_match.group(1)
    if "not declared" in error_text:
        sym_match = re.search(r"['‘]([A-Za-z0-9_]+)['’]\s+(?:was\s+)?not\s+declared", error_text)
        if sym_match:
            return sym_match.group(1)
    return "variable"


class UnlockedHint(BaseModel):
    attempt_id: str
    level: int
    level_name: str
    text: str
    shown_at: str
    is_last_available_level: bool = False
    hint_id: str
    example_code: Optional[str] = None
    solution_code: Optional[str] = None
    explanation: Optional[str] = None
    diff_summary: Optional[str] = None
    teacher_solution_code: Optional[str] = None
    teacher_solution_note: Optional[str] = None
    more_problems: bool = False  # level 5 solved this mistake, but the program has others


class WholeProgram(BaseModel):
    solution_code: str
    explanation: str


LEVEL_NAMES = {
    1: "Nudge",
    2: "Concept",
    3: "Location",
    4: "Similar Example",
    5: "Full Solution",
}

LOW_CONFIDENCE_THRESHOLD = 0.65
GENERIC_LOW_CONFIDENCE_NUDGE = (
    "Read through your code line by line and compare what each statement actually does "
    "against what you expected it to do. What output or behavior surprised you first?"
)


class LevelGateError(Exception):
    """Raised when level progression violates sequential unlocking constraints."""
    pass


class LevelGate:
    """Enforces sequential hint unlocking on the backend."""

    def __init__(
        self,
        repository: Optional[AttemptRepository] = None,
        tracker: Optional[StudentModelTracker] = None,
        assignment_repository: Optional[AssignmentRepository] = None,
    ):
        self.repo = repository or AttemptRepository()
        self.tracker = tracker or StudentModelTracker(db_path=self.repo.db_path)
        self.assignment_repo = assignment_repository or AssignmentRepository(db_path=self.repo.db_path)
        self.fixer = RuleBasedFixer()

    def unlock_next_hint(self, attempt_id: str) -> UnlockedHint:
        attempt = self.repo.get_attempt(attempt_id)
        if not attempt:
            raise LevelGateError(f"Attempt with ID '{attempt_id}' not found.")

        current_level = attempt["current_level"]
        max_allowed = attempt["max_level_allowed"]

        if current_level >= max_allowed:
            raise LevelGateError(
                f"Maximum allowed hint level ({max_allowed}) already reached for this attempt."
            )

        target_level = current_level + 1

        try:
            category = BugCategory(attempt["category"])
        except ValueError:
            category = BugCategory.SYNTAX_ERROR

        example_code = None
        solution_code = None
        explanation = None
        diff_summary = None
        teacher_solution_code = None
        teacher_solution_note = None
        more_problems = False

        language = attempt.get("language", "python")
        # The exact mistake in the student's own code. None means there is no clear evidence,
        # and the general templates below are used instead.
        diagnosis = diagnose(make_failure(attempt))
        if diagnosis and diagnosis.mistake not in OPEN_ENDED:
            category = MISTAKES[diagnosis.mistake].category
        error_text = attempt.get("error_text", "")
        parsed = parse_error(language, attempt["code"], error_text)
        rule_match = match_rules(language, attempt["code"], parsed)
        extracted_undefined = (
            rule_match.context.get("undefined_name")
            or _extract_undefined_name(error_text)
        )
        code_ctx = analyze_code_context(
            language=language,
            code=attempt["code"],
            category=category,
            buggy_line=attempt["buggy_line"],
            error_type=parsed.error_type if parsed.has_error else "",
            error_message=parsed.message if parsed.has_error else error_text,
            column_number=parsed.column_number,
            rule_context=rule_match.context,
        )

        template_id = f"{language}_{category.value}_lvl{target_level}"

        specific = write_level(target_level, diagnosis, language, category) if diagnosis and target_level <= 3 else None
        if specific and diagnosis and reveals_fix(specific, diagnosis, attempt["code"], language):
            specific = None  # leak check: never show a level 1-3 hint that contains the correction
        own_example = write_example(diagnosis, attempt["code"], language) if diagnosis and target_level == 4 else None

        if specific and diagnosis:
            hydrated_text = specific
            template_id = f"{language}_{diagnosis.mistake}_lvl{target_level}"
        elif own_example and diagnosis:
            example_code = own_example["code"]
            explanation = own_example["explanation"]
            hydrated_text = own_example["text"]
            template_id = f"{language}_{diagnosis.mistake}_lvl4"
        elif target_level <= 3:
            if target_level == 1 and float(attempt.get("confidence", 1.0)) < LOW_CONFIDENCE_THRESHOLD:
                # Constraint 8: Low-confidence fallback returns a generic guiding question instead of guessing
                hydrated_text = GENERIC_LOW_CONFIDENCE_NUDGE
                template_id = f"{language}_low_confidence_lvl1"
            else:
                # Hydrate template for Levels 1 to 3 and append dynamic code-aware context
                raw_template = get_template(category, target_level, language=language)

                hydrated_text = raw_template.format(
                    line_number=code_ctx.focus_line,
                    undefined_name=extracted_undefined,
                )
                hydrated_text += format_code_aware_addon(
                    level=target_level,
                    ctx=code_ctx,
                    language=language,
                    error_type=parsed.error_type if parsed.has_error else "",
                    undefined_name=extracted_undefined,
                )
        elif target_level == 4:
            # Level 4: Worked parallel example via TF-IDF retrieval biased by exact sub_bug + statement_role
            example = retrieve_worked_example(
                category=category,
                student_code=attempt["code"],
                error_text=f"{error_text} {code_ctx.sub_bug.replace('_', ' ')} {code_ctx.statement_role}",
                language=language,
            )
            example_code = example.code
            explanation = (
                f"{example.explanation}\n\n"
                f"How to compare with your {code_ctx.statement_role} on line {code_ctx.focus_line}:\n"
                f"- Sub-bug pattern: {code_ctx.sub_bug.replace('_', ' ')}.\n"
                "- Identify the matching structure shown in the worked example.\n"
                "- Apply the same rule using your own variable names, then click Run."
            )
            hydrated_text = (
                f"Worked Parallel Example: {example.title}\n\n"
                f"{example.problem_description}\n\n"
                f"{example.code}\n\n"
                f"Pattern Note: {example.explanation}"
            )
        elif target_level == 5:
            # Level 5: Option A (corrected program that was run or compiled) + Option B (Teacher reference solution)
            # Only this mistake: the solutions of the others would take away the student's chance to find them.
            repaired = repair(make_failure(attempt), one_mistake=True) if diagnosis else None
            if diagnosis and repaired and repaired.code:
                solution_code = repaired.code
                more_problems = repaired.more_problems
                diff_summary = "\n".join(repaired.summaries)
                explanation = write_solution(diagnosis, repaired, language)
                hydrated_text = f"Full Solution:\n{diff_summary}"
                template_id = f"{language}_{diagnosis.mistake}_lvl5"
            else:
                fix_result = None
                if diagnosis is None:
                    context = dict(rule_match.context)
                    context["undefined_name"] = extracted_undefined
                    context.setdefault("suggested_name", None)
                    context["error_text"] = error_text
                    fix_result = self.fixer.generate_fix(
                        code=attempt["code"],
                        category=category,
                        buggy_line=attempt["buggy_line"],
                        context=context,
                        language=language,
                    )
                if fix_result and fix_result.can_fix and fix_result.fixed_code:
                    solution_code = fix_result.fixed_code
                    diff_summary = fix_result.diff_summary
                    explanation = (
                        f"{fix_result.explanation}\n\n"
                        "How it was checked: only the structure of the program was checked. It was not run, so run it yourself."
                    )
                    hydrated_text = f"Full Solution:\n{fix_result.diff_summary}"
                elif diagnosis:
                    explanation = hydrated_text = write_no_solution(diagnosis, language)
                else:
                    explanation = hydrated_text = (
                        "SocraCode can't verify a full fix for this bug with certainty. "
                        "Review the worked example in Level 4 or consult your instructor.\n\n"
                        "Manual Debugging Checklist:\n"
                        f"- Re-read line {attempt['buggy_line']} and the line right above it.\n"
                        f"- Compare your code structure against the Level 4 {category.value.replace('_', ' ')} example.\n"
                        "- Test with a minimal input and inspect stdout/stderr step by step."
                    )

            # Option B: Teacher-provided reference solution (only when assignment explicitly allows Level 5)
            assignment_id = attempt.get("assignment_id")
            if assignment_id and int(max_allowed) >= 5:
                internal_assignment = self.assignment_repo.get_internal_assignment(assignment_id)
                ref_code = (internal_assignment or {}).get("reference_solution")
                if ref_code and ref_code.strip():
                    teacher_solution_code = ref_code
                    teacher_solution_note = (
                        "Provided by your course instructor for this assignment."
                    )
                else:
                    teacher_solution_note = (
                        "Your instructor has not attached a reference solution for this assignment."
                    )
            else:
                teacher_solution_note = (
                    "No teacher reference solution is attached (Free Practice mode). "
                    "Join a class assignment with Level 5 enabled to view instructor solutions."
                )
        else:
            raise LevelGateError(f"Unsupported hint level: {target_level}")

        # Persist hint event
        event = self.repo.record_hint_event(
            attempt_id=attempt_id,
            level=target_level,
            template_id=template_id,
            hint_text=hydrated_text,
        )

        # Update attempt level and student concept stats
        self.repo.update_attempt_level(attempt_id, target_level)
        self.tracker.record_hint_shown(attempt.get("user_id"), attempt["concept"])

        return UnlockedHint(
            attempt_id=attempt_id,
            level=target_level,
            level_name=LEVEL_NAMES.get(target_level, f"Level {target_level}"),
            text=hydrated_text,
            shown_at=event["shown_at"],
            is_last_available_level=(target_level >= max_allowed),
            hint_id=event["id"],
            example_code=example_code,
            solution_code=solution_code,
            explanation=explanation,
            diff_summary=diff_summary,
            teacher_solution_code=teacher_solution_code,
            teacher_solution_note=teacher_solution_note,
            more_problems=more_problems,
        )

    def show_whole_program(self, attempt_id: str) -> WholeProgram:
        """All mistakes corrected at once, for a student who is still stuck after level 5."""
        attempt = self.repo.get_attempt(attempt_id)
        if not attempt:
            raise LevelGateError(f"Attempt with ID '{attempt_id}' not found.")
        # The same gate as for level 5: it must be allowed here and must have been opened already.
        if attempt["current_level"] < 5 or attempt["max_level_allowed"] < 5:
            raise LevelGateError("The whole corrected program is only available after level 5.")

        failure = make_failure(attempt)
        diagnosis = diagnose(failure)
        repaired = repair(failure) if diagnosis else None
        if not (diagnosis and repaired and repaired.code):
            raise LevelGateError("SocraCode can't correct this whole program with certainty.")
        explanation = write_solution(diagnosis, repaired, attempt["language"])
        # Recorded, so that an instructor sees that more than this one mistake was shown.
        self.repo.record_hint_event(
            attempt_id=attempt_id,
            level=5,
            template_id=f"{attempt['language']}_{diagnosis.mistake}_whole_program",
            hint_text="Whole program corrected:\n" + "\n".join(repaired.summaries),
        )
        return WholeProgram(solution_code=repaired.code, explanation=explanation)
