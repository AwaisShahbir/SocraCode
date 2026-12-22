import type { SupportedLanguage } from '../types/runner';

export const LANGUAGES: Record<SupportedLanguage, { label: string; fileName: string; extension: string }> = {
  python: { label: 'Python', fileName: 'main.py', extension: 'py' },
  java: { label: 'Java', fileName: 'Solution.java', extension: 'java' },
  cpp: { label: 'C++', fileName: 'main.cpp', extension: 'cpp' },
};

export const LANGUAGE_IDS = Object.keys(LANGUAGES) as SupportedLanguage[];

export function languageLabel(id: string): string {
  return LANGUAGES[id as SupportedLanguage]?.label ?? id;
}
