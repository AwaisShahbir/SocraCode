import { describe, expect, it } from 'vitest';
import { detectLanguageMismatch } from '../src/lib/languageDetect';

describe('detectLanguageMismatch', () => {
  it('detects C++ code pasted while Python is selected', () => {
    const cppCode = `#include <iostream>\nusing namespace std;\nint main() {\n    cout << "Hi";\n    return 0;\n}`;
    expect(detectLanguageMismatch(cppCode, 'python')).toBe('cpp');
    expect(detectLanguageMismatch(cppCode, 'java')).toBe('cpp');
    expect(detectLanguageMismatch(cppCode, 'cpp')).toBeNull();
  });

  it('detects Java code pasted while Python or C++ is selected', () => {
    const javaCode = `public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hi");\n    }\n}`;
    expect(detectLanguageMismatch(javaCode, 'python')).toBe('java');
    expect(detectLanguageMismatch(javaCode, 'cpp')).toBe('java');
    expect(detectLanguageMismatch(javaCode, 'java')).toBeNull();
  });

  it('detects Python code pasted while C++ or Java is selected', () => {
    const pyCode = `def add(a, b):\n    return a + b\n`;
    expect(detectLanguageMismatch(pyCode, 'cpp')).toBe('python');
    expect(detectLanguageMismatch(pyCode, 'java')).toBe('python');
    expect(detectLanguageMismatch(pyCode, 'python')).toBeNull();
  });

  it('returns null for empty or ambiguous text', () => {
    expect(detectLanguageMismatch('', 'python')).toBeNull();
    expect(detectLanguageMismatch('x = 1', 'python')).toBeNull();
  });

  it('recognises short Python programs without functions', () => {
    for (const code of ['print("hi")', 'n = int(input("N: "))\nx = n', 'while True:\n    x = 1']) {
      expect(detectLanguageMismatch(code, 'cpp')).toBe('python');
    }
    // Broken Java or C++ keeps its language
    expect(detectLanguageMismatch('int x = 5\nif (x > 3) {\n}\n', 'java')).toBeNull();
    expect(detectLanguageMismatch('switch (x) {\n  case 1:\n    break;\n}', 'cpp')).toBeNull();
  });
});
