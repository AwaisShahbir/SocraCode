"""More correct beginner programs for training, with other topics and shapes than the first two files."""

from more_programs import _HEAD, _split

PYTHON = _split('''
def water_left(tank, used):
    left = tank
    for u in used:
        left -= u
    return left

print(water_left(100, [12, 30, 8]))
----
def overtime(hours, rate):
    if hours > 40:
        extra = hours - 40
        return 40 * rate + extra * rate * 1.5
    return hours * rate

print(overtime(46, 10))
----
def running_totals(values):
    total = 0
    out = []
    for v in values:
        total += v
        out.append(total)
    return out

print(running_totals([2, 5, 1, 4]))
----
def count_between(marks, low, high):
    count = 0
    for m in marks:
        if m >= low and m <= high:
            count += 1
    return count

print(count_between([40, 55, 70, 85, 90], 55, 85))
----
def last_index(items, wanted):
    found = -1
    for i in range(len(items)):
        if items[i] == wanted:
            found = i
    return found

print(last_index([4, 7, 4, 9], 4))
----
def swap_ends(items):
    items[0], items[-1] = items[-1], items[0]
    return items

print(swap_ends([1, 2, 3, 9]))
----
def compound(balance, rate, years):
    for y in range(years):
        balance = balance + balance * rate / 100
    return round(balance, 2)

print(compound(1000, 5, 3))
----
def spread(values):
    low = values[0]
    high = values[0]
    for v in values:
        if v < low:
            low = v
        if v > high:
            high = v
    return high - low

print(spread([14, 3, 22, 9]))
----
def weighted(exam, homework):
    return exam * 0.7 + homework * 0.3

print(weighted(80, 90))
----
def every_second(letters):
    picked = ""
    for i in range(0, len(letters), 2):
        picked += letters[i]
    return picked

print(every_second("abcdefg"))
----
def collatz_steps(n):
    steps = 0
    while n != 1:
        if n % 2 == 0:
            n = n // 2
        else:
            n = 3 * n + 1
        steps += 1
    return steps

print(collatz_steps(6))
----
def first_long(words, size):
    for word in words:
        if len(word) > size:
            return word
    return "none"

print(first_long(["sun", "river", "mountain"], 5))
----
def above_average(scores):
    mean = sum(scores) / len(scores)
    count = 0
    for s in scores:
        if s > mean:
            count += 1
    return count

print(above_average([50, 60, 95, 85]))
----
def triangle_kind(a, b, c):
    if a == b and b == c:
        return "equilateral"
    if a == b or b == c or a == c:
        return "isosceles"
    return "scalene"

print(triangle_kind(5, 5, 8))
----
stock = 40
sold = [6, 9, 3]
for s in sold:
    stock = stock - s
print("Left:", stock)
----
def alternate_sum(values):
    total = 0
    for i in range(len(values)):
        if i % 2 == 0:
            total += values[i]
        else:
            total -= values[i]
    return total

print(alternate_sum([10, 3, 8, 2]))
----
def letters_only(text):
    kept = ""
    for ch in text:
        if ch.isalpha():
            kept += ch
    return kept

print(letters_only("a1b2 c3"))
----
def cube_volume(side):
    return side * side * side

def surface(side):
    return 6 * side * side

print(cube_volume(3), surface(3))
----
def row_sums(table):
    sums = []
    for row in table:
        total = 0
        for cell in row:
            total += cell
        sums.append(total)
    return sums

print(row_sums([[1, 2, 3], [4, 5, 6]]))
----
def biggest_gap(values):
    gap = 0
    for i in range(1, len(values)):
        step = abs(values[i] - values[i - 1])
        if step > gap:
            gap = step
    return gap

print(biggest_gap([3, 8, 6, 15]))
----
def fine(days_late):
    if days_late <= 0:
        return 0
    if days_late <= 7:
        return days_late * 2
    return 14 + (days_late - 7) * 5

print(fine(10))
----
def divisors(n):
    found = []
    for d in range(1, n + 1):
        if n % d == 0:
            found.append(d)
    return found

print(divisors(12))
----
def to_minutes(hours, minutes):
    return hours * 60 + minutes

print(to_minutes(2, 45))
----
def cheaper_than(prices, limit):
    result = []
    for p in prices:
        if p < limit:
            result.append(p)
    return result

print(cheaper_than([12, 5, 30, 18], 18))
----
def perfect(n):
    total = 0
    for d in range(1, n):
        if n % d == 0:
            total += d
    return total == n

print(perfect(28))
----
def geometric(first, ratio, count):
    terms = []
    value = first
    for i in range(count):
        terms.append(value)
        value *= ratio
    return terms

print(geometric(3, 2, 5))
----
def shift(values, step):
    return values[step:] + values[:step]

print(shift([1, 2, 3, 4, 5], 2))
----
def capital_words(words):
    out = []
    for w in words:
        out.append(w.capitalize())
    return " ".join(out)

print(capital_words(["green", "tea", "cup"]))
----
def closest(values, target):
    best = values[0]
    for v in values:
        if abs(v - target) < abs(best - target):
            best = v
    return best

print(closest([3, 11, 18, 25], 16))
----
def is_multiple(a, b):
    return a % b == 0

print(is_multiple(21, 7))
print(is_multiple(20, 7))
----
def bus_seats(people, seats):
    buses = people // seats
    if people % seats > 0:
        buses += 1
    return buses

print(bus_seats(95, 40))
----
def interleave(a, b):
    mixed = []
    for i in range(len(a)):
        mixed.append(a[i])
        mixed.append(b[i])
    return mixed

print(interleave([1, 3, 5], [2, 4, 6]))
----
def countdown_text(n):
    text = ""
    while n > 0:
        text += str(n) + " "
        n -= 1
    return text + "go"

print(countdown_text(4))
----
def body_heat(readings):
    fever = []
    for r in readings:
        if r >= 38:
            fever.append(r)
    return len(fever)

print(body_heat([36.6, 38, 39.2, 37.1]))
----
def binary(n):
    digits = ""
    while n > 0:
        digits = str(n % 2) + digits
        n = n // 2
    return digits

print(binary(13))
----
def total_with_tip(bill, percent):
    tip = bill * percent / 100
    return bill + tip

print(total_with_tip(60, 15))
----
def merge_counts(a, b):
    out = dict(a)
    for key in b:
        out[key] = out.get(key, 0) + b[key]
    return out

print(merge_counts({"x": 2, "y": 1}, {"y": 4, "z": 3}))
----
def is_increasing(values):
    for i in range(1, len(values)):
        if values[i] <= values[i - 1]:
            return False
    return True

print(is_increasing([2, 5, 9]))
print(is_increasing([2, 5, 5]))
----
def diagonal(grid):
    total = 0
    for i in range(len(grid)):
        total += grid[i][i]
    return total

print(diagonal([[1, 2, 3], [4, 5, 6], [7, 8, 9]]))
''')

