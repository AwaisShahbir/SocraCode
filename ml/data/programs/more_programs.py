"""
More correct beginner programs, written for this project, in the three languages.

Used with python_programs.py to train the repair ranker and the mistake classifier. The training
scripts break these programs on purpose. Programs are separated by a line with four dashes.
"""


def _split(text: str) -> list:
    return [p.strip("\n") + "\n" for p in text.split("----")]


PYTHON = _split('''
class Account:
    def __init__(self, owner, balance):
        self.owner = owner
        self.balance = balance
    def deposit(self, amount):
        self.balance += amount
    def withdraw(self, amount):
        if amount <= self.balance:
            self.balance -= amount
        return self.balance

acc = Account('Mina', 100)
acc.deposit(50)
print(acc.owner, acc.withdraw(30))
----
prices = {'tea': 40, 'bun': 25, 'egg': 15}
order = ['tea', 'egg', 'egg']
bill = 0
for thing in order:
    bill += prices[thing]
print('Bill: ' + str(bill))
----
def tally(sentence):
    found = {}
    for word in sentence.split():
        if word in found:
            found[word] += 1
        else:
            found[word] = 1
    return found

print(tally('a b a c a b'))
----
import math

def hypotenuse(a, b):
    return math.sqrt(a * a + b * b)

print(hypotenuse(3, 4))
----
grid = [[1, 2, 3], [4, 5, 6]]
total = 0
for r in range(len(grid)):
    for c in range(len(grid[r])):
        total += grid[r][c]
print(total)
----
def is_prime(n):
    if n < 2:
        return False
    for d in range(2, n):
        if n % d == 0:
            return False
    return True

print(is_prime(7), is_prime(9))
----
def bubble_sort(nums):
    for turn in range(len(nums)):
        for i in range(len(nums) - 1):
            if nums[i] > nums[i + 1]:
                nums[i], nums[i + 1] = nums[i + 1], nums[i]
    return nums

print(bubble_sort([5, 4, 3, 1]))
----
def fibonacci(n):
    a, b = 0, 1
    for i in range(n):
        a, b = b, a + b
    return a

print(fibonacci(10))
----
def gcd(a, b):
    while b != 0:
        a, b = b, a % b
    return a

print(gcd(48, 18))
----
width = int(input())
height = int(input())
print(width * height)
----
first = int(input())
second = int(input())
print(first + second)
----
price = float(input())
count = int(input())
print('Total:', price * count)
----
def initials(first, last):
    return first[0:1] + last[0:1]

print(initials('Sara', 'Khan'))
----
word = 'python'
print(word[0:3], word[3:6])
----
name = 'aLI'
name = name.lower()
name = name.capitalize()
print(name)
----
text = '  hello  '
text = text.strip()
text = text.replace('l', 'L')
print(text)
----
def fact(n):
    if n <= 1:
        return 1
    return n * fact(n - 1)

print(fact(5))
----
def countdown(n):
    while n > 0:
        print(n)
        n -= 1
    print('go')

countdown(3)
----
numbers = [4, 0, 7, 0, 2]
for n in numbers[:]:
    if n == 0:
        numbers.remove(n)
print(numbers)
----
def fahrenheit(c):
    return c * 9 / 5 + 32

print(fahrenheit(100))
----
def mean(values):
    total = 0
    for v in values:
        total += v
    average = total / len(values)
    return average

print(mean([2, 4, 9]))
----
def grade(mark):
    if mark >= 80:
        letter = 'A'
    elif mark >= 60:
        letter = 'B'
    else:
        letter = 'C'
    return letter

print(grade(80), grade(65), grade(10))
----
def flip(text):
    result = ''
    for ch in text:
        result = ch + result
    return result

print(flip('stone'))
----
def is_leap(year):
    return year % 4 == 0 and year % 100 != 0 or year % 400 == 0

print(is_leap(2024), is_leap(1900), is_leap(2000))
----
stock = ['pen', 'ink', 'cap']
stock.append('bag')
stock.sort()
print(stock[0], stock[len(stock) - 1])
----
def diff(high, low):
    return high - low

print(diff(max([3, 9, 5]), min([3, 9, 5])))
----
seconds = 3725
hours = seconds // 3600
minutes = seconds % 3600 // 60
print(hours, minutes)
----
def second_largest(nums):
    ordered = sorted(nums)
    return ordered[len(ordered) - 2]

print(second_largest([8, 3, 9, 5]))
----
balance = 1000
years = 0
while balance < 1200:
    balance = balance * 1.1
    years += 1
print(years)
----
def merge(a, b):
    result = []
    for x in a:
        result.append(x)
    for y in b:
        if y not in result:
            result.append(y)
    return result

print(merge([1, 2], [2, 3]))
----
class Student:
    def __init__(self, name):
        self.name = name
        self.marks = []
    def add(self, mark):
        self.marks.append(mark)
    def best(self):
        return max(self.marks)

s = Student('Omar')
s.add(55)
s.add(91)
print(s.name, s.best())
----
rows = 3
for r in range(1, rows + 1):
    line = ''
    for c in range(r):
        line += '*'
    print(line)
----
def find(items, target):
    for i in range(len(items)):
        if items[i] == target:
            return i
    return -1

print(find([5, 8, 2], 8), find([5], 1))
----
pairs = [('a', 1), ('b', 2)]
total = 0
for name, value in pairs:
    total += value
print(total)
''')

