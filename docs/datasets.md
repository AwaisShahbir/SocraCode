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

Synthetic buggy programs are synthesized across **Python, Java, and C++** covering all 8 canonical bug categories (`ml/scripts/generate_bugs.py`):
1. **Source Corpus (`ml/data/raw/`)**: Correct implementations of introductory algorithms (`find_max`, `linear_search`, `sum_list`, `binary_search`) across Python, Java, and C++ (12 seed files).
2. **Balanced 8-Category Mutators**:
   - `syntax_error`: Missing colons (Python) or semicolons (Java/C++).
   - `undefined_name`: Identifier typos across assignment and return statements.
   - `type_error`: Incompatible string/integer operations or mismatched declarations.
   - `index_out_of_range`: Off-by-one `range(len(...)+1)`, `<=`, or out-of-bounds subscripting.
   - `wrong_operator`: Inverted comparison operators (`>`/`<`, `==`/`!=`, `<=`/`>=`).
   - `missing_return`: Commented-out return statements in value-returning functions.
   - `loop_boundary`: Infinite `while True` / `while (true)` mutations and stripped loop updates.
   - `wrong_variable`: Swapped declared scalar/index variables in assignments and returns.
3. **Data Splitting & Held-Out Evaluation**:
   - **Training / Validation Set**: 2,400 balanced synthetic samples (80/20 split in `ml/scripts/train.py`).
   - **Held-out Test Set (`ml/data/heldout/heldout_cases.json`)**: 24 hand-crafted course-style snippets (8 categories x 3 languages) never used in training.
   - **Metrics (`ml/data/generated/model_metrics.json`)**: Reports synthetic test accuracy, macro precision/recall/F1, 8x8 confusion matrix, and held-out accuracy for both the scratch PyTorch NN and Scikit-learn Random Forest baseline.
