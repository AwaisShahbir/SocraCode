# SocraCode: Bug Taxonomy & Dataset Generation Strategy

SocraCode does not use any third-party pre-trained models or commercial LLMs. Classification models must be trained from scratch on synthetic datasets generated via deterministic bug injection into clean reference programs.

---

## 1. The 8 Shared Bug Categories

| ID | Category Name | Description | Example Pattern |
|---|---|---|---|
| `syntax_error` | Syntax Error | Missing colons, unbalanced brackets/parentheses, bad indentation. | `for i in range(10)` (missing `:`) |
| `undefined_name` | Undefined Name / Variable | Using a variable or function name before declaration or typo in identifier. | `total = toatl + 1` |
| `type_error` | Type Incompatibility | Incompatible operand types or invalid operations on types. | `'Count: ' + 5` |
| `index_out_of_range` | Index / Off-by-One | Array/list indexing past bounds or off-by-one loop limits. | `items[len(items)]` |
| `wrong_operator` | Wrong Operator / Condition | Incorrect comparison (`>` instead of `<`), assignment in condition (`=` vs `==`). | `if score = 100:` |
| `missing_return` | Missing Return Value | Function computes a result but fails to return it, yielding `None`. | `def add(a, b): res = a + b` |
| `loop_boundary` | Loop Boundary / Infinite Loop | While loops without progress steps, incorrect increment or range steps. | `while i < n: print(i)` (no increment) |
| `wrong_variable` | Variable Shadowing / Misuse | Passing or using the wrong variable in a calculation or loop. | `for x in row: total += y` |

---

## 2. Dataset Generation Mechanics

The classifier (`ml/scripts/train.py`) learns from programs that were really run.

1. **Programs**: 122 correct beginner programs in Python, Java and C++ (`ml/data/programs/`).
2. **Errors** (`ml/scripts/error_data.py`): each program is damaged the way beginners do it (missing punctuation, misspelled names, wrong kinds of values, positions past the end, missing `return`, loops that never end) and run. The messages are the ones Python, `javac`, Java and `g++` print. Endless loops are labelled without waiting for them.
3. **Wrong results**: programs with one damaged calculation. They have no message. The model sees which edits the repair ranker suspects.
4. **Evaluation**: 5-fold cross-validation grouped by program, so no version of a test program is ever seen in training. The final model is trained on all programs.

| Measured on programs the model never saw (2209 examples) | Our network | Random forest |
|---|---|---|
| Accuracy | 87% | 86% |
| Macro F1 | 88% | 87% |

- Errors: 99%. Wrong results: 77%. Always answering the most common category would give 22%.
- When the model is confident enough to be used (83% of the cases), it is right in 93%.
- Hand-written held-out cases (`ml/data/heldout/heldout_cases.json`, 24 cases): 71%.

**Limits.** The damage is made by a script with a fixed set of mistakes, so the score on errors is higher than real student programs will give. The hand-written cases are the better guide. Earlier versions reported 100%. That was wrong: training and test shared the same 12 programs, and the held-out messages for wrong results described the mistake itself. Those messages are now left out.

`ml/scripts/generate_bugs.py` and `ml/data/raw/` belong to the earlier version and are no longer used for training.

---

## Repair ranker (`ml/scripts/train_ranker.py`)

Our own small network (one hidden layer of 32, trained from scratch) that orders possible small repairs for programs that print the wrong result.

- **Data**: 122 correct beginner programs in `ml/data/programs/`, broken in 1224 ways. Each broken version has about 20 possible edits, one of which is right.
- **Evaluation**: 5-fold cross-validation grouped by program, so test programs are never seen in training.

| Right edit ranked | Our network | Logistic regression | Random order |
|---|---|---|---|
| First | 52% | 36% | 7% |
| In the first 3 | 72% | 57% | 20% |
| In the first 5 | 79% | 70% | 34% |

The ranking only decides which edits are tried first. An edit is used only if running it prints the expected output. The programs and mistakes are synthetic, so real student programs may score lower.
