"""
Level 4 examples: for each exact mistake, a small program that has it and the corrected version.

backend/tests/test_diagnosis_examples.py runs every one of them: the wrong version must be diagnosed
as exactly this mistake, and the right version must run cleanly.
"""

from dataclasses import dataclass
from typing import List, Optional

from app.retrieval.tfidf_matcher import most_similar


@dataclass(frozen=True)
class MistakeExample:
    mistake: str
    language: str
    title: str
    wrong: str
    right: str
    note: str
    expected: Optional[str] = None  # wanted output, for programs that run but print the wrong thing


def _py(mistake: str, title: str, wrong: str, right: str, note: str, expected: Optional[str] = None) -> MistakeExample:
    return MistakeExample(mistake, "python", title, wrong.strip("\n"), right.strip("\n"), note, expected)


def _indent(body: str, spaces: int) -> str:
    return "\n".join(" " * spaces + row if row else row for row in body.strip("\n").splitlines())


def _java(mistake: str, title: str, wrong: str, right: str, note: str, methods: bool = False) -> MistakeExample:
    """`methods=True` when the snippet holds whole methods instead of statements for main()."""
    def wrap(body: str) -> str:
        inner = _indent(body, 4) if methods else "    public static void main(String[] args) {\n" + _indent(body, 8) + "\n    }"
        return f"public class Example {{\n{inner}\n}}"
    return MistakeExample(mistake, "java", title, wrap(wrong), wrap(right), note)


def _cpp(mistake: str, title: str, wrong: str, right: str, note: str, functions: bool = False, head: str = "#include <iostream>\n#include <vector>\n") -> MistakeExample:
    def wrap(body: str) -> str:
        return head + "\n" + (body.strip("\n") if functions else "int main() {\n" + _indent(body, 4) + "\n    return 0;\n}")
    return MistakeExample(mistake, "cpp", title, wrap(wrong), wrap(right), note)