JAVA = _split('''
public class Main {
    static int largest(int[] nums) {
        int best = nums[0];
        for (int i = 1; i < nums.length; i++) {
            if (nums[i] > best) {
                best = nums[i];
            }
        }
        return best;
    }
    public static void main(String[] args) {
        int[] data = {4, 9, 2};
        System.out.println(largest(data));
    }
}
----
public class Main {
    public static void main(String[] args) {
        int total = 0;
        for (int i = 1; i <= 10; i++) {
            total += i;
        }
        System.out.println(total);
    }
}
----
public class Main {
    static int factorial(int n) {
        int result = 1;
        for (int i = 2; i <= n; i++) {
            result *= i;
        }
        return result;
    }
    public static void main(String[] args) {
        System.out.println(factorial(5));
    }
}
----
public class Main {
    static double average(int[] marks) {
        int sum = 0;
        for (int m : marks) {
            sum += m;
        }
        return (double) sum / marks.length;
    }
    public static void main(String[] args) {
        int[] marks = {70, 81};
        System.out.println(average(marks));
    }
}
----
public class Main {
    static int countEven(int[] nums) {
        int count = 0;
        for (int n : nums) {
            if (n % 2 == 0) {
                count++;
            }
        }
        return count;
    }
    public static void main(String[] args) {
        int[] nums = {1, 2, 4, 7};
        System.out.println(countEven(nums));
    }
}
----
public class Main {
    static String reverse(String text) {
        String result = "";
        for (int i = 0; i < text.length(); i++) {
            result = text.charAt(i) + result;
        }
        return result;
    }
    public static void main(String[] args) {
        System.out.println(reverse("stone"));
    }
}
----
public class Main {
    static boolean isPrime(int n) {
        if (n < 2) {
            return false;
        }
        for (int d = 2; d < n; d++) {
            if (n % d == 0) {
                return false;
            }
        }
        return true;
    }
    public static void main(String[] args) {
        System.out.println(isPrime(7) + " " + isPrime(9));
    }
}
----
public class Main {
    public static void main(String[] args) {
        int count = 3;
        while (count > 0) {
            System.out.println(count);
            count--;
        }
        System.out.println("go");
    }
}
----
import java.util.ArrayList;
public class Main {
    public static void main(String[] args) {
        ArrayList<Integer> list = new ArrayList<>();
        list.add(5);
        list.add(8);
        int sum = 0;
        for (int i = 0; i < list.size(); i++) {
            sum += list.get(i);
        }
        System.out.println(sum);
    }
}
----
public class Main {
    static int area(int width, int height) {
        return width * height;
    }
    public static void main(String[] args) {
        int w = 6;
        int h = 7;
        System.out.println("Area: " + area(w, h));
    }
}
----
public class Main {
    static String grade(int mark) {
        String letter;
        if (mark >= 80) {
            letter = "A";
        } else if (mark >= 60) {
            letter = "B";
        } else {
            letter = "C";
        }
        return letter;
    }
    public static void main(String[] args) {
        System.out.println(grade(80) + grade(61) + grade(5));
    }
}
----
public class Main {
    static int smallest(int a, int b) {
        if (a < b) {
            return a;
        }
        return b;
    }
    public static void main(String[] args) {
        System.out.println(smallest(9, 4));
    }
}
----
public class Main {
    static int power(int base, int exponent) {
        int result = 1;
        for (int i = 0; i < exponent; i++) {
            result *= base;
        }
        return result;
    }
    public static void main(String[] args) {
        System.out.println(power(3, 4));
    }
}
----
public class Main {
    static double toFahrenheit(double c) {
        return c * 9 / 5 + 32;
    }
    public static void main(String[] args) {
        double value = 100;
        System.out.println(toFahrenheit(value));
    }
}
----
public class Main {
    static boolean canRide(int age, int height) {
        return age >= 10 && height >= 140;
    }
    public static void main(String[] args) {
        System.out.println(canRide(10, 150) + " " + canRide(12, 130));
    }
}
----
public class Main {
    static int digitSum(int n) {
        int sum = 0;
        while (n > 0) {
            sum += n % 10;
            n = n / 10;
        }
        return sum;
    }
    public static void main(String[] args) {
        System.out.println(digitSum(472));
    }
}
''')

