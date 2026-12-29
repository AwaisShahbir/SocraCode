# User study: plan and results

**Status: not done yet.** The results tables are empty on purpose. Fill them only with what you really measured.

Two questions:

1. Can beginners use SocraCode without help?
2. Do the hints help them find bugs themselves, instead of just taking the solution?

## 1. Expert review (2 classmates, 45 minutes each)

Each reviewer works alone through: sign up, run a program with a bug, open hints 1 to 5, mark as fixed, open the progress page, join a class. For every problem they note one line.

Severity: 0 no problem, 1 cosmetic, 2 small, 3 big, 4 must be fixed before use.

| Nielsen's rule | Problem found | Where | Severity | Fixed? |
|---|---|---|---|---|
| 1 Shows what is going on | | | | |
| 2 Speaks the user's language | | | | |
| 3 Easy to undo and leave | | | | |
| 4 Consistent | | | | |
| 5 Prevents errors | | | | |
| 6 Recognise instead of remember | | | | |
| 7 Quick for experienced users | | | | |
| 8 No unneeded content | | | | |
| 9 Helps with errors | | | | |
| 10 Help is there | | | | |

## 2. Think-aloud (3 to 5 students, 30 minutes each)

Say: "Please say aloud what you are thinking. We test the site, not you. You can stop at any time." Do not help unless someone is stuck for 3 minutes. Write down where they stop, what they misunderstand and what they say.

## 3. Main study (10 to 15 students, 40 minutes each)

**Before:** explain what is stored, get written consent, give each person a number (P1, P2, ...) and never write names in this file. Ask your supervisor whether the university needs an ethics approval.

**Design:** everyone solves four programs with bugs, two with SocraCode and two without (only the editor and the error message). Half start with SocraCode, half without, so that practice does not favour one side.

| Program | Language | Mistake |
|---|---|---|
| A | Python | Name written differently from where it was created |
| B | Python | Loop goes one step too far |
| C | the student's choice | Wrong comparison, no error message |
| D | the student's choice | Function does not return its result |

The programs, task cards, order and answers are in `docs/user-study/`.

Group 1: A and C with SocraCode, B and D without. Group 2: the other way round. Stop each program after 8 minutes.

**What the app records by itself** (instructor dashboard, CSV export): time to fix, hints used, level reached, solved or not. The database also keeps whether the website or VS Code was used. Use a stopwatch for all four programs, because the app only starts counting after the first run with a problem.

**After the tasks:** the questionnaire and the quiz below.

### Questionnaire (System Usability Scale)

1 = strongly disagree, 5 = strongly agree.

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

Score of one person: for questions 1, 3, 5, 7, 9 take the answer minus 1. For 2, 4, 6, 8, 10 take 5 minus the answer. Add everything and multiply by 2.5. The result is between 0 and 100. About 68 is average.

### Quiz (without SocraCode)

1. `for i in range(len(a) + 1): print(a[i])` stops with an error. Why?
2. A function calculates the right result, but printing its call shows `None`. What is missing?
3. Python says `name 'totl' is not defined`. What do you check first?
4. A program runs without an error but prints the largest number instead of the smallest. Where do you look?

One point for each correct explanation.

## 4. Results

| Person | Group | Interface | Solved with / without | Minutes with / without | Highest level | SUS | Quiz (0 to 4) |
|---|---|---|---|---|---|---|---|
| P1 | | | | | | | |

| | With SocraCode | Without |
|---|---|---|
| Programs solved | | |
| Median time to fix | | |

- Average SUS:
- Average quiz points:
- Share of bugs fixed before level 5:

With 10 to 15 people, report these numbers as they are. The group is too small to prove a general effect.

## 5. What we changed because of it

| Problem | Seen with | Change |
|---|---|---|
| | | |