EXAMPLES: List[MistakeExample] = [
    # ---------------------------------------------------------------- Python: syntax
    _py("missing_colon", "Checking a temperature", """
temperature = 31
if temperature > 30
    print("Hot day")
""", """
temperature = 31
if temperature > 30:
    print("Hot day")
""", "The header needs a mark at its end before the indented block can begin."),
    _py("missing_colon", "Greeting several guests", """
for guest in ["Ana", "Ben"]
    print("Welcome", guest)
""", """
for guest in ["Ana", "Ben"]:
    print("Welcome", guest)
""", "Loop headers need the same mark at the end as every other header."),
    _py("unclosed_bracket", "Rounding a price", """
price = 4.756
print(round(price, 2)
print("done")
""", """
price = 4.756
print(round(price, 2))
print("done")
""", "Two brackets were opened on the line, so two must be closed."),
    _py("extra_bracket", "Printing a sum", """
apples = 3
print(apples + 2))
""", """
apples = 3
print(apples + 2)
""", "One bracket was opened, so only one can be closed."),
    _py("unclosed_text", "Printing a city", """
city = "Lahore
print(city)
""", """
city = "Lahore"
print(city)
""", "Text needs the same quote mark on both sides."),
    _py("missing_indent", "Counting visitors", """
visitors = 3
if visitors > 0:
print("Open")
""", """
visitors = 3
if visitors > 0:
    print("Open")
""", "The line that belongs to the condition must start further right than the condition."),
    _py("extra_indent", "Setting up a game", """
lives = 3
    level = 1
print(lives, level)
""", """
lives = 3
level = 1
print(lives, level)
""", "No header opened a block, so all lines start at the same position."),
    _py("uneven_indent", "Checking a password", """
length = 5
if length < 8:
        print("Too short")
    print("Try again")
""", """
length = 5
if length < 8:
        print("Too short")
        print("Try again")
""", "Both lines belong to the same block, so both start at the same position."),
    _py("assign_in_condition", "Checking an answer", """
answer = 42
if answer = 42:
    print("Correct")
""", """
answer = 42
if answer == 42:
    print("Correct")
""", "One symbol stores a value, the doubled symbol asks whether two values match."),
    _py("print_without_brackets", "Showing a score", """
score = 12
print score
""", """
score = 12
print(score)
""", "A function receives its values inside brackets."),
    _py("missing_comma", "Listing colours", """
sizes = [10 20, 30]
print(sizes)
""", """
sizes = [10, 20, 30]
print(sizes)
""", "Each value in the list is separated from the next one."),
    _py("no_increment_operator", "Counting clicks", """
clicks = 0
clicks++
print(clicks)
""", """
clicks = 0
clicks += 1
print(clicks)
""", "Python updates a variable by adding to it and storing the result."),
    _py("else_if_spelling", "Choosing a ticket", """
age = 15
if age < 12:
    print("child")
else if age < 18:
    print("teen")
""", """
age = 15
if age < 12:
    print("child")
elif age < 18:
    print("teen")
""", "Python uses one short keyword for a second condition."),
    _py("symbol_logic_operator", "Checking two rules", """
age = 20
member = True
if age > 18 && member:
    print("Enter")
""", """
age = 20
member = True
if age > 18 and member:
    print("Enter")
""", "Python joins two conditions with a word."),
    _py("other_syntax", "Calculating a tip", """
bill = 40
tip = bill * / 10
print(tip)
""", """
bill = 40
tip = bill / 10
print(tip)
""", "An operator needs a value on both sides."),
    # ---------------------------------------------------------------- Python: names
    _py("misspelled_name", "Adding a delivery fee", """
delivery = 5
price = 20
print(price + delivry)
""", """
delivery = 5
price = 20
print(price + delivery)
""", "The name must be written exactly as it was created."),
    _py("never_defined", "Printing a greeting", """
print(welcome)
""", """
print("welcome")
""", "Without quote marks, Python looks for a variable. With them, it is plain text."),
    _py("used_before_assigned", "Calculating a bill", """
print(bill)
bill = 12 * 3
""", """
bill = 12 * 3
print(bill)
""", "The value is created first and used afterwards."),
    _py("name_in_other_function", "Measuring a room", """
def room_size():
    area = 4 * 5
    return area

room_size()
print(area)
""", """
def room_size():
    area = 4 * 5
    return area

area = room_size()
print(area)
""", "The function hands its result out, and the caller stores it under its own name."),
    _py("no_starting_value", "Adding up distances", """
for km in [4, 7, 2]:
    distance += km
print(distance)
""", """
distance = 0
for km in [4, 7, 2]:
    distance += km
print(distance)
""", "A running value gets its start before the loop."),
    _py("local_before_value", "Counting wins", """
wins = 0

def add_win():
    wins = wins + 1
    return wins

print(add_win())
""", """
wins = 0

def add_win(wins):
    wins = wins + 1
    return wins

wins = add_win(wins)
print(wins)
""", "The function receives the value it needs and gives back the new one."),
    _py("missing_import", "Rolling a die", """
roll = random.randint(1, 6)
print(roll > 0)
""", """
import random

roll = random.randint(1, 6)
print(roll > 0)
""", "The library is requested at the top, before it is used."),
    _py("unknown_method", "Building a shopping list", """
basket = ["milk"]
basket.push("bread")
print(basket)
""", """
basket = ["milk"]
basket.append("bread")
print(basket)
""", "Each type has its own names for its actions. Python lists use this one to add an item."),
    # ---------------------------------------------------------------- Python: types
    _py("text_plus_number", "Announcing a floor", """
floor = 3
print("Floor " + floor)
""", """
floor = 3
print("Floor " + str(floor))
""", "The number is turned into text before the two pieces are joined."),
    _py("text_plus_number", "Labelling a parcel", """
weight = 2.5
label = "Weight: " + weight + " kg"
print(label)
""", """
weight = 2.5
label = "Weight: " + str(weight) + " kg"
print(label)
""", "Every piece of a joined text must itself be text."),
    _py("number_stored_as_text", "Adding a bonus", """
points = "40"
bonus = 5
print(bonus + points)
""", """
points = "40"
bonus = 5
print(bonus + int(points))
""", "Digits in quote marks are converted before calculating with them."),
    _py("wrong_argument_count", "Mixing a drink", """
def mix(water, juice):
    return water + juice

print(mix(200))
""", """
def mix(water, juice):
    return water + juice

print(mix(200, 50))
""", "The call gives one value for each parameter."),
    _py("not_a_function", "Finding the longest word", """
max = 3
print(max(4, 9))
""", """
limit = 3
print(max(4, 9))
""", "The variable no longer hides the built-in function of the same name."),
    _py("round_brackets_for_index", "Reading the first song", """
songs = ["Intro", "Finale"]
print(songs(0))
""", """
songs = ["Intro", "Finale"]
print(songs[0])
""", "Square brackets pick an item. Round brackets run a function."),
    _py("index_not_whole_number", "Finding the middle seat", """
seats = ["A", "B", "C"]
middle = len(seats) / 2
print(seats[middle])
""", """
seats = ["A", "B", "C"]
middle = len(seats) // 2
print(seats[middle])
""", "Whole-number division gives a value that can be used as a position."),
    _py("number_not_iterable", "Climbing stairs", """
steps = 4
for step in steps:
    print(step)
""", """
steps = 4
for step in range(steps):
    print(step)
""", "The number is turned into a sequence of numbers to walk through."),
    _py("missing_key", "Looking up a phone number", """
phones = {"Ana": 111}
print(phones["Zed"])
""", """
phones = {"Ana": 111}
print(phones.get("Zed", "unknown"))
""", "Asking in a way that allows for a missing key avoids the crash."),
    _py("bad_number_text", "Reading a price tag", """
tag = "7.5"
print(int(tag))
""", """
tag = "7.5"
print(float(tag))
""", "Text with a decimal point is converted to a type that keeps decimals."),
    _py("none_value", "Finding a book", """
def find(books, title):
    for book in books:
        if book == title:
            return book
    return None

found = find(["Dune"], "Emma")
print("Found " + found)
""", """
def find(books, title):
    for book in books:
        if book == title:
            return book
    return None

found = find(["Dune"], "Emma")
if found is None:
    print("Not found")
else:
    print("Found " + found)
""", "The empty result is checked before it is used."),
    _py("method_gives_none", "Sorting finish times", """
times = [31, 28, 30]
ordered = times.sort()
print(ordered[0])
""", """
times = [31, 28, 30]
times.sort()
print(times[0])
""", "The list itself is changed, so you keep using the list."),
    _py("type_other", "Measuring a number", """
code = 1234
print(len(code))
""", """
code = 1234
print(len(str(code)))
""", "The value is first turned into a type that supports the operation."),
    # ---------------------------------------------------------------- Python: positions
    _py("loop_past_end", "Printing train stops", """
stops = ["North", "Park", "Harbour"]
for n in range(len(stops) + 1):
    print(stops[n])
""", """
stops = ["North", "Park", "Harbour"]
for n in range(len(stops)):
    print(stops[n])
""", "The loop stops after the last valid position."),
    _py("loop_past_end", "Watering plants", """
plants = ["fern", "rose"]
number = 0
while number <= len(plants):
    print("Watering", plants[number])
    number += 1
""", """
plants = ["fern", "rose"]
number = 0
while number < len(plants):
    print("Watering", plants[number])
    number += 1
""", "The position must stay below the number of items."),
    _py("neighbour_access", "Comparing daily temperatures", """
degrees = [18, 21, 19]
for day in range(len(degrees)):
    print(degrees[day + 1] - degrees[day])
""", """
degrees = [18, 21, 19]
for day in range(len(degrees) - 1):
    print(degrees[day + 1] - degrees[day])
""", "Three days have only two gaps between them, so the loop runs one round less."),
    _py("empty_collection", "Showing the next customer", """
def next_customer(queue):
    return queue[0]

print(next_customer([]))
""", """
def next_customer(queue):
    if not queue:
        return "nobody"
    return queue[0]

print(next_customer([]))
""", "The empty case is answered before any item is read."),
    _py("index_equals_length", "Reading the last message", """
messages = ["hi", "ok", "bye"]
print(messages[len(messages)])
""", """
messages = ["hi", "ok", "bye"]
print(messages[len(messages) - 1])
""", "With three messages, the last one stands at position 2."),
    _py("fixed_index_too_large", "Choosing a prize", """
prizes = ["cup", "medal"]
print(prizes[2])
""", """
prizes = ["cup", "medal"]
print(prizes[1])
""", "The second item stands at position 1, because counting starts at 0."),
    _py("index_other", "Jumping through a playlist", """
tracks = ["a", "b", "c"]
position = 5
print(tracks[position])
""", """
tracks = ["a", "b", "c"]
position = 5
print(tracks[position % len(tracks)])
""", "The position is kept inside the valid range."),
    _py("divide_by_zero", "Sharing sweets", """
sweets = 12
children = 0
print(sweets / children)
""", """
sweets = 12
children = 0
if children == 0:
    print("Nobody to share with")
else:
    print(sweets / children)
""", "The zero case is handled first."),
    _py("missing_return", "Converting minutes", """
def to_seconds(minutes):
    seconds = minutes * 60

print(to_seconds(2) + 1)
""", """
def to_seconds(minutes):
    seconds = minutes * 60
    return seconds

print(to_seconds(2) + 1)
""", "The function hands its result back, so the caller can use it."),
    # ---------------------------------------------------------------- Python: loops
    _py("counter_never_changes", "Boiling water", """
degrees = 97
while degrees < 100:
    print("Heating")
""", """
degrees = 97
while degrees < 100:
    print("Heating")
    degrees += 1
""", "The value in the condition changes in every round."),
    _py("result_thrown_away", "Filling a tank", """
litres = 7
while litres < 10:
    litres + 1
print("Full")
""", """
litres = 7
while litres < 10:
    litres = litres + 1
print("Full")
""", "The new value is stored, so the variable really changes."),
    _py("moves_away", "Launching a rocket", """
seconds = 3
while seconds > 0:
    seconds += 1
print("Liftoff")
""", """
seconds = 3
while seconds > 0:
    seconds -= 1
print("Liftoff")
""", "The value now moves towards the point where the loop ends."),
    _py("no_way_out", "Searching for a seat", """
row = 1
while True:
    row += 1
""", """
row = 1
while True:
    row += 1
    if row == 5:
        break
print(row)
""", "Something inside the loop decides when to leave it."),
    _py("loop_never_ends", "Counting in steps", """
position = 1
while position != 10:
    position += 2
print(position)
""", """
position = 1
while position < 10:
    position += 2
print(position)
""", "The steps jumped over the only value that ended the loop."),
    _py("endless_recursion", "Counting down", """
def countdown(n):
    return countdown(n - 1)

print(countdown(3))
""", """
def countdown(n):
    if n == 0:
        return "Go"
    return countdown(n - 1)

print(countdown(3))
""", "One case answers directly, and every call moves towards it."),
    # ---------------------------------------------------------------- Python: wrong output
    _py("flipped_comparison", "Finding the coldest day", """
def coldest(days):
    low = days[0]
    for day in days:
        if day > low:
            low = day
    return low

print(coldest([12, 5, 9]))
""", """
def coldest(days):
    low = days[0]
    for day in days:
        if day < low:
            low = day
    return low

print(coldest([12, 5, 9]))
""", "To find the smallest value, a new value wins when it is smaller.", "5"),
    _py("boundary_comparison", "Counting adults", """
def adults(ages):
    count = 0
    for age in ages:
        if age > 18:
            count += 1
    return count

print(adults([18, 20, 11]))
""", """
def adults(ages):
    count = 0
    for age in ages:
        if age >= 18:
            count += 1
    return count

print(adults([18, 20, 11]))
""", "A person who is exactly 18 must be counted too.", "2"),
    _py("wrong_arithmetic", "Pricing a carpet", """
def carpet_area(width, length):
    return width + length

print(carpet_area(3, 5))
""", """
def carpet_area(width, length):
    return width * length

print(carpet_area(3, 5))
""", "An area is found by multiplying, not by adding.", "15"),
    _py("flipped_logic", "Opening a safe", """
def opens(has_key, knows_code):
    return has_key or knows_code

print(opens(True, False))
""", """
def opens(has_key, knows_code):
    return has_key and knows_code

print(opens(True, False))
""", "Both conditions are needed, so one alone is not enough.", "False"),
    _py("overwrites_total", "Adding rainfall", """
rain = 0
for mm in [4, 10, 3]:
    rain = mm
print(rain)
""", """
rain = 0
for mm in [4, 10, 3]:
    rain += mm
print(rain)
""", "Each round adds to the old value instead of replacing it.", "17"),
    _py("reset_in_loop", "Counting stamps", """
for pack in [5, 5, 2]:
    stamps = 0
    stamps += pack
print(stamps)
""", """
stamps = 0
for pack in [5, 5, 2]:
    stamps += pack
print(stamps)
""", "The starting value is set once, before the loop.", "12"),
    _py("return_in_loop", "Counting letters", """
def letters(words):
    count = 0
    for word in words:
        count += len(word)
        return count

print(letters(["sun", "moon"]))
""", """
def letters(words):
    count = 0
    for word in words:
        count += len(word)
    return count

print(letters(["sun", "moon"]))
""", "The function waits until the loop has seen every word.", "7"),
    _py("range_limits", "Adding page numbers", """
pages = 0
for page in range(1, 5):
    pages += page
print(pages)
""", """
pages = 0
for page in range(1, 6):
    pages += page
print(pages)
""", "`range` stops before its last number, so the limit is one higher than the last page.", "15"),
    _py("wrong_start_value", "Multiplying odds", """
odds = 0
for chance in [2, 3, 4]:
    odds *= chance
print(odds)
""", """
odds = 1
for chance in [2, 3, 4]:
    odds *= chance
print(odds)
""", "Anything multiplied by 0 stays 0, so a product starts at 1.", "24"),
    _py("wrong_variable", "Calculating change", """
def change(paid, price):
    rest = paid - price
    return paid

print(change(20, 13))
""", """
def change(paid, price):
    rest = paid - price
    return rest

print(change(20, 13))
""", "The function gives back the value it calculated.", "7"),
    # ---------------------------------------------------------------- Java
    _java("missing_semicolon", "Storing a year", "int year = 2024\nSystem.out.println(year);", "int year = 2024;\nSystem.out.println(year);", "Every Java statement ends with the same mark."),
    _java("unclosed_bracket", "Printing a distance", 'int km = 12;\nSystem.out.println("km: " + km;', 'int km = 12;\nSystem.out.println("km: " + km);', "The call was opened with a bracket, so it must be closed with one."),
    _java("unclosed_text", "Printing a colour", 'System.out.println("blue);', 'System.out.println("blue");', "Text needs a quote mark on both sides."),
    _java("unmatched_brace", "Checking a door", 'boolean open = true;\nif (open) {\n    System.out.println("Come in");', 'boolean open = true;\nif (open) {\n    System.out.println("Come in");\n}', "Every opened block is closed."),
    _java("assign_in_condition", "Checking a level", 'int level = 3;\nif (level = 3) {\n    System.out.println("Boss");\n}', 'int level = 3;\nif (level == 3) {\n    System.out.println("Boss");\n}', "The doubled symbol compares, the single one stores."),
    _java("misspelled_name", "Counting birds", "int birds = 4;\nSystem.out.println(brids);", "int birds = 4;\nSystem.out.println(birds);", "The name must be written exactly as it was created."),
    _java("never_defined", "Printing a word", "System.out.println(hello);", 'System.out.println("hello");', "Without quote marks, Java looks for a variable."),
    _java("missing_type", "Storing a height", "height = 180;\nSystem.out.println(height);", "int height = 180;\nSystem.out.println(height);", "The first use of a variable states its type."),
    _java("name_in_other_block", "Finding a result", "for (int i = 0; i < 3; i++) {\n    int last = i;\n}\nSystem.out.println(last);", "int last = 0;\nfor (int i = 0; i < 3; i++) {\n    last = i;\n}\nSystem.out.println(last);", "The variable is created outside the loop, so it still exists afterwards."),
    _java("used_before_assigned", "Calculating a fee", "System.out.println(fee);\nint fee = 3;", "int fee = 3;\nSystem.out.println(fee);", "The variable is created before it is used."),
    _java("no_starting_value", "Counting laps", "int laps;\nlaps = laps + 1;\nSystem.out.println(laps);", "int laps = 0;\nlaps = laps + 1;\nSystem.out.println(laps);", "The variable has a value before it is used for the first time."),
    _java("wrong_value_type", "Storing a name", 'int name = "Sara";\nSystem.out.println(name);', 'String name = "Sara";\nSystem.out.println(name);', "The type of the variable fits the value."),
    _java("loses_decimals", "Storing a weight", "int weight = 2.5 * 2;\nSystem.out.println(weight);", "double weight = 2.5 * 2;\nSystem.out.println(weight);", "The variable can hold decimals."),
    _java("wrong_argument_count", "Adding tax", "static int withTax(int price, int tax) {\n    return price + tax;\n}\npublic static void main(String[] args) {\n    System.out.println(withTax(10));\n}", "static int withTax(int price, int tax) {\n    return price + tax;\n}\npublic static void main(String[] args) {\n    System.out.println(withTax(10, 2));\n}", "The call gives one value for each parameter.", methods=True),
    _java("loop_past_end", "Printing bus lines", "int[] buses = {4, 8, 15};\nfor (int b = 0; b <= buses.length; b++) {\n    System.out.println(buses[b]);\n}", "int[] buses = {4, 8, 15};\nfor (int b = 0; b < buses.length; b++) {\n    System.out.println(buses[b]);\n}", "The position stays below the number of items."),
    _java("neighbour_access", "Comparing heights", "int[] heights = {150, 162, 171};\nfor (int h = 0; h < heights.length; h++) {\n    System.out.println(heights[h + 1] - heights[h]);\n}", "int[] heights = {150, 162, 171};\nfor (int h = 0; h < heights.length - 1; h++) {\n    System.out.println(heights[h + 1] - heights[h]);\n}", "The last item has no next item, so the loop runs one round less."),
    _java("index_equals_length", "Reading the last goal", "int[] goals = {12, 45, 90};\nSystem.out.println(goals[goals.length]);", "int[] goals = {12, 45, 90};\nSystem.out.println(goals[goals.length - 1]);", "With three goals, the last one stands at position 2."),
    _java("fixed_index_too_large", "Choosing a colour", 'String[] colours = {"red", "green"};\nSystem.out.println(colours[2]);', 'String[] colours = {"red", "green"};\nSystem.out.println(colours[1]);', "The second item stands at position 1."),
    _java("empty_collection", "Reading a first score", "int[] scores = new int[0];\nSystem.out.println(scores[0]);", 'int[] scores = new int[0];\nif (scores.length == 0) {\n    System.out.println("No scores");\n} else {\n    System.out.println(scores[0]);\n}', "The empty case is handled first."),
    _java("index_other", "Jumping through a list", "int[] seats = {7, 8, 9};\nint seat = 5;\nSystem.out.println(seats[seat]);", "int[] seats = {7, 8, 9};\nint seat = 5;\nSystem.out.println(seats[seat % seats.length]);", "The position is kept inside the valid range."),
    _java("divide_by_zero", "Splitting a bill", "int bill = 60;\nint people = 0;\nSystem.out.println(bill / people);", 'int bill = 60;\nint people = 0;\nif (people == 0) {\n    System.out.println("Nobody pays");\n} else {\n    System.out.println(bill / people);\n}', "The zero case is handled first."),
    _java("bad_number_text", "Reading a size", 'String size = "9.5";\nSystem.out.println(Integer.parseInt(size));', 'String size = "9.5";\nSystem.out.println(Double.parseDouble(size));', "The conversion fits the content of the text."),
    _java("none_value", "Measuring a nickname", "String nickname = null;\nSystem.out.println(nickname.length());", 'String nickname = null;\nif (nickname == null) {\n    System.out.println("No nickname");\n} else {\n    System.out.println(nickname.length());\n}', "The empty value is checked before it is used."),
    _java("missing_return", "Doubling a stake", "static int twice(int stake) {\n    int result = stake * 2;\n}\npublic static void main(String[] args) {\n    System.out.println(twice(4));\n}", "static int twice(int stake) {\n    int result = stake * 2;\n    return result;\n}\npublic static void main(String[] args) {\n    System.out.println(twice(4));\n}", "The method hands back the value it promised.", methods=True),
    _java("counter_never_changes", "Filling a bus", "int seats = 0;\nwhile (seats < 3) {\n    int guests = 1;\n}", "int seats = 0;\nwhile (seats < 3) {\n    int guests = 1;\n    seats++;\n}", "The value in the condition changes in every round."),
    _java("moves_away", "Emptying a jar", "int sweets = 3;\nwhile (sweets > 0) {\n    System.out.println(sweets);\n    sweets++;\n}", "int sweets = 3;\nwhile (sweets > 0) {\n    System.out.println(sweets);\n    sweets--;\n}", "The value moves towards the point where the loop ends."),
    _java("no_way_out", "Waiting for a signal", "int checks = 0;\nwhile (true) {\n    checks++;\n}", "int checks = 0;\nwhile (true) {\n    checks++;\n    if (checks == 5) {\n        break;\n    }\n}", "Something inside the loop decides when to leave it."),
    _java("loop_never_ends", "Counting in steps", "int position = 1;\nwhile (position != 10) {\n    position = 1;\n}", "int position = 1;\nwhile (position != 10) {\n    position = position + 1;\n}", "Each round brings the value closer to the end."),
    _java("endless_recursion", "Counting down", 'static String countdown(int n) {\n    return countdown(n - 1);\n}\npublic static void main(String[] args) {\n    System.out.println(countdown(3));\n}', 'static String countdown(int n) {\n    if (n == 0) {\n        return "Go";\n    }\n    return countdown(n - 1);\n}\npublic static void main(String[] args) {\n    System.out.println(countdown(3));\n}', "One case answers directly.", methods=True),
    _java("other_syntax", "Calculating a tip", "int bill = 40;\nint tip = bill * / 10;\nSystem.out.println(tip);", "int bill = 40;\nint tip = bill / 10;\nSystem.out.println(tip);", "An operator needs a value on both sides."),
    # ---------------------------------------------------------------- C++
    _cpp("missing_semicolon", "Storing a year", "int year = 2024\nstd::cout << year;", "int year = 2024;\nstd::cout << year;", "Every C++ statement ends with the same mark."),
    _cpp("stream_gap", "Printing two scores", "int home = 2, away = 1;\nstd::cout << home <<  << away;", 'int home = 2, away = 1;\nstd::cout << home << " : " << away;', "Every operator in the chain has its own value."),
    _cpp("unclosed_bracket", "Checking a queue", "int people = 4;\nif ((people > 2) {\n    std::cout << people;\n}", "int people = 4;\nif ((people > 2)) {\n    std::cout << people;\n}", "Every opened bracket is closed."),
    _cpp("unclosed_text", "Printing a colour", 'std::cout << "blue;', 'std::cout << "blue";', "Text needs a quote mark on both sides."),
    _cpp("unmatched_brace", "Checking a door", 'int main() {\n    bool open = true;\n    if (open) {\n        std::cout << "Come in";\n    return 0;\n}', 'int main() {\n    bool open = true;\n    if (open) {\n        std::cout << "Come in";\n    }\n    return 0;\n}', "Every opened block is closed.", functions=True),
    _cpp("misspelled_name", "Counting birds", "int birds = 4;\nstd::cout << brids;", "int birds = 4;\nstd::cout << birds;", "The name must be written exactly as it was created."),
    _cpp("never_defined", "Printing a word", "std::cout << hello;", 'std::cout << "hello";', "Without quote marks, C++ looks for a variable."),
    _cpp("missing_std", "Printing a number", "int lamps = 6;\ncout << lamps;", "int lamps = 6;\nstd::cout << lamps;", "The full name says which library the word belongs to."),
    _cpp("missing_type", "Storing a height", "height = 180;\nstd::cout << height;", "int height = 180;\nstd::cout << height;", "The first use of a variable states its type."),
    _cpp("name_in_other_block", "Finding a result", "for (int i = 0; i < 3; i++) {\n    int last = i;\n}\nstd::cout << last;", "int last = 0;\nfor (int i = 0; i < 3; i++) {\n    last = i;\n}\nstd::cout << last;", "The variable is created outside the loop, so it still exists afterwards."),
    _cpp("used_before_assigned", "Calculating a fee", "std::cout << fee;\nint fee = 3;", "int fee = 3;\nstd::cout << fee;", "The variable is created before it is used."),
    _cpp("wrong_value_type", "Storing a name", 'int name = "Sara";\nstd::cout << name;', 'std::string name = "Sara";\nstd::cout << name;', "The type of the variable fits the value.", head="#include <iostream>\n#include <string>\n"),
    _cpp("wrong_argument_count", "Adding tax", "int withTax(int price, int tax) {\n    return price + tax;\n}\n\nint main() {\n    std::cout << withTax(10);\n    return 0;\n}", "int withTax(int price, int tax) {\n    return price + tax;\n}\n\nint main() {\n    std::cout << withTax(10, 2);\n    return 0;\n}", "The call gives one value for each parameter.", functions=True),
    _cpp("loop_past_end", "Printing bus lines", "std::vector<int> buses = {4, 8, 15};\nfor (int b = 0; b <= buses.size(); b++) {\n    std::cout << buses.at(b);\n}", "std::vector<int> buses = {4, 8, 15};\nfor (int b = 0; b < buses.size(); b++) {\n    std::cout << buses.at(b);\n}", "The position stays below the number of items."),
    _cpp("neighbour_access", "Comparing heights", "std::vector<int> heights = {150, 162, 171};\nfor (int h = 0; h < heights.size(); h++) {\n    std::cout << heights.at(h + 1) - heights.at(h);\n}", "std::vector<int> heights = {150, 162, 171};\nfor (int h = 0; h + 1 < heights.size(); h++) {\n    std::cout << heights.at(h + 1) - heights.at(h);\n}", "The last item has no next item, so the loop runs one round less."),
    _cpp("index_equals_length", "Reading the last goal", "std::vector<int> goals = {12, 45, 90};\nstd::cout << goals.at(goals.size());", "std::vector<int> goals = {12, 45, 90};\nstd::cout << goals.at(goals.size() - 1);", "With three goals, the last one stands at position 2."),
    _cpp("fixed_index_too_large", "Choosing a locker", "std::vector<int> lockers = {31, 32};\nstd::cout << lockers.at(2);", "std::vector<int> lockers = {31, 32};\nstd::cout << lockers.at(1);", "The second item stands at position 1."),
    _cpp("empty_collection", "Reading a first score", "std::vector<int> scores;\nstd::cout << scores.at(0);", 'std::vector<int> scores;\nif (scores.empty()) {\n    std::cout << "No scores";\n} else {\n    std::cout << scores.at(0);\n}', "The empty case is handled first."),
    _cpp("counter_never_changes", "Filling a bus", "int seats = 0;\nwhile (seats < 3) {\n    std::cout << seats;\n}", "int seats = 0;\nwhile (seats < 3) {\n    std::cout << seats;\n    seats++;\n}", "The value in the condition changes in every round."),
    _cpp("moves_away", "Emptying a jar", "int sweets = 3;\nwhile (sweets > 0) {\n    std::cout << sweets;\n    sweets++;\n    if (sweets > 1000) { sweets = 3; }\n}", "int sweets = 3;\nwhile (sweets > 0) {\n    std::cout << sweets;\n    sweets--;\n    if (sweets > 1000) { sweets = 3; }\n}", "The value moves towards the point where the loop ends."),
    _cpp("no_way_out", "Waiting for a signal", 'int checks = 0;\nwhile (true) {\n    checks++;\n    std::cout << checks % 2;\n}', 'int checks = 0;\nwhile (true) {\n    checks++;\n    std::cout << checks % 2;\n    if (checks == 5) {\n        break;\n    }\n}', "Something inside the loop decides when to leave it."),
    _cpp("other_syntax", "Calculating a tip", "int bill = 40;\nint tip = bill * / 10;\nstd::cout << tip;", "int bill = 40;\nint tip = bill / 10;\nstd::cout << tip;", "An operator needs a value on both sides."),
    # typed input: the wrong version reads from the keyboard
    _py("input_is_text", "Asking for a year of birth", """
born = input()
print(2026 - born)
""", """
born = int(input())
print(2026 - born)
""", "The typed text becomes a number as soon as it is read."),
]


def find_example(mistake: str, language: str, student_code: str) -> Optional[MistakeExample]:
    """The most similar example of the same mistake that is not the student's own program."""
    same = [e for e in EXAMPLES if e.mistake == mistake and e.language == language and e.wrong.strip() != student_code.strip()]
    if len(same) < 2:
        return same[0] if same else None
    return same[most_similar(student_code, [e.wrong for e in same])]
