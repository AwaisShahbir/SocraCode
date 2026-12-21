"""
SocraCode Canonical Hint Templates for Java (Levels 1 to 3).
Rules:
- Level 1 (Nudge): Guiding question prompting code re-reading. NO code, NO names of fixes.
- Level 2 (Concept): Names the computer science concept in Java. NO code.
- Level 3 (Location): Pinpoints problem area and line number. NO corrected code.
"""

from typing import Dict
from app.categories import BugCategory

HINT_TEMPLATES_JAVA: Dict[BugCategory, Dict[int, str]] = {
    BugCategory.SYNTAX_ERROR: {
        1: (
            "The Java compiler stopped while reading the grammar of your file.\n\n"
            "Self-check questions:\n"
            "- Does every regular statement end with the terminator Java requires?\n"
            "- Does every opening brace and parenthesis have a matching closing partner?\n"
            "- Did the line right above the reported line end cleanly?"
        ),
        2: (
            "Concept: Syntax & Grammar Rules (Java).\n"
            "Java enforces strict punctuation rules at compile time: statements end with semicolons, and classes, methods, and control blocks are enclosed in balanced braces.\n\n"
            "Common causes:\n"
            "- Missing semicolon at the end of a statement.\n"
            "- Missing or extra curly brace or parenthesis.\n"
            "- Typo in a control keyword or method signature."
        ),
        3: (
            "Location: Look closely at line {line_number} (and the line directly above it).\n"
            "Check the end of the previous statement for a missing terminator and verify that all delimiters on line {line_number} are properly paired."
        ),
    },
    BugCategory.UNDEFINED_NAME: {
        1: (
            "The Java compiler encountered a symbol it could not locate in the current scope.\n\n"
            "Self-check questions:\n"
            "- Is the name spelled and capitalized identically to where you declared it?\n"
            "- Was this variable declared with a data type before this line?\n"
            "- Is it declared inside another block or method out of reach?"
        ),
        2: (
            "Concept: Variable Declaration & Scope (Java).\n"
            "Java requires every variable, parameter, and method to be declared before use and accessible within the current block scope. Identifier matching is strictly case-sensitive.\n\n"
            "Common causes:\n"
            "- Spelling or capitalization typo in a variable or method name.\n"
            "- Missing type declaration before first use.\n"
            "- Accessing a block-local variable after its closing brace."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "The compiler cannot find the symbol '{undefined_name}'. Scan upward to confirm its declaration, exact spelling, and block scope."
        ),
    },
    BugCategory.TYPE_ERROR: {
        1: (
            "The data types involved in an assignment, comparison, or method call do not match.\n\n"
            "Self-check questions:\n"
            "- What exact type was declared for the variable receiving this value?\n"
            "- What type does the right-hand side expression actually produce?\n"
            "- Is a conversion or different data type needed?"
        ),
        2: (
            "Concept: Static Type Safety (Java).\n"
            "Java checks types at compile time and refuses assignments or calls that could silently lose precision or mix incompatible categories.\n\n"
            "Common causes:\n"
            "- Assigning text to a numeric variable or vice versa.\n"
            "- Assigning a floating-point result to an integer variable without conversion.\n"
            "- Passing arguments of the wrong type to a method."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Compare the expected type of the target variable or parameter against the value being supplied here."
        ),
    },
    BugCategory.INDEX_OUT_OF_RANGE: {
        1: (
            "Your program tried to read or write an array position that does not exist.\n\n"
            "Self-check questions:\n"
            "- How many elements are in the array?\n"
            "- Since Java arrays start at index 0, what is the last valid index?\n"
            "- Could your loop condition allow index to equal the array length?"
        ),
        2: (
            "Concept: Array Bounds & Zero-Based Indexing (Java).\n"
            "For an array of length N, valid indices are 0 through N - 1. Accessing index N or a negative index immediately raises an ArrayIndexOutOfBoundsException.\n\n"
            "Common causes:\n"
            "- Using less-than-or-equal against length in a loop condition.\n"
            "- Adding an offset to the index near the final iteration.\n"
            "- Indexing into an empty array without checking length."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Check the index expression and any loop condition controlling it. Ensure every index stays strictly between 0 and length - 1."
        ),
    },
    BugCategory.WRONG_OPERATOR: {
        1: (
            "Check the operator used in your conditional or calculation carefully.\n\n"
            "Self-check questions:\n"
            "- Are you comparing two values or accidentally assigning one?\n"
            "- Does the comparison direction match what you want to keep or skip?\n"
            "- For Strings, are you comparing content properly rather than object references?"
        ),
        2: (
            "Concept: Boolean Expressions & Comparison Operators (Java).\n"
            "In Java, double equals compares primitive equality while single equals assigns. Flipping a relational operator reverses branch execution.\n\n"
            "Common causes:\n"
            "- Wrong comparison direction (greater-than instead of less-than).\n"
            "- Single equals inside a condition.\n"
            "- Invalid operand types for a binary operator."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Inspect the relational, equality, or logical operator here and trace a simple test case by hand."
        ),
    },
    BugCategory.MISSING_RETURN: {
        1: (
            "A non-void method can finish running without handing back a result.\n\n"
            "Self-check questions:\n"
            "- What type did you promise this method would send back?\n"
            "- Does every possible branch (including else paths) produce a result?\n"
            "- Could a final statement be commented out or missing at the end?"
        ),
        2: (
            "Concept: Method Return Contracts (Java).\n"
            "Every non-void Java method must guarantee that a value matching its declared signature is delivered along every possible control-flow path.\n\n"
            "Common causes:\n"
            "- Missing fallback result after a conditional branch.\n"
            "- Computing a local result without passing it back.\n"
            "- Printing a result instead of handing it back to the caller."
        ),
        3: (
            "Location: Look closely at line {line_number} and the closing brace of your method.\n"
            "Trace all conditional branches to make sure none can reach the end without providing the declared value."
        ),
    },
    BugCategory.LOOP_BOUNDARY: {
        1: (
            "Your loop failed to terminate within the allowed time.\n\n"
            "Self-check questions:\n"
            "- What variable controls whether the loop keeps running?\n"
            "- Does that variable change toward the exit condition on every pass?\n"
            "- Could an inner condition prevent the update from running?"
        ),
        2: (
            "Concept: Iteration Progress & Loop Termination (Java).\n"
            "Every loop must maintain a clear exit condition and update its state variable on each iteration so it is guaranteed to stop.\n\n"
            "Common causes:\n"
            "- Forgetting to increment or decrement the loop variable.\n"
            "- Updating the variable in the wrong direction.\n"
            "- Using a condition that never turns false."
        ),
        3: (
            "Location: Look closely at line {line_number}, where the loop begins.\n"
            "Trace the loop variable for 3 iterations by hand to verify it steadily approaches the exit condition."
        ),
    },
    BugCategory.WRONG_VARIABLE: {
        1: (
            "Verify that every identifier in this statement refers to the variable you meant.\n\n"
            "Self-check questions:\n"
            "- Are you modifying an accumulator or accidentally modifying a counter?\n"
            "- Could a local variable shadow a parameter or field with a similar name?\n"
            "- Are the right variables being printed or handed back?"
        ),
        2: (
            "Concept: Variable Shadowing & Identifier Resolution (Java).\n"
            "Mixing up two declared variables of the same type compiles cleanly with no error message, causing subtle logic bugs.\n\n"
            "Common causes:\n"
            "- Using a loop index instead of the array element.\n"
            "- Reading a field or outer variable instead of a method parameter.\n"
            "- Updating a temporary variable instead of the final result variable."
        ),
        3: (
            "Location: Look closely at line {line_number}.\n"
            "Compare each variable name on this line against your declarations to ensure every read and write targets the intended identifier."
        ),
    },
}


def get_template_java(category: BugCategory, level: int) -> str:
    category_templates = HINT_TEMPLATES_JAVA.get(category, HINT_TEMPLATES_JAVA[BugCategory.SYNTAX_ERROR])
    return category_templates.get(level, category_templates[1])
