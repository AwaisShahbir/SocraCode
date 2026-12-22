import React, { useEffect, useRef, useState } from 'react';
import Editor from '@monaco-editor/react';
import type { BeforeMount, OnMount } from '@monaco-editor/react';

/** A line to point out. `focus` moves the cursor there; otherwise the student keeps their place. */
export interface LineHighlight {
  line: number;
  focus: boolean;
}

interface CodeEditorProps {
  code: string;
  onChange: (value: string) => void;
  resolvedTheme: 'light' | 'dark';
  language: string;
  onRunShortcut: () => void;
  highlight: LineHighlight | null;
  fontSize: number;
}

/** Monaco themes that use the same surface colours as the rest of the app. */
const defineThemes: BeforeMount = (monaco) => {
  const rules = (keyword: string, string: string, number: string, comment: string) => [
    { token: 'keyword', foreground: keyword },
    { token: 'string', foreground: string },
    { token: 'number', foreground: number },
    { token: 'comment', foreground: comment, fontStyle: 'italic' },
  ];
  monaco.editor.defineTheme('socracode-light', {
    base: 'vs',
    inherit: true,
    rules: rules('6B35CF', '15703F', 'A84B08', '5B6B88'),
    colors: {
      'editor.background': '#FFFFFF',
      'editorGutter.background': '#E3EBF8',
      'editorLineNumber.foreground': '#526180',
      'editorLineNumber.activeForeground': '#2B5FD9',
      'editor.lineHighlightBackground': '#F1F5FC',
      'editor.lineHighlightBorder': '#00000000',
      'editorOverviewRuler.border': '#00000000',
    },
  });
  monaco.editor.defineTheme('socracode-dark', {
    base: 'vs-dark',
    inherit: true,
    rules: rules('BBA1FF', '7FDDA8', 'F6C667', '8E9DBC'),
    colors: {
      'editor.background': '#111B2E',
      'editorGutter.background': '#1B2A47',
      'editorLineNumber.foreground': '#94A6C9',
      'editorLineNumber.activeForeground': '#8FB2FF',
      'editor.lineHighlightBackground': '#182540',
      'editor.lineHighlightBorder': '#00000000',
      'editorOverviewRuler.border': '#00000000',
    },
  });
};

export const CodeEditor: React.FC<CodeEditorProps> = ({ code, onChange, resolvedTheme, language, onRunShortcut, highlight, fontSize }) => {
  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const marksRef = useRef<ReturnType<Parameters<OnMount>[0]['createDecorationsCollection']> | null>(null);
  const [isReady, setIsReady] = useState(false);
  // The editor keeps the first shortcut it is given, so it must read the newest handler from here.
  const runRef = useRef(onRunShortcut);
  useEffect(() => {
    runRef.current = onRunShortcut;
  }, [onRunShortcut]);

  const handleMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    marksRef.current = editor.createDecorationsCollection();
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => runRef.current());
    // Tab writes a tab in the editor, so Escape is the keyboard way out (WCAG 2.1.2).
    editor.addCommand(
      monaco.KeyCode.Escape,
      () => document.getElementById('run-code-button')?.focus(),
      '!suggestWidgetVisible && !findWidgetVisible && !parameterHintsVisible'
    );
    setIsReady(true);
  };

  useEffect(() => {
    const editor = editorRef.current;
    if (!isReady || !editor) return;
    if (!highlight || highlight.line > (editor.getModel()?.getLineCount() ?? 0)) {
      marksRef.current?.clear();
      return;
    }
    const { line, focus } = highlight;
    marksRef.current?.set([
      {
        range: { startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: 1 },
        options: { isWholeLine: true, className: 'hint-line', linesDecorationsClassName: 'hint-line-bar' },
      },
    ]);
    editor.revealLineInCenterIfOutsideViewport(line);
    if (focus) {
      editor.setPosition({ lineNumber: line, column: 1 });
      editor.focus();
    }
  }, [highlight, isReady]);

  return (
    <Editor
      height="100%"
      language={language}
      value={code}
      onChange={(value) => onChange(value ?? '')}
      theme={resolvedTheme === 'dark' ? 'socracode-dark' : 'socracode-light'}
      beforeMount={defineThemes}
      onMount={handleMount}
      loading={<p className="muted">Loading the editor...</p>}
      options={{
        ariaLabel: 'Code editor. Press Escape to leave the editor.',
        fontSize,
        fontFamily: "'JetBrains Mono', Consolas, monospace",
        lineHeight: 1.45,
        // At the end of the code, the wheel scrolls the page instead of stopping.
        scrollbar: { alwaysConsumeMouseWheel: false },
        minimap: { enabled: false },
        overviewRulerLanes: 0,
        hideCursorInOverviewRuler: true,
        folding: false,
        lineNumbersMinChars: 3,
        lineDecorationsWidth: 30,
        scrollBeyondLastLine: false,
        tabSize: 4,
        wordWrap: 'on',
        automaticLayout: true,
        padding: { top: 12, bottom: 12 },
        renderLineHighlight: 'line',
      }}
    />
  );
};
