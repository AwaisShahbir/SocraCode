"""
SocraCode Canonical Hint Templates for Python (Levels 1 to 3).
Rules:
- Level 1 (Nudge): Guiding question prompting code re-reading. NO code, NO names of fixes.
- Level 2 (Concept): Names the computer science concept. NO code.
- Level 3 (Location): Pinpoints problem area and line number. NO corrected code.
"""

from typing import Dict
from app.categories import BugCategory


# Templates indexed by: (BugCategory, Level)
HINT_TEMPLATES_PYTHON: Dict[BugCategory, Dict[int, str]] = {
    BugCategory.SYNTAX_ERROR: {
        1: (
            "Your program could not be parsed before running, which usually means a small punctuation or structure mismatch.\n\n"
            "Self-check questions:\n"
            "- Does every opening parenthesis, bracket, and quote have a matching closing pair?\n"
            "- Do all block headers end with the punctuation Python expects before an indented block?\n"
            "- Did the line right before the error finish completely?"
        ),
        2: (
            "Concept: Syntax & Grammar Rules (Python).\n"
            "Python checks the structure of your entire file before executing a single line. "
            "Header statements introduce an indented suite and require terminating colons, and delimiters must nest in proper order.\n\n"
            "Common causes:\n"
            "- Missing colon at the end of a conditional, loop, or function header.\n"
            "- Unclosed parenthesis, bracket, or string literal on the same or previous line.\n"
            "- Inconsistent indentation between sibling statements."
        ),
        3: (
            "Location: Look closely at line {line_number} (and the line right before it).\n"
            "Inspect the ending of the statement and verify that every opening symbol on those lines has a matching closing partner. "
            "Python often reports a syntax issue on the line immediately after the missing symbol."
        ),
    },
    BugCategory.UNDEFINED_NAME: {
        1: (
            "Python tried to read a name it does not recognize in the current scope.\n\n"
            "Self-check questions:\n"
            "- Is every variable or function name spelled identically to where you first created it (including uppercase/lowercase)?\n"
            "- Is the value assigned before the line where you try to read it?\n"
            "- Could it be defined inside another function instead of the current scope?"
        ),
        2: (
            "Concept: Variable Scope & Name Resolution (Python).\n"
            "Every identifier must be bound to a value or defined before evaluation. Python is case-sensitive, so even a single swapped letter creates a completely different name.\n\n"
            "Common causes:\n"
            "- Typo or capitalization mismatch in a variable or function name.\n"
            "- Reading a variable before its assignment line runs.\n"
            "- Referencing a local variable from outside the function where it lives."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "The identifier '{undefined_name}' is referenced here before Python knows what value it holds. "
            "Scan upward from line {line_number} to confirm its exact spelling and check that its assignment runs before this line."
        ),
    },
    BugCategory.TYPE_ERROR: {
        1: (
            "An operation received values whose data types do not work together directly.\n\n"
            "Self-check questions:\n"
            "- What type does each variable hold right before this step (number, text, list, or None)?\n"
            "- Are you trying to combine text with a number, or index something that is not a sequence?\n"
            "- Did an earlier helper function unexpectedly give back None?"
        ),
        2: (
            "Concept: Data Types & Operation Compatibility (Python).\n"
            "Operators and built-in functions behave differently depending on operand types. Combining incompatible types raises a type error instead of guessing a conversion.\n\n"
            "Common causes:\n"
            "- Concatenating text with a numeric value without converting first.\n"
            "- Calling a sequence operation on an integer or None value.\n"
            "- Passing the wrong number or kind of arguments to a function."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Trace the value of each variable entering this expression. Verify that both sides of the operator or function call share compatible types before executing it."
        ),
    },
    BugCategory.INDEX_OUT_OF_RANGE: {
        1: (
            "Your code asked for a position that does not exist inside a sequence.\n\n"
            "Self-check questions:\n"
            "- How many items are in the collection when this step runs?\n"
            "- Remember indexing starts at 0: what is the very last valid position?\n"
            "- Could your loop run one iteration too far?"
        ),
        2: (
            "Concept: Zero-Based Indexing & Sequence Bounds (Python).\n"
            "In Python, a sequence of length N has valid positions from 0 through N - 1. Asking for position N always steps one slot past the end.\n\n"
            "Common causes:\n"
            "- Off-by-one loop stop value going up to and including the length.\n"
            "- Accessing a fixed position on an empty or shorter list.\n"
            "- Adding an offset to the current index near the end of the loop."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Check the index expression and the loop bounds feeding this access. Confirm the highest index produced is strictly less than the length of the collection."
        ),
    },
    BugCategory.WRONG_OPERATOR: {
        1: (
            "Read your condition or arithmetic expression aloud to check whether it says what you truly mean.\n\n"
            "Self-check questions:\n"
            "- Under what exact inputs should this branch run versus be skipped?\n"
            "- Are you testing equality rather than performing assignment?\n"
            "- Could a divisor reach zero or a comparison direction be flipped?"
        ),
        2: (
            "Concept: Conditional Logic & Operators (Python).\n"
            "Small operator differences completely invert program logic. Double equals tests whether two values match, while single equals assigns a value.\n\n"
            "Common causes:\n"
            "- Reversed relational direction (greater-than instead of less-than).\n"
            "- Using single equals inside a condition.\n"
            "- Dividing without guarding against a zero denominator."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Inspect each operator in this statement or condition. Test a simple concrete input mentally to confirm the branch or calculation behaves as intended."
        ),
    },
    BugCategory.MISSING_RETURN: {
        1: (
            "Your function computes a result internally, yet the caller does not receive it.\n\n"
            "Self-check questions:\n"
            "- How does a calculated value travel back from a function to the code that called it?\n"
            "- Do all branches inside the function finish with an explicit result?\n"
            "- Are you printing a value when the caller actually expects it to be passed back?"
        ),
        2: (
            "Concept: Functions & Return Values (Python).\n"
            "When a Python function reaches the end of its body without explicitly passing a value back, it implicitly evaluates to None.\n\n"
            "Common causes:\n"
            "- Assigning the answer to a local variable and forgetting to send it back.\n"
            "- Commenting out or indenting the final statement inside only one branch.\n"
            "- Confusing screen output with returning a value."
        ),
        3: (
            "Location: Look closely at line {line_number} and the end of your function body.\n"
            "Trace every branch from top to bottom and verify that the computed result is explicitly passed back to the caller on every path."
        ),
    },
    BugCategory.LOOP_BOUNDARY: {
        1: (
            "Your loop took longer than allowed and had to be stopped.\n\n"
            "Self-check questions:\n"
            "- What condition is supposed to end this loop?\n"
            "- Which variable changes on every single iteration to move closer to stopping?\n"
            "- Is it possible for the loop to skip right past its stopping value?"
        ),
        2: (
            "Concept: Iteration Progress & Termination (Python).\n"
            "Every conditional loop needs a state variable that moves monotonically toward the exit condition. If that state never updates, the program runs forever.\n\n"
            "Common causes:\n"
            "- Forgetting to update the counter inside the loop body.\n"
            "- Updating the counter in the wrong direction (moving away from the exit condition).\n"
            "- Putting the update inside a branch that is not always reached."
        ),
        3: (
            "Location: Look closely at line {line_number}, where the loop begins.\n"
            "Trace the loop variable across 3 iterations by hand and confirm that the stopping condition will definitely become false."
        ),
    },
    BugCategory.WRONG_VARIABLE: {
        1: (
            "One of your calculations appears to read or update a different variable than intended.\n\n"
            "Self-check questions:\n"
            "- Trace the exact variable names inside your loop or expression one by one.\n"
            "- Are you updating the accumulator variable or accidentally overwriting a loop counter?\n"
            "- Do any outer variables share a similar name with a local variable?"
        ),
        2: (
            "Concept: Identifier Binding & Variable Shadowing (Python).\n"
            "When two variables exist in nearby scopes or have similar names, referencing the wrong one compiles and runs without crashing—while quietly producing wrong results.\n\n"
            "Common causes:\n"
            "- Using an index variable instead of the element stored at that index.\n"
            "- Modifying a global/outer variable instead of the parameter.\n"
            "- Swapping two similarly named accumulators."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Check each identifier referenced on this line against the variable list you declared above it. Confirm every read and write targets the exact variable you meant."
        ),
    },
}


def get_template(category: BugCategory, level: int, language: str = "python") -> str:
    """Retrieve raw template for category, level, and language."""
    norm = language.lower().strip()
    if norm == "java":
        from app.hints.templates_java import get_template_java
        return get_template_java(category, level)
    elif norm in ("cpp", "c++"):
        from app.hints.templates_cpp import get_template_cpp
        return get_template_cpp(category, level)

    category_templates = HINT_TEMPLATES_PYTHON.get(category, HINT_TEMPLATES_PYTHON[BugCategory.SYNTAX_ERROR])
    return category_templates.get(
        level,
        "Review your code structure and logic carefully. What does the current line of code expect?",
    )