_HEAD = "#include <iostream>\n#include <string>\n#include <vector>\nusing namespace std;\n\n"
CPP = [_HEAD + p for p in _split('''
int largest(vector<int> nums) {
    int best = nums[0];
    for (int i = 1; i < nums.size(); i++) {
        if (nums[i] > best) {
            best = nums[i];
        }
    }
    return best;
}

int main() {
    cout << largest({4, 9, 2}) << endl;
    return 0;
}
----
int main() {
    int total = 0;
    for (int i = 1; i <= 10; i++) {
        total += i;
    }
    cout << total << endl;
    return 0;
}
----
double average(vector<int> marks) {
    int sum = 0;
    for (int m : marks) {
        sum += m;
    }
    return (double) sum / marks.size();
}

int main() {
    cout << average({70, 81}) << endl;
    return 0;
}
----
int factorial(int n) {
    int result = 1;
    for (int i = 2; i <= n; i++) {
        result *= i;
    }
    return result;
}

int main() {
    cout << factorial(5) << endl;
    return 0;
}
----
int countEven(vector<int> nums) {
    int count = 0;
    for (int n : nums) {
        if (n % 2 == 0) {
            count++;
        }
    }
    return count;
}

int main() {
    cout << countEven({1, 2, 4, 7}) << endl;
    return 0;
}
----
int main() {
    int count = 3;
    while (count > 0) {
        cout << count << endl;
        count--;
    }
    cout << "go" << endl;
    return 0;
}
----
string flip(string text) {
    string result = "";
    for (int i = 0; i < text.size(); i++) {
        result = text[i] + result;
    }
    return result;
}

int main() {
    cout << flip("stone") << endl;
    return 0;
}
----
int area(int width, int height) {
    return width * height;
}

int main() {
    int w = 6;
    int h = 7;
    cout << "Area: " << area(w, h) << endl;
    return 0;
}
----
bool canRide(int age, int height) {
    return age >= 10 && height >= 140;
}

int main() {
    cout << canRide(10, 150) << canRide(12, 130) << endl;
    return 0;
}
----
int digitSum(int n) {
    int sum = 0;
    while (n > 0) {
        sum += n % 10;
        n = n / 10;
    }
    return sum;
}

int main() {
    cout << digitSum(472) << endl;
    return 0;
}
----
int main() {
    int marks[4] = {60, 75, 90, 45};
    int passed = 0;
    for (int i = 0; i < 4; i++) {
        if (marks[i] >= 60) {
            passed++;
        }
    }
    cout << "Passed: " << passed << endl;
    return 0;
}
----
int power(int base, int exponent) {
    int result = 1;
    for (int i = 0; i < exponent; i++) {
        result *= base;
    }
    return result;
}

int main() {
    int value = power(3, 4);
    cout << value << endl;
    return 0;
}
''')]
