# Evaluation

Written by `ml/scripts/evaluate.py` on 2026-12-29. Do not edit by hand; run the script again.

## 1. The complete tutor

36 small programs, written by hand for this test and never used for training. Each has one mistake. The wrong version is run in the sandbox and sent to the server, and all five hints are opened.

| Programs | Right category | Right line | Level 5 program works |
| --- | --- | --- | --- |
| Python | 14 of 14 (100%) | 10 of 14 (71%) | 13 of 14 (93%) |
| With an error message | 26 of 26 (100%) | 18 of 26 (69%) | 25 of 26 (96%) |
| Wrong result, no error | 10 of 10 (100%) | 7 of 10 (70%) | 7 of 10 (70%) |
| Java | 11 of 11 (100%) | 7 of 11 (64%) | 9 of 11 (82%) |
| C++ | 11 of 11 (100%) | 8 of 11 (73%) | 10 of 11 (91%) |
| All | 36 of 36 (100%) | 25 of 36 (69%) | 32 of 36 (89%) |

"Works" means: the corrected program was run and prints exactly what the right version prints. "Right line" is strict: only the line that was damaged counts, also when the hint points to the line where the mistake shows.

**First run (2026-12-23), before anything was changed because of these programs: right category 35 of 36 (97%), right line 26 of 36 (72%), level 5 works 28 of 36 (78%), leaks 0 of 108.** Quote these numbers. Afterwards four general weaknesses were repaired (missing `return` in C++, misspelled standard names, a missing quote before `<<`, counting down from `len(list)`) and two guesses at level 5 were corrected (a loop step of 1 without a reason, a missing space when text is closed), so the table above is no longer a test with unknown programs. The next honest number needs new ones.

**Leak rate of levels 1 to 3: 0 of 108 (0%).** A leak is a hint that contains the corrected line. The target is zero.
Level 4 showed an example for 36 of 36 (100%) programs. It contained the student's own corrected line in 2 of 36 (6%).

### What went wrong

| Language | Program | Real category | Answered | Line real / answered | Level 5 works |
| --- | --- | --- | --- | --- | --- |
| python | Vowel counter | undefined_name | undefined_name | 2 / 5 | yes |
| python | Compare neighbours | index_out_of_range | index_out_of_range | 3 / 4 | yes |
| python | Area of a room | missing_return | missing_return | 3 / 1 | yes |
| python | Average weight | wrong_variable | wrong_variable | 4 / 3 | no fix shown |
| java | Print the week | index_out_of_range | index_out_of_range | 4 / 5 | yes |
| java | Cube | missing_return | missing_return | 4 / 2 | yes |
| java | Halving | loop_boundary | loop_boundary | 6 / 5 | no fix shown |
| java | Longest word | wrong_variable | wrong_variable | 7 / 6 | no fix shown |
| cpp | Bus stops | index_out_of_range | index_out_of_range | 8 / 9 | yes |
| cpp | Bigger number | missing_return | missing_return | 6 / 4 | yes |
| cpp | Highest score | wrong_variable | wrong_variable | 9 / 7 | no fix shown |

## 2. The trained classifier alone

5-fold cross-validation on 2209 examples made from 122 programs. A program used for testing, and every damaged version of it, is never seen in training.

|  | Accuracy | Macro precision | Macro recall | Macro F1 |
| --- | --- | --- | --- | --- |
| Our network | 87% | 89% | 89% | 89% |
| Random forest (baseline) | 86% | 88% | 85% | 86% |

Always answering the most common category would give 22%. On errors the network reaches 99%, on wrong results 77%. It is confident enough to be used in 82% of the cases, and then right in 94%. On the 24 hand-written code pieces in `heldout_cases.json` it reaches 71%.

### Python

Accuracy 87%

| Category | Examples | Precision | Recall |
| --- | --- | --- | --- |
| syntax_error | 288 | 100% | 100% |
| undefined_name | 326 | 99% | 100% |
| type_error | 90 | 100% | 100% |
| index_out_of_range | 21 | 100% | 100% |
| wrong_operator | 390 | 75% | 81% |
| missing_return | 123 | 95% | 98% |
| loop_boundary | 148 | 72% | 64% |
| wrong_variable | 359 | 77% | 74% |

