"""Turns a Diagnosis into the wording of each hint level."""

import re
from typing import Optional

from app.categories import BugCategory
from app.diagnosis.catalogue import CONCEPT_TITLES, MISTAKES, all_filled, fill, first_filled
from app.diagnosis.examples import find_example
from app.diagnosis.models import Diagnosis, Repair
from app.diagnosis.repairs import propose

LANGUAGE_NAMES = {"python": "Python", "java": "Java", "cpp": "C++"}


def _facts(d: Diagnosis, language: str) -> dict:
    return {**d.facts, "lang": LANGUAGE_NAMES.get(language, language), "line": d.line}


def _sentence(template: str, facts: dict) -> str:
    """Fill a single template; drop it when a fact it needs is unknown."""
    try:
        return fill(template, facts)
    except KeyError:
        return ""


def reveals_fix(hint: str, d: Diagnosis, code: str, language: str) -> bool:
    """Leak check: does a level 1-3 hint contain the correction itself?"""
    suggested = d.facts.get("suggested")
    if suggested and re.search(rf"\b{re.escape(str(suggested))}\b", hint):
        return True
    edit = propose(d, code, language)
    if edit is None:
        return False
    squash = lambda s: re.sub(r"\s+", "", s)
    old = {squash(row) for row in code.splitlines()}
    return any(len(squash(row)) > 5 and squash(row) in squash(hint) for row in edit.code.splitlines() if squash(row) not in old)


def write_level(level: int, d: Diagnosis, language: str, topic: Optional[BugCategory] = None) -> str:
    """Wording of levels 1 (nudge), 2 (concept) and 3 (location)."""
    entry, facts = MISTAKES[d.mistake], _facts(d, language)
    lang = facts["lang"]
    if level == 1:
        questions = all_filled(entry.ask, facts)
        nudge = first_filled(entry.nudge, facts, "Your program did not do what you expected.")
        nudge += f" {facts['difference']}" if "difference" in facts else ""
        return f"{nudge}\n\nSelf-check questions:\n" + "\n".join(f"- {q}" for q in questions)
    if level == 2:
        evidence = first_filled(entry.evidence, facts)
        text = f"Concept: {CONCEPT_TITLES[topic or entry.category]} ({lang}).\n{_sentence(entry.concept, facts)}"
        return text + (f"\n\nIn your program:\n{evidence}" if evidence else "")
    text = f"Location: Look closely at line {d.line}.\n{first_filled(entry.where, facts, 'Check every value and symbol on this line.')}"
    return text + (f"\n\nIn your last run:\n{facts['seen']}" if "seen" in facts else "")


def write_example(d: Diagnosis, code: str, language: str) -> Optional[dict]:
    """Level 4: the same mistake, and its correction, in a different small program."""
    example = find_example(d.mistake, language, code)
    if example is None:
        return None
    mark = "#" if language == "python" else "//"
    return {
        "code": f"{mark} WITH THE MISTAKE\n{example.wrong}\n\n{mark} CORRECTED\n{example.right}",
        "text": f"Similar example: {example.title}\nThis small program has the same kind of mistake as yours: {MISTAKES[d.mistake].label}.",
        "explanation": (
            f"{example.note}\n\nNow compare it with your program:\n"
            f"- Find the line that differs between the two versions.\n"
            f"- Find the line in your code that plays the same role (start at line {d.line}).\n"
            f"- Make the matching change with your own names, then click Run."
        ),
    }


