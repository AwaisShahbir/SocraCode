import type { SupportedLanguage } from '../types/runner';

/**
 * Detect clear language mismatches when a user pastes Java or C++ code
 * while another language tab is selected (or Python code in Java/C++).
 * Returns the detected language if it differs strongly from `selected`, else null.
 */
export function detectLanguageMismatch(
  code: string,
  selected: SupportedLanguage
): SupportedLanguage | null {
  const src = code.trim();
  if (!src) return null;

  const looksCpp =
    /^\s*#\s*include\s*<[^>]+>/m.test(src) ||
    /\busing\s+namespace\s+std\s*;/m.test(src) ||
    /\bstd::(?:cout|cin|endl|vector|string)\b/.test(src) ||
    /\b(?:cout\s*<<|cin\s*>>)/.test(src);

  const looksJava =
    /\bpublic\s+class\s+[A-Za-z_][A-Za-z0-9_]*/.test(src) ||
    /\bpublic\s+static\s+void\s+main\s*\(/.test(src) ||
    /\bSystem\.out\.print(?:ln)?\s*\(/.test(src);

  const looksPython =
    /^\s*def\s+[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*:/m.test(src) ||
    /^\s*elif\s+.+:/m.test(src) ||
    /^\s*(?:for|while|if|else|try|with|class)\b[^;{]*:\s*(?:#.*)?$/m.test(src) ||
    /^\s*print\s*\(.*\)\s*(?:#.*)?$/m.test(src) ||
    /=\s*(?:(?:int|float|str)\s*\(\s*)?input\s*\([^;]*$/m.test(src) ||
    (/^\s*import\s+[A-Za-z_]/m.test(src) && !looksJava && !looksCpp);

  let detected: SupportedLanguage | null = null;
  if (looksCpp && !looksJava) {
    detected = 'cpp';
  } else if (looksJava && !looksCpp) {
    detected = 'java';
  } else if (looksPython && !looksJava && !looksCpp) {
    detected = 'python';
  }

  return detected && detected !== selected ? detected : null;
}
