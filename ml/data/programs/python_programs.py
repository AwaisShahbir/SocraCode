"""
Correct beginner programs used to train the repair ranker (written for this project).

train_ranker.py breaks each one with a single edit and learns to recognise the edit that repairs it.
Programs are separated by a line with four dashes. Training and test programs never overlap.
"""

PROGRAMS = [p.strip("\n") + "\n" for p in '''
def largest(numbers):
    best = numbers[0]
    for n in numbers:
        if n > best:
            best = n
    return best

print(largest([4, 9, 2]))
----
def smallest(values):
    low = values[0]
    for v in values:
        if v < low:
            low = v
    return low

print(smallest([4, 9, 2]))
----
def total(prices):
    result = 0
    for price in prices:
        result += price
    return result

print(total([3, 5, 8]))
----
def average(marks):
    total = 0
    for m in marks:
        total += m
    return total / len(marks)

print(average([60, 70, 95]))
----
def factorial(n):
    result = 1
    for i in range(1, n + 1):
        result *= i
    return result

print(factorial(5))
----
def count_even(numbers):
    count = 0
    for n in numbers:
        if n % 2 == 0:
            count += 1
    return count

print(count_even([1, 2, 4, 7]))
----
def count_odd(items):
    count = 0
    for item in items:
        if item % 2 != 0:
            count += 1
    return count

print(count_odd([1, 2, 4, 7, 9]))
----
def power(base, exponent):
    result = 1
    for i in range(exponent):
        result *= base
    return result

print(power(3, 4))
----
def sum_to(n):
    total = 0
    for i in range(1, n + 1):
        total += i
    return total

print(sum_to(6))
----
def area(width, height):
    result = width * height
    return result

print(area(4, 7))
----
def perimeter(width, height):
    return 2 * (width + height)

print(perimeter(4, 7))
----
def count_vowels(word):
    count = 0
    for letter in word:
        if letter in "aeiou":
            count += 1
    return count

print(count_vowels("banana"))
----
def reverse(word):
    result = ""
    for letter in word:
        result = letter + result
    return result

print(reverse("stone"))
----
def is_adult(age):
    if age >= 18:
        return True
    return False

print(is_adult(18))
print(is_adult(12))
----
def grade(score):
    if score >= 80:
        return "A"
    elif score >= 60:
        return "B"
    else:
        return "C"

print(grade(80), grade(65), grade(20))
----
def in_range(value, low, high):
    return value >= low and value <= high

print(in_range(5, 1, 5), in_range(9, 1, 5))
----
def find_index(items, target):
    for i in range(len(items)):
        if items[i] == target:
            return i
    return -1

print(find_index([5, 8, 11], 8))
----
def discount(price, percent):
    saving = price * percent / 100
    return price - saving

print(discount(200, 15))
----
def to_celsius(fahrenheit):
    return (fahrenheit - 32) * 5 / 9

print(to_celsius(212))
----
def positives(numbers):
    result = []
    for n in numbers:
        if n > 0:
            result.append(n)
    return result

print(positives([3, -1, 0, 8]))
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
def digit_sum(number):
    total = 0
    while number > 0:
        total += number % 10
        number = number // 10
    return total

print(digit_sum(583))
----
def countdown(start):
    result = []
    while start > 0:
        result.append(start)
        start -= 1
    return result

print(countdown(4))
----
def longest(words):
    best = ""
    for word in words:
        if len(word) > len(best):
            best = word
    return best

print(longest(["sun", "planet", "moon"]))
----
def shortest(words):
    best = words[0]
    for word in words:
        if len(word) < len(best):
            best = word
    return best

print(shortest(["planet", "sun", "moon"]))
----
def fizz(n):
    result = []
    for i in range(1, n + 1):
        if i % 3 == 0:
            result.append("fizz")
        else:
            result.append(i)
    return result

print(fizz(6))
----
def double_all(numbers):
    result = []
    for n in numbers:
        result.append(n * 2)
    return result

print(double_all([1, 5, 9]))
----
def product(numbers):
    result = 1
    for n in numbers:
        result *= n
    return result

print(product([2, 5, 7]))
----
def price_with_tax(price, tax):
    extra = price * tax
    total = price + extra
    return total

print(price_with_tax(50, 0.2))
----
def difference(numbers):
    high = numbers[0]
    low = numbers[0]
    for n in numbers:
        if n > high:
            high = n
        if n < low:
            low = n
    return high - low

print(difference([4, 11, 6, 2]))
----
def fibonacci(n):
    a = 0
    b = 1
    for i in range(n):
        c = a + b
        a = b
        b = c
    return a

print(fibonacci(8))
----
def sum_even(limit):
    total = 0
    for i in range(limit + 1):
        if i % 2 == 0:
            total += i
    return total

print(sum_even(10))
----
def ticket(age):
    if age < 6:
        return 0
    if age < 18:
        return 5
    return 10

print(ticket(6), ticket(17), ticket(18), ticket(3))
----
def can_ride(height, age):
    if height >= 140 and age >= 10:
        return "yes"
    return "no"

print(can_ride(150, 12), can_ride(150, 8))
----
def is_weekend(day):
    return day == "Saturday" or day == "Sunday"

print(is_weekend("Sunday"), is_weekend("Monday"))
----
def repeat(word, times):
    result = ""
    for i in range(times):
        result += word
    return result

print(repeat("ha", 3))
----
def squares(n):
    result = []
    for i in range(1, n + 1):
        result.append(i * i)
    return result

print(squares(4))
----
def count_long(words, limit):
    count = 0
    for word in words:
        if len(word) > limit:
            count += 1
    return count

print(count_long(["tea", "coffee", "milk"], 3))
----
def pay(hours, rate):
    if hours > 40:
        extra = hours - 40
        return 40 * rate + extra * rate * 2
    return hours * rate

print(pay(45, 10), pay(30, 10))
----
def bmi(weight, height):
    return round(weight / (height * height), 1)

print(bmi(70, 1.75))
----
def merge(first, second):
    result = []
    for x in first:
        result.append(x)
    for y in second:
        result.append(y)
    return result

print(merge([1, 2], [3]))
----
def second_largest(numbers):
    first = 0
    second = 0
    for n in numbers:
        if n > first:
            second = first
            first = n
        elif n > second:
            second = n
    return second

print(second_largest([5, 9, 7, 3]))
----
def multiples(number, limit):
    result = []
    for i in range(1, limit + 1):
        result.append(number * i)
    return result

print(multiples(6, 4))
----
def seconds(hours, minutes):
    total = hours * 3600 + minutes * 60
    return total

print(seconds(2, 15))
----
def is_sorted(items):
    for i in range(len(items) - 1):
        if items[i] > items[i + 1]:
            return False
    return True

print(is_sorted([1, 4, 6]), is_sorted([1, 7, 6]))
----
def remove_spaces(sentence):
    result = ""
    for letter in sentence:
        if letter != " ":
            result += letter
    return result

print(remove_spaces("a b c"))
----
def shipping(weight):
    cost = 5
    if weight > 10:
        cost = cost + (weight - 10) * 2
    return cost

print(shipping(14), shipping(3))
----
def passed(scores, limit):
    names = 0
    for score in scores:
        if score >= limit:
            names += 1
    return names

print(passed([50, 49, 77], 50))
----
def dot(a, b):
    total = 0
    for i in range(len(a)):
        total += a[i] * b[i]
    return total

print(dot([1, 2, 3], [4, 5, 6]))
----
def savings(months, amount):
    balance = 0
    for month in range(months):
        balance += amount
    return balance

print(savings(12, 25))
----
temps = [21, 25, 19]
hottest = temps[0]
for t in temps:
    if t > hottest:
        hottest = t
print(hottest)
----
items = [3, 4, 5]
total = 0
for item in items:
    total += item
print(total)
----
n = 5
answer = 1
while n > 0:
    answer *= n
    n -= 1
print(answer)
----
word = "level"
backwards = ""
for letter in word:
    backwards = letter + backwards
print(word == backwards)
----
def leap(year):
    if year % 400 == 0:
        return True
    if year % 100 == 0:
        return False
    return year % 4 == 0

print(leap(2024), leap(1900), leap(2000))
----
def absolute(x):
    if x < 0:
        return -x
    return x

print(absolute(-4), absolute(3))
----
def split_bill(amount, people, tip):
    full = amount + tip
    share = full / people
    return share

print(split_bill(90, 3, 12))
----
def common(first, second):
    count = 0
    for x in first:
        if x in second:
            count += 1
    return count

print(common([1, 2, 3], [2, 3, 4]))
----
def distance(speed, time):
    return speed * time

print(distance(60, 3))
----
def table_sum(rows):
    total = 0
    for row in rows:
        for cell in row:
            total += cell
    return total

print(table_sum([[1, 2], [3, 4]]))
'''.split("\n----\n")]