def write_solution(d: Diagnosis, r: Repair, language: str) -> str:
    """Level 5: what was wrong, what changed, why it works and how it was checked."""
    parts = []
    for number, (found, summary) in enumerate(zip(r.mistakes, r.summaries), 1):
        entry, facts = MISTAKES[found.mistake], _facts(found, language)
        title = f"Problem {number}" if len(r.mistakes) > 1 else "What was wrong"
        evidence = first_filled(entry.evidence, facts, f"{entry.label.capitalize()}.")
        parts.append(f"{title} (line {found.line}): {evidence}\nWhat changed: {summary}\nWhy it works: {_sentence(entry.why, facts)}")
    if r.assumptions:
        parts.append("Please check this choice:\n" + "\n".join(f"- {a}" for a in r.assumptions))
    if r.noticed:
        parts.append("Also corrected, although it causes no error: these calculations did not match your own labels.\n" + "\n".join(f"- {n}" for n in r.noticed))
    if r.checked == "ran" and r.needs_input:
        parts.append("How it was checked: SocraCode ran the corrected program with 1 as the answer to every question, and it finished without an error.")
    elif r.checked == "ran":
        shown = r.output.strip()
        parts.append("How it was checked: SocraCode ran the corrected program and it finished without an error." + (f"\nIt printed:\n{shown[:400]}" if shown else ""))
    elif r.checked == "output":
        parts.append("How it was checked: SocraCode ran the corrected program and with this input it printed exactly the output you expected. Other input was not tested, so check that the change also fits what your program is meant to do.")
    elif r.checked == "compiled":
        parts.append("How it was checked: only the structure of the program was checked. It was not run here, so run it yourself.")
    elif r.checked == "partly":
        parts.append(f"Still open: this fixes the problem above, but the program then stops with another one ({r.remaining_error}). SocraCode can't fix that one with certainty. Apply this fix, run the program and ask for a new hint.")
    elif r.checked == "next":
        parts.append(f"How it was checked: with this change the problem above is gone. The program now stops at another one ({r.remaining_error}).")
    elif r.checked == "input":
        parts.append("How it was checked: the program now starts and asks for input. With 1 as the answer to every question it did not finish, so run it with your own answers. If it stops with an error, ask for a new hint.")
    if r.label_line:
        parts.append(f"There is something else to look at: the result on line {r.label_line} does not match its own label.")
    if r.needs_input:
        asked = "\n".join(f"- {q}" for q in r.questions)
        parts.append("Before you click Run: this program asks for input. Open the Input tab and type one answer per line." + (f" It asks for:\n{asked}" if asked else ""))
    if r.more_problems:
        parts.append("Next step: put this code in the editor and run it. The next problem gets its own hints, from level 1.")
        return "\n\n".join(parts)
    advice = _sentence(MISTAKES[d.mistake].test, _facts(d, language))
    parts.append(f"Try next: {advice or 'Run it with a few other values.'}")
    return "\n\n".join(parts)


def write_no_solution(d: Diagnosis, language: str) -> str:
    """Level 5 when the correct change depends on what the student wants the program to do."""
    entry, facts = MISTAKES[d.mistake], _facts(d, language)
    if "unproven" in facts:
        return (
            "SocraCode found no solution that it can prove, so it shows none.\n\n"
            "It tried many small changes. At least one prints the result you expected, but probably only by luck: "
            "with other values it could be wrong again. Your program may need another idea, not one changed symbol.\n\n"
            f"What is known: {_sentence('Your program printed {actual}. You expected {expected}.', facts)} {facts.get('difference', '')}\n\n"
            "How to go on:\n"
            "- Write down in words the steps that lead to the right result, before you change the code.\n"
            f"- Compare each step with your program, starting at line {d.line}.\n"
            "- Test your change with at least two different examples."
        )
    return (
        "SocraCode can't verify a full fix for this bug, because the right change depends on what you want your program to do.\n\n"
        f"What is wrong (line {d.line}): {first_filled(entry.evidence, facts, entry.label)}\n"
        f"What to decide: {first_filled(entry.where, facts)}\n\n"
        "How to finish it:\n"
        "- Use the corrected version in the level 4 example as your pattern.\n"
        + (
            f"- Add the missing change of `{d.facts.get('var')}` inside the loop, then run your program again.\n"
            if d.mistake == "counter_never_changes"
            else f"- Change line {d.line} and run your program again.\n"
        ) +
        f"- {_sentence(entry.test, facts) or 'Run it with a few other values.'}"
    )
