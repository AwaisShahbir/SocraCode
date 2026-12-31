# Test programs for the user study

For the person who runs the session. The study itself is described in `docs/hci-evaluation.md`.

- `programs/`: the programs with one mistake each. Give these to the students.
- `solutions/`: the correct versions. Don't show them before the session is over.

A and B are in Python. For C and D the student chooses Python, Java or C++.

## Task cards

Read the card aloud and leave it on the table. It says what the program should do, never where the mistake is.

| Program | What it should do | What it should print |
|---|---|---|
| A | Works out what 12 friends pay for cinema tickets of 8 each. Groups of 10 or more pay 20 less. | `People: 12`<br>`To pay: 76` |
| B | Counts the days that were warmer than 20 degrees. | `Days: 5`<br>`Warm days: 3` |
| C | Counts the travellers under 12, who travel free. | `Travellers: 5`<br>`Free tickets: 2` |
| D | Works out the points of a player with 4 wins and 2 draws. | `Player: Sara`<br>`Points: 14` |

## Order

Give each new student the next row, then start again at the first. This way half of the students start with SocraCode.

| Student | First | Then |
|---|---|---|
| P1, P5, P9, P13 | A and C with SocraCode | B and D without |
| P2, P6, P10, P14 | A and C without | B and D with SocraCode |
| P3, P7, P11, P15 | B and D with SocraCode | A and C without |
| P4, P8, P12 | B and D without | A and C with SocraCode |

## Running a session

1. **Before the first task,** show the website with the practice example "Greeting": run it, open one hint, use the Input tab. Don't use other practice examples, because "Count the passes" is similar to C.
2. **With SocraCode:** the student is signed in. Use the number (P1) as the name of the account.
3. **Without SocraCode:** sign out. The editor, the error messages and the output still work, but there are no hints.
4. **Open the program** with "Open file".
5. **Stopwatch:** start it when the program is open, for all four programs. Stop when the output matches the card, or after 8 minutes. Don't compare the stopwatch with the time in the app: the app only starts counting after the first run with a problem.
6. **Programs without an error message** (C, and D in Python): if the student asks, say that "No, get help" below the output, or the expected output in the Input tab, starts the hints. Say the same to everyone, and note that you said it.
7. **Write down** solved or not, the time and the highest hint level.

## Answers

| Program | Line | Mistake | Correction |
|---|---|---|---|
| A | 14 | `groupe_price` was created as `group_price` | `group_price` |
| B | 7 | The loop runs one round too many | `<` instead of `<=` |
| C | Python 7, Java 8, C++ 11 | The comparison points the wrong way | `<` instead of `>` |
| D | Python 6, Java 5, C++ 8: after this line | The function does not return its result | `return result` |

Other corrections are fine too, as long as the output matches and the program still does what the card says. Typing the numbers into `print` does not count.

## Say this in the report

- **The programs suit SocraCode.** Each has one mistake of a kind that it recognises, and all five hint levels were checked before the study. The study shows whether its hints help, not how often it finds a mistake. That is in `docs/evaluation.md`.
- **C++ version of C:** a first version, with a loop over positions, got only general hints. It was rewritten to have the same structure as the Python and Java versions.
- **Python itself helps with A.** Its error message suggests the right name, so expect a small difference between with and without.
- **D is not equally hard in every language.** Java refuses to start and names the missing `return`. Python prints `None`. C++ prints `Points:` again and again until the website stops it after 5 seconds, with a warning in the Errors tab. That is normal for this mistake. Write down which language was used.
