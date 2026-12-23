import React, { useEffect, useState } from 'react';
import { Keyboard, Trash2 } from 'lucide-react';
import { Dialog } from '../../components/Dialog';
import { deleteAccount, deleteHistory } from '../../lib/api';
import { keysOf, saveShortcuts, SHORTCUTS, shortcutProblem, USUAL_SHORTCUTS, useShortcuts, type ShortcutId } from '../../lib/shortcuts';
import type { ThemeMode, User } from '../../types/runner';
import { Card } from '../dashboard/parts';

interface SettingsPageProps {
  user: User | null;
  themeMode: ThemeMode;
  onThemeChange: (mode: ThemeMode) => void;
  fontSize: number;
  fontSizes: number[];
  onFontSizeChange: (size: number) => void;
  onOpenAuth: (mode: 'login' | 'register') => void;
  onHistoryDeleted: () => void;
  onAccountDeleted: () => void;
}

const THEMES: { id: ThemeMode; label: string; note: string }[] = [
  { id: 'system', label: 'System', note: 'Follows your computer' },
  { id: 'light', label: 'Light', note: 'Dark text on a light page' },
  { id: 'dark', label: 'Dark', note: 'Light text on a dark page' },
];

type Message = { text: string; ok: boolean } | null;

const ShortcutSettings: React.FC = () => {
  const shortcuts = useShortcuts();
  const [recording, setRecording] = useState<ShortcutId | null>(null);
  const [message, setMessage] = useState<Message>(null);

  useEffect(() => {
    if (!recording) return;
    const onKeyDown = (e: KeyboardEvent) => {
      // Tab and Escape always lead out, so nobody gets stuck here with the keyboard.
      if (e.key === 'Tab' || e.key === 'Escape') {
        setRecording(null);
        setMessage({ text: 'Not changed.', ok: true });
        return;
      }
      e.preventDefault();
      e.stopPropagation();
      const keys = keysOf(e);
      if (!keys) return;
      const problem = shortcutProblem(keys, recording, shortcuts);
      if (problem) {
        setMessage({ text: problem, ok: false });
        return;
      }
      saveShortcuts({ ...shortcuts, [recording]: keys });
      setRecording(null);
      setMessage({ text: `Saved. ${SHORTCUTS.find((s) => s.id === recording)?.label}: ${keys}.`, ok: true });
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, [recording, shortcuts]);

  const isUsual = SHORTCUTS.every(({ id }) => shortcuts[id] === USUAL_SHORTCUTS[id]);

  return (
    <Card
      title="Keyboard shortcuts"
      actions={
        <button
          type="button"
          className="btn btn-small"
          disabled={isUsual}
          onClick={() => {
            saveShortcuts(USUAL_SHORTCUTS);
            setMessage({ text: 'The usual shortcuts are back.', ok: true });
          }}
        >
          Use the usual shortcuts
        </button>
      }
    >
      <ul className="setting-list">
        {SHORTCUTS.map(({ id, label }) => (
          <li key={id}>
            <span>{label}</span>
            {recording === id ? <em className="muted">Press the new keys. Esc cancels.</em> : <kbd>{shortcuts[id]}</kbd>}
            <button
              type="button"
              className="btn btn-small"
              aria-label={recording === id ? `Cancel changing: ${label}` : `Change the shortcut: ${label}`}
              onBlur={() => setRecording(null)}
              onClick={() => {
                setMessage(null);
                setRecording(recording === id ? null : id);
              }}
            >
              <Keyboard size={16} /> {recording === id ? 'Cancel' : 'Change'}
            </button>
          </li>
        ))}
        <li><span>Leave the editor</span><kbd>Esc</kbd><span className="field-note">Cannot be changed</span></li>
      </ul>
      <p className="tone" data-tone={message?.ok ? 'success' : 'danger'} role="status">{message?.text}</p>
    </Card>
  );
};

const DataSettings: React.FC<Pick<SettingsPageProps, 'onHistoryDeleted' | 'onAccountDeleted'> & { user: User }> = ({ user, onHistoryDeleted, onAccountDeleted }) => {
  const [asking, setAsking] = useState<'history' | 'account' | null>(null);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [done, setDone] = useState(false);
  const isInstructor = user.role === 'instructor';

  const open = (what: 'history' | 'account') => {
    setAsking(what);
    setPassword('');
    setError(null);
    setDone(false);
  };

  const handleDelete = async (e: React.FormEvent) => {
    e.preventDefault();
    if (asking === 'account' && !password) {
      setError('Enter your password.');
      return;
    }
    setIsDeleting(true);
    const problem = asking === 'account' ? await deleteAccount(password) : await deleteHistory();
    setIsDeleting(false);
    if (problem) {
      setError(problem);
      return;
    }
    setAsking(null);
    if (asking === 'account') onAccountDeleted();
    else {
      setDone(true);
      onHistoryDeleted();
    }
  };

  return (
    <Card title="My data">
      <p className="muted">Signed in as {user.name} ({user.email}).</p>
      <ul className="setting-list">
        <li>
          <span>
            <strong>Delete my history</strong>
            <small>Your saved programs, hints, notes and progress. Your account stays.</small>
          </span>
          <button type="button" className="btn btn-small btn-danger" onClick={() => open('history')}><Trash2 size={16} /> Delete history</button>
        </li>
        <li>
          <span>
            <strong>Delete my account</strong>
            <small>{isInstructor ? 'Everything above, your account, and all your classes and assignments.' : 'Everything above, your account and your class memberships.'}</small>
          </span>
          <button type="button" className="btn btn-small btn-danger" onClick={() => open('account')}><Trash2 size={16} /> Delete account</button>
        </li>
      </ul>
      <p className="tone" data-tone="success" role="status">{done && 'Your history is deleted.'}</p>

      {asking && (
        <Dialog title={asking === 'account' ? 'Delete your account?' : 'Delete your history?'} onClose={() => setAsking(null)}>
          <p>
            {asking === 'history'
              ? 'This removes all your saved programs, hints, notes and progress from the server.'
              : isInstructor
                ? 'This removes your account, your history, and all your classes and assignments. Your students keep their own work.'
                : 'This removes your account, your history and your class memberships from the server.'}{' '}
            It cannot be undone.
          </p>
          <form onSubmit={handleDelete}>
            {asking === 'account' && (
              <label className="field">
                Your password
                <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
              </label>
            )}
            {error && <p className="alert" role="alert">{error}</p>}
            <div className="dialog-actions">
              <button type="button" className="btn" data-autofocus onClick={() => setAsking(null)}>Keep it</button>
              <button type="submit" className="btn btn-danger" disabled={isDeleting}>
                {isDeleting ? 'Deleting' : asking === 'account' ? 'Delete account' : 'Delete history'}
              </button>
            </div>
          </form>
        </Dialog>
      )}
    </Card>
  );
};

/** Appearance, shortcuts, privacy and the student's own data. Works without an account, except for the data. */
export const SettingsPage: React.FC<SettingsPageProps> = ({
  user, themeMode, onThemeChange, fontSize, fontSizes, onFontSizeChange, onOpenAuth, onHistoryDeleted, onAccountDeleted,
}) => (
  <div className="page page-narrow">
    <div className="page-head">
      <div>
        <h1>Settings</h1>
        <p>Appearance and shortcuts are saved in this browser.</p>
      </div>
    </div>

    <Card title="Appearance">
      <fieldset className="choice-group choice-row">
        <legend>Theme</legend>
        {THEMES.map((item) => (
          <label key={item.id} className="choice">
            <input type="radio" name="theme" checked={themeMode === item.id} onChange={() => onThemeChange(item.id)} />
            <span>{item.label}<small>{item.note}</small></span>
          </label>
        ))}
      </fieldset>
      <label className="field setting-field">
        Text size in the editor
        <select value={fontSize} onChange={(e) => onFontSizeChange(Number(e.target.value))}>
          {fontSizes.map((size) => <option key={size} value={size}>{size} px</option>)}
        </select>
      </label>
      <pre className="code-block" style={{ fontSize }} aria-hidden="true"><code>print("This is how your code looks")</code></pre>
    </Card>

    <ShortcutSettings />

    <Card title="Privacy">
      <div className="privacy-text">
        <h3>On this website</h3>
        <p>Your program runs on the SocraCode server. Without an account, it is not saved.</p>
        <p>When you are signed in and a run has a problem, the server saves the program, its input, the error, the hints you open, your ratings and your notes. This makes hints and your progress page work.</p>
        <h3>In VS Code</h3>
        <p>Your program runs on your own computer. When you ask for help, the extension sends the open file's code, its language, what the program printed or its error, and the input and correct output you typed. It never sends other files. Your ratings and notes are sent when you save them.</p>
        <h3>Who can see it</h3>
        <p>If you join a class, its instructor sees your name, email and attempts, including your free practice, and can open the code of an attempt. You see who the instructor is before you join, and you can leave the class on your progress page. Then the instructor sees only your work on the assignments of that class. Other students see nothing.</p>
        <h3>Outside services</h3>
        <p>Hints come from SocraCode's own model and rules. Your code is not sent to any AI service. {import.meta.env.VITE_MONACO_PATH ? 'The fonts are' : 'The code editor is loaded from cdn.jsdelivr.net and the fonts are'} loaded from Google Fonts. Such services can see your network address, but not your code.</p>
      </div>
    </Card>

    {user ? (
      <DataSettings user={user} onHistoryDeleted={onHistoryDeleted} onAccountDeleted={onAccountDeleted} />
    ) : (
      <Card title="My data">
        <p className="muted">Sign in to delete your history or your account.</p>
        <button type="button" className="btn" style={{ marginTop: 'var(--space-3)' }} onClick={() => onOpenAuth('login')}>Sign in</button>
      </Card>
    )}
  </div>
);