_JAVA_METHODS = _split('''
static int waterLeft(int tank, int[] used) {
    int left = tank;
    for (int u : used) {
        left -= u;
    }
    return left;
}
System.out.println(waterLeft(100, new int[]{12, 30, 8}));
----
static int countBetween(int[] marks, int low, int high) {
    int count = 0;
    for (int m : marks) {
        if (m >= low && m <= high) {
            count++;
        }
    }
    return count;
}
System.out.println(countBetween(new int[]{40, 55, 70, 85, 90}, 55, 85));
----
static int lastIndex(int[] items, int wanted) {
    int found = -1;
    for (int i = 0; i < items.length; i++) {
        if (items[i] == wanted) {
            found = i;
        }
    }
    return found;
}
System.out.println(lastIndex(new int[]{4, 7, 4, 9}, 4));
----
static int biggestGap(int[] values) {
    int gap = 0;
    for (int i = 1; i < values.length; i++) {
        int step = Math.abs(values[i] - values[i - 1]);
        if (step > gap) {
            gap = step;
        }
    }
    return gap;
}
System.out.println(biggestGap(new int[]{3, 8, 6, 15}));
----
static int toMinutes(int hours, int minutes) {
    return hours * 60 + minutes;
}
System.out.println(toMinutes(2, 45));
----
static boolean isMultiple(int a, int b) {
    return a % b == 0;
}
System.out.println(isMultiple(21, 7));
System.out.println(isMultiple(20, 7));
----
static int buses(int people, int seats) {
    int count = people / seats;
    if (people % seats > 0) {
        count++;
    }
    return count;
}
System.out.println(buses(95, 40));
----
static double tip(double bill, double percent) {
    double extra = bill * percent / 100;
    return bill + extra;
}
System.out.println(tip(60, 15));
----
static int collatz(int n) {
    int steps = 0;
    while (n != 1) {
        if (n % 2 == 0) {
            n = n / 2;
        } else {
            n = 3 * n + 1;
        }
        steps++;
    }
    return steps;
}
System.out.println(collatz(6));
----
static int alternateSum(int[] values) {
    int total = 0;
    for (int i = 0; i < values.length; i++) {
        if (i % 2 == 0) {
            total += values[i];
        } else {
            total -= values[i];
        }
    }
    return total;
}
System.out.println(alternateSum(new int[]{10, 3, 8, 2}));
----
static int fine(int late) {
    if (late <= 0) {
        return 0;
    }
    if (late <= 7) {
        return late * 2;
    }
    return 14 + (late - 7) * 5;
}
System.out.println(fine(10));
''')


def _java_class(source: str) -> str:
    rows = source.rstrip("\n").split("\n")
    end = rows.index("}") + 1
    pad = lambda part, by: "\n".join(" " * by + row for row in part)
    return f"public class Main {{\n{pad(rows[:end], 4)}\n    public static void main(String[] args) {{\n{pad(rows[end:], 8)}\n    }}\n}}\n"


def _cpp_program(source: str) -> str:
    """The same small programs in C++, where lists are vectors."""
    rows = source.rstrip("\n").split("\n")
    end = rows.index("}") + 1
    text = "\n".join(rows[:end]).replace("static ", "", 1).replace("boolean", "bool").replace("Math.abs", "abs")
    text = text.replace("int[] ", "vector<int> ").replace(".length", ".size()")
    calls = "\n".join("    cout << " + row[len("System.out.println(") : -2].replace("new int[]", "vector<int>") + " << endl;" for row in rows[end:])
    return f"{text}\n\nint main() {{\n{calls}\n    return 0;\n}}\n"


JAVA = [_java_class(p) for p in _JAVA_METHODS]
CPP = [_HEAD + _cpp_program(p) for p in _JAVA_METHODS]
