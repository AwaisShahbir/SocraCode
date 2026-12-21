"""
SocraCode Canonical Hint Templates for C++ (Levels 1 to 3).
Rules:
- Level 1 (Nudge): Guiding question prompting code re-reading. NO code, NO names of fixes.
- Level 2 (Concept): Names the computer science concept in C++. NO code.
- Level 3 (Location): Pinpoints problem area and line number. NO corrected code.
"""

from typing import Dict
from app.categories import BugCategory

HINT_TEMPLATES_CPP: Dict[BugCategory, Dict[int, str]] = {
    BugCategory.SYNTAX_ERROR: {
        1: (
            "The C++ compiler stopped because of a punctuation, operator, or block-structure mismatch.\n\n"
            "Self-check questions:\n"
            "- Does every regular statement end with the terminator C++ requires?\n"
            "- Are all curly braces, parentheses, and stream operators paired without empty gaps?\n"
            "- Did the line right before the error finish completely?"
        ),
        2: (
            "Concept: Syntax & Grammar Rules (C++).\n"
            "C++ requires every statement to end with a semicolon, blocks to be enclosed in matched braces, and chained stream operators to have a valid variable or expression between each pair.\n\n"
            "Common causes:\n"
            "- Missing semicolon at the end of a statement (often reported on the next line).\n"
            "- Missing variable or expression inside a chained input/output stream.\n"
            "- Unmatched brace, parenthesis, or quote."
        ),
        3: (
            "Location: Look closely at line {line_number} (and the line directly above it).\n"
            "Inspect the ending of the preceding line for a missing terminator, and check line {line_number} for any empty gap between stream operators or unmatched delimiters."
        ),
    },
    BugCategory.UNDEFINED_NAME: {
        1: (
            "The C++ compiler saw a name that is not declared in the current scope.\n\n"
            "Self-check questions:\n"
            "- Is the variable, function, or type spelled and capitalized identically to its declaration?\n"
            "- Is it declared above this line (C++ reads top-to-bottom)?\n"
            "- Is the required standard library header included?"
        ),
        2: (
            "Concept: Identifier Scope & Declaration (C++).\n"
            "In C++, every identifier must be declared before its first point of use and be visible inside the current scope or namespace.\n\n"
            "Common causes:\n"
            "- Spelling or capitalization typo in a variable name.\n"
            "- Using a variable declared inside another block or function.\n"
            "- Missing standard header or namespace qualifier."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "The compiler reports that '{undefined_name}' was not declared in this scope. Scan upward from line {line_number} to check its declaration and exact spelling."
        ),
    },
    BugCategory.TYPE_ERROR: {
        1: (
            "Two values in this expression or assignment have incompatible C++ types.\n\n"
            "Self-check questions:\n"
            "- What type was declared for the target variable or parameter?\n"
            "- What type is being assigned or combined with it?\n"
            "- Does this operation need explicit conversion?"
        ),
        2: (
            "Concept: Static Type Checking & Conversions (C++).\n"
            "C++ enforces strict type compatibility on assignments, operators, and function calls at compile time.\n\n"
            "Common causes:\n"
            "- Assigning text literals to numeric variables.\n"
            "- Combining incompatible operand types without casting.\n"
            "- Mismatched argument types in a function call."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Compare the expected type on the left-hand side against the expression type being supplied on the right-hand side."
        ),
    },
    BugCategory.INDEX_OUT_OF_RANGE: {
        1: (
            "Your code accessed a position outside the valid bounds of an array or vector.\n\n"
            "Self-check questions:\n"
            "- How many elements does the array or vector contain?\n"
            "- Since C++ indices start at 0, what is the last valid index?\n"
            "- Could your loop condition run up to and include the container size?"
        ),
        2: (
            "Concept: Buffer Bounds & Memory Safety (C++).\n"
            "Valid indices for a container of size N are 0 through N - 1. Accessing index N causes undefined behavior or a segmentation fault.\n\n"
            "Common causes:\n"
            "- Using less-than-or-equal against size in a loop header.\n"
            "- Offset indexing that steps past the end of the array.\n"
            "- Reading from an empty vector or uninitialized pointer."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Inspect the subscript expression and loop condition bounds. Confirm every accessed index stays strictly less than the container size."
        ),
    },
    BugCategory.WRONG_OPERATOR: {
        1: (
            "Check each operator in your condition or expression carefully.\n\n"
            "Self-check questions:\n"
            "- Are you testing equality rather than assigning a value?\n"
            "- Does the comparison direction match your intended condition?\n"
            "- Are you using the correct arithmetic operator for each step?"
        ),
        2: (
            "Concept: Relational & Logical Operators (C++).\n"
            "In C++, double equals tests equality while single equals performs assignment—even inside an if condition—which compiles silently and breaks logic.\n\n"
            "Common causes:\n"
            "- Single equals inside a conditional check.\n"
            "- Flipped comparison direction.\n"
            "- Invalid operand types for a chosen operator."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Check the operator used here and trace a simple concrete pair of numbers by hand to confirm it matches your intended logic."
        ),
    },
    BugCategory.MISSING_RETURN: {
        1: (
            "A non-void C++ function can finish without supplying a result value.\n\n"
            "Self-check questions:\n"
            "- What type did you declare in the function signature?\n"
            "- Does every execution branch supply a result of that type?\n"
            "- Is the final statement commented out or missing before the closing brace?"
        ),
        2: (
            "Concept: Function Return Values (C++).\n"
            "Every non-void C++ function must pass back a value of its declared type along all execution paths, otherwise behavior is undefined.\n\n"
            "Common causes:\n"
            "- Forgetting to pass back the computed local variable.\n"
            "- Only handing back a value inside an if branch without an else path.\n"
            "- Printing the result instead of passing it back."
        ),
        3: (
            "Location: Look closely at line {line_number} and the closing brace of your function.\n"
            "Trace every branch to confirm none reaches the end without passing back the declared value."
        ),
    },
    BugCategory.LOOP_BOUNDARY: {
        1: (
            "Your loop ran past the allowed time limit and was stopped.\n\n"
            "Self-check questions:\n"
            "- What condition is supposed to stop the loop?\n"
            "- Which variable changes on each iteration to move toward stopping?\n"
            "- Could the loop update be missing or moving in the wrong direction?"
        ),
        2: (
            "Concept: Iteration Invariant & Loop Termination (C++).\n"
            "Every loop must make steady progress toward making its condition false; otherwise execution hangs until the sandbox timeout kills it.\n\n"
            "Common causes:\n"
            "- Missing counter increment or decrement in the loop body.\n"
            "- Updating the variable away from the exit bound.\n"
            "- Condition that always evaluates to true."
        ),
        3: (
            "Location: Look closely at line {line_number}, where the loop begins.\n"
            "Trace the loop variable across 3 iterations by hand and verify it moves toward termination."
        ),
    },
    BugCategory.WRONG_VARIABLE: {
        1: (
            "Double-check every variable name inside your loop or expression.\n\n"
            "Self-check questions:\n"
            "- Are you modifying the accumulator or accidentally modifying a counter?\n"
            "- Could a local variable shadow an outer variable with a similar name?\n"
            "- Are the intended variables being passed into output or calculations?"
        ),
        2: (
            "Concept: Variable Shadowing & Name Lookup (C++).\n"
            "Using the wrong declared identifier compiles cleanly without warnings while quietly corrupting your program's calculation.\n\n"
            "Common causes:\n"
            "- Adding an index instead of the array value at that index.\n"
            "- Reading an uninitialized or outer variable instead of the local parameter.\n"
            "- Swapping two similarly named variables."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Verify every identifier referenced on this line against the variables declared earlier in your function."
        ),
    },
}


def get_template_cpp(category: BugCategory, level: int) -> str:
    category_templates = HINT_TEMPLATES_CPP.get(category, HINT_TEMPLATES_CPP[BugCategory.SYNTAX_ERROR])
    return category_templates.get(level, category_templates[1])