| Really / answered | syntax_error | undefined_name | type_error | index_out_of_range | wrong_operator | missing_return | loop_boundary | wrong_variable |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| syntax_error | 288 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| undefined_name | 1 | 325 | 0 | 0 | 0 | 0 | 0 | 0 |
| type_error | 0 | 0 | 90 | 0 | 0 | 0 | 0 | 0 |
| index_out_of_range | 0 | 0 | 0 | 21 | 0 | 0 | 0 | 0 |
| wrong_operator | 0 | 0 | 0 | 0 | 315 | 4 | 15 | 56 |
| missing_return | 0 | 1 | 0 | 0 | 1 | 121 | 0 | 0 |
| loop_boundary | 0 | 1 | 0 | 0 | 30 | 2 | 94 | 21 |
| wrong_variable | 0 | 0 | 0 | 0 | 74 | 0 | 21 | 264 |

### Java

Accuracy 87%

| Category | Examples | Precision | Recall |
| --- | --- | --- | --- |
| syntax_error | 54 | 93% | 100% |
| undefined_name | 63 | 100% | 95% |
| type_error | 24 | 100% | 96% |
| index_out_of_range | 4 | 100% | 75% |
| wrong_operator | 51 | 89% | 78% |
| missing_return | 13 | 100% | 100% |
| loop_boundary | 14 | 35% | 50% |
| wrong_variable | 52 | 72% | 73% |

| Really / answered | syntax_error | undefined_name | type_error | index_out_of_range | wrong_operator | missing_return | loop_boundary | wrong_variable |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| syntax_error | 54 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| undefined_name | 3 | 60 | 0 | 0 | 0 | 0 | 0 | 0 |
| type_error | 0 | 0 | 23 | 0 | 1 | 0 | 0 | 0 |
| index_out_of_range | 1 | 0 | 0 | 3 | 0 | 0 | 0 | 0 |
| wrong_operator | 0 | 0 | 0 | 0 | 40 | 0 | 3 | 8 |
| missing_return | 0 | 0 | 0 | 0 | 0 | 13 | 0 | 0 |
| loop_boundary | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 7 |
| wrong_variable | 0 | 0 | 0 | 0 | 4 | 0 | 10 | 38 |

### C++

Accuracy 89%

| Category | Examples | Precision | Recall |
| --- | --- | --- | --- |
| syntax_error | 40 | 100% | 98% |
| undefined_name | 47 | 100% | 100% |
| type_error | 16 | 94% | 94% |
| index_out_of_range | 0 | - | - |
| wrong_operator | 34 | 84% | 91% |
| missing_return | 0 | - | - |
| loop_boundary | 13 | 50% | 62% |
| wrong_variable | 39 | 85% | 74% |

| Really / answered | syntax_error | undefined_name | type_error | index_out_of_range | wrong_operator | missing_return | loop_boundary | wrong_variable |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| syntax_error | 39 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| undefined_name | 0 | 47 | 0 | 0 | 0 | 0 | 0 | 0 |
| type_error | 0 | 0 | 15 | 0 | 1 | 0 | 0 | 0 |
| index_out_of_range | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wrong_operator | 0 | 0 | 0 | 0 | 31 | 0 | 2 | 1 |
| missing_return | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| loop_boundary | 0 | 0 | 0 | 0 | 1 | 0 | 8 | 4 |
| wrong_variable | 0 | 0 | 0 | 0 | 4 | 0 | 6 | 29 |

## 3. The repair ranker

It orders the possible small changes for a program with a wrong result. Right change in the first 3: 72% (logistic regression 54%, random order 18%).

## Limits

- The test programs are short, have one mistake each, and were written by the developers. Real student programs are longer and messier, so expect lower numbers.
- The training mistakes are made by a script. The classifier's score on errors is therefore too good to expect in practice.
- 36 programs are few: one program more or less changes a result by 3 percentage points, and more within one language.
- Whether the hints help people learn is not measured here. That needs a study with real students.
