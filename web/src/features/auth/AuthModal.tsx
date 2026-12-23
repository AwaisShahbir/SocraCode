import React, { useEffect, useState } from 'react';
import { CircleAlert, Eye, EyeOff } from 'lucide-react';
import { Dialog } from '../../components/Dialog';
import { loginUser, lookUpClass, needsInstructorCode, registerUser } from '../../lib/api';
import type { ClassPreview, User } from '../../types/runner';
import { JoinCheck } from './JoinCheck';

interface AuthModalProps {
  initialMode?: 'login' | 'register';
  /** Why the student is asked to sign in, for example "to get hints". */
  reason?: string | null;
  onClose: () => void;
  onAuthenticated: (user: User) => void;
}

type Path = 'solo' | 'join_class' | 'instructor';
type FieldName = 'name' | 'joinCode' | 'instructorCode' | 'email' | 'password';

const PATHS: { id: Path; label: string; note: string }[] = [
  { id: 'solo', label: 'Practise on my own', note: 'Hints and a personal progress page' },
  { id: 'join_class', label: 'Join a class', note: 'You need the code from your instructor' },
  { id: 'instructor', label: 'I am an instructor', note: 'Create classes and assignments for your students' },
];

export const AuthModal: React.FC<AuthModalProps> = ({ initialMode = 'login', reason, onClose, onAuthenticated }) => {
  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [path, setPath] = useState<Path>('solo');
  const [values, setValues] = useState<Record<FieldName, string>>({ name: '', joinCode: '', instructorCode: '', email: '', password: '' });
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [codeNeeded, setCodeNeeded] = useState(false);
  // The class to confirm before the account is created.
  const [joining, setJoining] = useState<ClassPreview | null>(null);
  const isLogin = mode === 'login';

  useEffect(() => {
    let cancelled = false;
    void needsInstructorCode().then((needed) => {
      if (!cancelled) setCodeNeeded(needed);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const findErrors = (): Partial<Record<FieldName, string>> => {
    const found: Partial<Record<FieldName, string>> = {};
    if (!isLogin && !values.name.trim()) found.name = 'Enter your name.';
    if (!isLogin && path === 'join_class' && !values.joinCode.trim()) found.joinCode = 'Enter the class code from your instructor.';
    if (!isLogin && path === 'instructor' && codeNeeded && !values.instructorCode.trim()) found.instructorCode = 'Enter the instructor code.';
    if (!/^\S+@\S+\.\S+$/.test(values.email.trim())) found.email = 'Enter an email address like name@example.com.';
    if (!values.password) found.password = 'Enter your password.';
    else if (!isLogin && values.password.length < 6) found.password = 'Use at least 6 characters.';
    return found;
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setServerError(null);
    const found = findErrors();
    setErrors(found);
    const first = Object.keys(found)[0];
    if (first) {
      document.getElementById(`auth-${first}`)?.focus();
      return;
    }

    if (!isLogin && path === 'join_class') {
      setIsSubmitting(true);
      const { data, error } = await lookUpClass(values.joinCode);
      setIsSubmitting(false);
      if (data) setJoining(data);
      else setErrors({ joinCode: error });
      return;
    }
    await openAccount();
  };

  const openAccount = async () => {
    setIsSubmitting(true);
    const account = { email: values.email.trim(), password: values.password };
    const res = isLogin
      ? await loginUser(account)
      : await registerUser({
          ...account,
          name: values.name.trim(),
          role: path === 'instructor' ? 'instructor' : 'student',
          join_code: path === 'join_class' ? values.joinCode.trim().toUpperCase() : undefined,
          instructor_code: path === 'instructor' && codeNeeded ? values.instructorCode.trim() : undefined,
        });
    setIsSubmitting(false);
    if (res.error || !res.data) {
      setJoining(null);
      setServerError(typeof res.error === 'string' ? res.error : 'Check the details and try again.');
      return;
    }
    onClose();
    onAuthenticated(res.data.user);
  };

  const field = (name: FieldName, label: string, props: React.InputHTMLAttributes<HTMLInputElement>, note?: string) => (
    <div className="field">
      <label htmlFor={`auth-${name}`}>{label}</label>
      <input
        id={`auth-${name}`}
        value={values[name]}
        onChange={(e) => {
          setValues((prev) => ({ ...prev, [name]: e.target.value }));
          setErrors((prev) => ({ ...prev, [name]: undefined }));
        }}
        aria-invalid={Boolean(errors[name])}
        aria-describedby={errors[name] || note ? `auth-${name}-note` : undefined}
        {...props}
      />
      {errors[name] ? (
        <span className="field-error" id={`auth-${name}-note`}>
          <CircleAlert size={14} /> {errors[name]}
        </span>
      ) : (
        note && <span className="field-note" id={`auth-${name}-note`}>{note}</span>
      )}
    </div>
  );

  if (joining) {
    return (
      <Dialog key="join" title={`Join "${joining.name}"?`} onClose={onClose}>
        <JoinCheck preview={joining} />
        <div className="dialog-actions">
          <button type="button" className="btn" data-autofocus onClick={() => setJoining(null)}>Back</button>
          <button type="button" className="btn btn-primary" disabled={isSubmitting} onClick={() => void openAccount()}>
            {isSubmitting ? 'Creating account...' : 'Join and create account'}
          </button>
        </div>
      </Dialog>
    );
  }

  return (
    <Dialog key="form" title={isLogin ? 'Sign in' : 'Create your account'} onClose={onClose}>
      <p>{reason ?? (isLogin ? 'Hints and progress are saved to your account.' : 'You need an account to use hints and save your progress.')}</p>
      <form onSubmit={handleSubmit} noValidate>
        {!isLogin && (
          <fieldset className="choice-group">
            <legend>How will you use SocraCode?</legend>
            {PATHS.map((item) => (
              <label key={item.id} className="choice">
                <input type="radio" name="auth-path" checked={path === item.id} onChange={() => setPath(item.id)} />
                <span>
                  {item.label}
                  <small>{item.note}</small>
                </span>
              </label>
            ))}
          </fieldset>
        )}
        {!isLogin && field('name', 'Name', { type: 'text', autoComplete: 'name' })}
        {!isLogin && path === 'join_class' && field('joinCode', 'Class code', { type: 'text', autoComplete: 'off' }, '6 letters and numbers')}
        {!isLogin && path === 'instructor' && codeNeeded && field('instructorCode', 'Instructor code', { type: 'password', autoComplete: 'off' }, 'Ask the person who runs this SocraCode server')}
        {field('email', 'Email', { type: 'email', autoComplete: 'email', ...(isLogin ? { 'data-autofocus': true } : {}) } as React.InputHTMLAttributes<HTMLInputElement>)}
        {field(
          'password',
          'Password',
          { type: showPassword ? 'text' : 'password', autoComplete: isLogin ? 'current-password' : 'new-password' },
          isLogin ? undefined : 'At least 6 characters'
        )}
        <div>
          <button type="button" className="btn btn-quiet btn-small" onClick={() => setShowPassword((prev) => !prev)}>
            {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            {showPassword ? 'Hide password' : 'Show password'}
          </button>
        </div>
        {serverError && <div className="alert" role="alert">{serverError}</div>}
        <button type="submit" className="btn btn-primary btn-large" disabled={isSubmitting}>
          {isSubmitting ? (isLogin ? 'Signing in...' : 'Creating account...') : isLogin ? 'Sign in' : 'Create account'}
        </button>
      </form>
      <p style={{ marginTop: 'var(--space-4)' }}>
        {isLogin ? 'New to SocraCode? ' : 'Already have an account? '}
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            setMode(isLogin ? 'register' : 'login');
            setErrors({});
            setServerError(null);
          }}
        >
          {isLogin ? 'Create an account' : 'Sign in instead'}
        </button>
      </p>
    </Dialog>
  );
};
