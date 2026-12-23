import React, { useState } from 'react';
import { ArrowUp, ChevronRight, ExternalLink } from 'lucide-react';
import { Logo } from '../../components/Logo';
import { LANGUAGE_IDS, LANGUAGES } from '../../lib/languages';
import { useShortcuts } from '../../lib/shortcuts';
import type { SupportedLanguage } from '../../types/runner';
import { EXAMPLES, type PracticeExample } from './examples';

interface PracticeGuideProps {
  /** Language in the editor. The list starts with examples for it. */
  language: SupportedLanguage;
  onOpenExample: (example: PracticeExample) => void;
  onOpenTour: () => void;
}

const EXTENSION_URL = 'https://marketplace.visualstudio.com/items?itemName=AwaisShabbir.socracode-vscode';

const QUESTIONS = [
  {
    question: 'Do I need an account?',
    answer: 'Not to write and run code. You need one for hints and to see your progress.',
  },
  {
    question: 'Why do I get a question instead of the answer?',
    answer: 'You remember a mistake better when you find it yourself. If you stay stuck, each level tells you more, up to the full solution.',
  },
  {
    question: 'My program runs but prints the wrong result. Can I get a hint?',
    answer: 'Yes. Open the Input tab, fill in the expected output and run the program again.',
  },
  {
    question: 'How does my program read what a user types?',
    answer: 'Run it. When it asks something, type your answer in the Output tab and press Enter. To use the same answers every time, write them in the Input tab.',
  },
  {
    question: 'Is my code saved?',
    answer:
      'When you are signed in, a program that goes wrong is saved with its hints so you can see your progress. Without an account, your code is not saved. Use Save to keep a copy on your computer.',
  },
  {
    question: 'Where do the hints come from?',
    answer: "From SocraCode's own model and checks, using the code in your editor. Your code is not sent to an outside AI service.",
  },
];

/** Everything below the workspace: programs to practise on, and help. */
export const PracticeGuide: React.FC<PracticeGuideProps> = ({ language, onOpenExample, onOpenTour }) => {
  const shortcuts = useShortcuts();
  // The student's choice holds until the editor changes language.
  const [chosen, setChosen] = useState<{ editor: SupportedLanguage; shown: SupportedLanguage } | null>(null);
  const shown = chosen?.editor === language ? chosen.shown : language;

  return (
    <div className="guide">
      <section id="examples" className="guide-section" aria-labelledby="examples-title" tabIndex={-1}>
        <div className="guide-head">
          <div>
            <h2 id="examples-title">Practise with an example</h2>
            <p>Each program has one mistake. Open it, run it and find out what is wrong.</p>
          </div>
          <div className="segmented" role="group" aria-label="Language of the examples">
            {LANGUAGE_IDS.map((id) => (
              <button key={id} type="button" aria-pressed={shown === id} onClick={() => setChosen({ editor: language, shown: id })}>
                {LANGUAGES[id].label}
              </button>
            ))}
          </div>
        </div>
        <ul className="example-list">
          {EXAMPLES.filter((example) => example.language === shown).map((example) => (
            <li key={example.id} className="example-card">
              <h3>{example.title}</h3>
              <p>{example.goal}</p>
              <div className="example-foot">
                <span className="step-note"><span className="chip" data-tone={example.level.toLowerCase()}>{example.level}</span> {example.topic}</span>
                <button type="button" className="btn btn-small" aria-label={`Open example: ${example.title}`} onClick={() => onOpenExample(example)}>
                  Open
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="guide-section" aria-labelledby="extension-title">
        <div className="guide-head">
          <div>
            <h2 id="extension-title">Use SocraCode in VS Code</h2>
            <p>Get the same hints next to your own files. The extension is free and uses the account you have here.</p>
          </div>
          <a className="btn btn-primary" href={EXTENSION_URL} target="_blank" rel="noreferrer">
            Get the extension <ExternalLink size={16} aria-label="(opens in a new tab)" />
          </a>
        </div>
        <ol className="extension-steps">
          <li><strong>Install it</strong> from the VS Code Marketplace, or search for "SocraCode" under Extensions in VS Code.</li>
          <li><strong>Sign in</strong> in the SocraCode panel with your account from this website.</li>
          <li><strong>Open your program</strong> and choose Help me. It runs on your computer, so Python, Java or a C++ compiler must be installed.</li>
        </ol>
      </section>

      <div className="guide-columns">
        <section className="guide-section" aria-labelledby="questions-title">
          <h2 id="questions-title">Common questions</h2>
          <div className="question-list">
            {QUESTIONS.map(({ question, answer }) => (
              <details key={question}>
                <summary><ChevronRight size={16} aria-hidden="true" /> {question}</summary>
                <p>{answer}</p>
              </details>
            ))}
          </div>
        </section>

        <section className="guide-section" aria-labelledby="shortcuts-title">
          <h2 id="shortcuts-title">Keyboard shortcuts</h2>
          <div className="shortcut-list">
            <span>Run your code</span><kbd>{shortcuts.run}</kbd>
            <span>Get the next hint</span><kbd>{shortcuts.hint}</kbd>
            <span>Find in your code</span><kbd>Ctrl + F</kbd>
            <span>Turn a line into a comment</span><kbd>Ctrl + /</kbd>
            <span>Leave the editor</span><kbd>Esc</kbd>
          </div>
        </section>
      </div>

      <footer className="app-footer">
        <Logo size={24} />
        <div className="row">
          <button type="button" className="btn btn-quiet btn-small" onClick={onOpenTour}>Take the tour</button>
          <a className="btn btn-quiet btn-small" href={EXTENSION_URL} target="_blank" rel="noreferrer">VS Code extension</a>
          <button type="button" className="btn btn-quiet btn-small" onClick={() => window.scrollTo({ top: 0 })}>
            <ArrowUp size={16} /> Back to the editor
          </button>
        </div>
      </footer>
    </div>
  );
};
