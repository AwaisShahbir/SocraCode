import type { SupportedLanguage } from '../../types/runner';

/** A short program with one mistake in it. */
export interface PracticeExample {
  id: string;
  language: SupportedLanguage;
  title: string;
  /** What the program should do. Never says what is wrong with it. */
  goal: string;
  topic: string;
  level: 'Easy' | 'Medium';
  /** Kind of mistake, used by "Practise this" in My progress. Not shown in the list. */
  category: string;
  code: string;
  /** Correct output, for programs that run but print the wrong result. */
  expected?: string;
}

export const EXAMPLES: PracticeExample[] = [
  {
    id: 'py-greeting',
    language: 'python',
    title: 'Greeting',
    goal: 'Prints a greeting for a name.',
    topic: 'Functions',
    level: 'Easy',
    category: 'syntax_error',
    code: `def greet(name)
    print("Hello, " + name)

greet("Sara")
`,
  },
  {
    id: 'py-shopping',
    language: 'python',
    title: 'Shopping total',
    goal: 'Adds up the prices in a basket.',
    topic: 'Variables',
    level: 'Easy',
    category: 'undefined_name',
    code: `prices = [120, 45, 80]
total = 0

for price in prices:
    total = total + price

print(totl)
`,
  },
  {
    id: 'py-birthday',
    language: 'python',
    title: 'Next birthday',
    goal: 'Prints how old someone will be next year.',
    topic: 'Text and numbers',
    level: 'Easy',
    category: 'type_error',
    code: `age = 16
next_age = age + 1

print("Next year you will be " + next_age)
`,
  },
  {
    id: 'py-average',
    language: 'python',
    title: 'Average mark',
    goal: 'Works out the average of three marks.',
    topic: 'Loops and lists',
    level: 'Medium',
    category: 'index_out_of_range',
    code: `def average(marks):
    total = 0
    for i in range(len(marks) + 1):
        total += marks[i]
    return total / len(marks)

print(average([70, 80, 90]))
`,
  },
  {
    id: 'py-price',
    language: 'python',
    title: 'Price with delivery',
    goal: 'Doubles a price, then adds 50 for delivery.',
    topic: 'Functions',
    level: 'Medium',
    category: 'missing_return',
    code: `def double(price):
    result = price * 2

final_price = double(200) + 50
print(final_price)
`,
  },
  {
    id: 'py-sum',
    language: 'python',
    title: 'Sum from 1 to 5',
    goal: 'Adds the numbers from 1 to 5. The answer should be 15.',
    topic: 'Loops',
    level: 'Medium',
    category: 'loop_boundary',
    code: `total = 0

for number in range(1, 5):
    total += number

print(total)
`,
    expected: '15',
  },
  {
    id: 'py-passes',
    language: 'python',
    title: 'Count the passes',
    goal: 'Counts the marks of 50 or more. The answer should be 3.',
    topic: 'Conditions',
    level: 'Medium',
    category: 'wrong_operator',
    code: `marks = [50, 72, 38, 90]
passes = 0

for mark in marks:
    if mark > 50:
        passes += 1

print(passes)
`,
    expected: '3',
  },
  {
    id: 'java-welcome',
    language: 'java',
    title: 'Welcome message',
    goal: 'Prints a welcome message for a student.',
    topic: 'Statements',
    level: 'Easy',
    category: 'syntax_error',
    code: `public class Solution {
    public static void main(String[] args) {
        String name = "Omar"
        System.out.println("Welcome, " + name);
    }
}
`,
  },
  {
    id: 'java-area',
    language: 'java',
    title: 'Room area',
    goal: 'Multiplies the width and height of a room.',
    topic: 'Variables',
    level: 'Easy',
    category: 'undefined_name',
    code: `public class Solution {
    public static void main(String[] args) {
        int width = 4;
        int height = 5;
        int area = width * heigth;
        System.out.println(area);
    }
}
`,
  },
  {
    id: 'java-tickets',
    language: 'java',
    title: 'Ticket count',
    goal: 'Adds one ticket to the tickets already sold.',
    topic: 'Text and numbers',
    level: 'Easy',
    category: 'type_error',
    code: `public class Solution {
    public static void main(String[] args) {
        int tickets = "25";
        tickets = tickets + 1;
        System.out.println(tickets);
    }
}
`,
  },
  {
    id: 'java-scores',
    language: 'java',
    title: 'List the scores',
    goal: 'Prints every score in an array.',
    topic: 'Loops and arrays',
    level: 'Medium',
    category: 'index_out_of_range',
    code: `public class Solution {
    public static void main(String[] args) {
        int[] scores = {12, 18, 9};
        for (int i = 0; i <= scores.length; i++) {
            System.out.println(scores[i]);
        }
    }
}
`,
  },
  {
    id: 'java-square',
    language: 'java',
    title: 'Square a number',
    goal: 'Works out the square of 6.',
    topic: 'Methods',
    level: 'Medium',
    category: 'missing_return',
    code: `public class Solution {
    static int square(int number) {
        int result = number * number;
    }

    public static void main(String[] args) {
        System.out.println(square(6));
    }
}
`,
  },
  {
    id: 'cpp-hello',
    language: 'cpp',
    title: 'Year of study',
    goal: 'Prints the year a student is in.',
    topic: 'Statements',
    level: 'Easy',
    category: 'syntax_error',
    code: `#include <iostream>

int main() {
    int year = 2
    std::cout << "Year " << year << std::endl;
    return 0;
}
`,
  },
  {
    id: 'cpp-distance',
    language: 'cpp',
    title: 'Distance travelled',
    goal: 'Multiplies speed by time.',
    topic: 'Variables',
    level: 'Easy',
    category: 'undefined_name',
    code: `#include <iostream>

int main() {
    int speed = 60;
    int hours = 3;
    int distance = speed * hour;
    std::cout << distance << std::endl;
    return 0;
}
`,
  },
  {
    id: 'cpp-books',
    language: 'cpp',
    title: 'Book count',
    goal: 'Adds two books to a shelf.',
    topic: 'Text and numbers',
    level: 'Easy',
    category: 'type_error',
    code: `#include <iostream>

int main() {
    int books = "10";
    books = books + 2;
    std::cout << books << std::endl;
    return 0;
}
`,
  },
  {
    id: 'cpp-temperatures',
    language: 'cpp',
    title: 'Temperatures',
    goal: 'Prints every temperature in a list.',
    topic: 'Loops and vectors',
    level: 'Medium',
    category: 'index_out_of_range',
    code: `#include <iostream>
#include <vector>

int main() {
    std::vector<int> temperatures = {21, 25, 19};
    for (int i = 0; i <= temperatures.size(); i++) {
        std::cout << temperatures.at(i) << std::endl;
    }
    return 0;
}
`,
  },
];
