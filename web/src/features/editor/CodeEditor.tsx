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
  monaco.editor.defineTheme('socracode-light', {
    base: 'vs',
    inherit: true,
    rules: [],
    colors: { 'editor.background': '#FFFFFF', 'editorLineNumber.foreground': '#4A5260' },
  });
  monaco.editor.defineTheme('socracode-dark', {
    base: 'vs-dark',
    inherit: true,
    rules: [],
    colors: { 'editor.background': '#171C24', 'editorLineNumber.foreground': '#A3ACBB' },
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
