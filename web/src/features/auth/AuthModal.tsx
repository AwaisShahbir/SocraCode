import React, { useEffect, useState } from 'react';
import { Eye, EyeOff, GraduationCap, Sparkles, UserCheck, Users, X } from 'lucide-react';
import { loginUser, registerUser } from '../../lib/api';
import type { User, UserRole } from '../../types/runner';

interface AuthModalProps {
  isOpen: boolean;
  initialMode?: 'login' | 'register';
  onClose: () => void;
  onAuthenticated: (user: User, joinedClassId?: string | null) => void;
}

type OnboardingPath = 'solo' | 'join_class' | 'instructor';

export const AuthModal: React.FC<AuthModalProps> = ({
  isOpen,
  initialMode = 'login',
  onClose,
  onAuthenticated,
}) => {
  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [path, setPath] = useState<OnboardingPath>('solo');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setMode(initialMode);
    setError(null);
  }, [initialMode, isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!email.trim() || !email.includes('@')) {
      setError('Enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setError('Password must be at least 6 characters.');
      return;
    }

    setIsSubmitting(true);
    try {
      if (mode === 'login') {
        const res = await loginUser({ email: email.trim(), password });
        if (res.error || !res.data) {
          setError(res.error || 'Could not sign in.');
          return;
        }
        onAuthenticated(res.data.user);
        onClose();
      } else {
        if (!name.trim()) {
          setError('Enter your full name.');
          return;
        }
        if (path === 'join_class' && !joinCode.trim()) {
          setError('Enter the class join code provided by your instructor.');
          return;
        }
        const role: UserRole = path === 'instructor' ? 'instructor' : 'student';
        const res = await registerUser({
          name: name.trim(),
          email: email.trim(),
          password,
          role,
          join_code: path === 'join_class' ? joinCode.trim().toUpperCase() : undefined,
        });
        if (res.error || !res.data) {
          setError(res.error || 'Could not create account.');
          return;
        }
        onAuthenticated(res.data.user, res.data.joined_class_id);
        onClose();
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(0, 0, 0, 0.72)',
        backdropFilter: 'blur(12px)',
        WebkitBackdropFilter: 'blur(12px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 120,
        padding: 'var(--space-4)',
      }}
    >
      <div
        style={{
          backgroundColor: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 'var(--radius-container)',
          padding: '24px',
          maxWidth: '460px',
          width: '100%',
          boxShadow: 'var(--shadow-floating)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Sparkles size={18} color="var(--color-accent)" />
            <h2 id="auth-modal-title" style={{ fontSize: '18px', fontWeight: 800, margin: 0 }}>
              {mode === 'login' ? 'Sign in to SocraCode' : 'Create your SocraCode account'}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close sign in dialog"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '32px',
              height: '32px',
              borderRadius: 'var(--radius-control)',
              border: '1px solid var(--color-border)',
              backgroundColor: 'transparent',
              color: 'var(--color-text-muted)',
            }}
          >
            <X size={16} />
          </button>
        </div>

        {/* Mode Switcher */}
        <div
          role="tablist"
          aria-label="Account mode"
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 1fr',
            gap: '6px',
            padding: '4px',
            backgroundColor: 'var(--color-surface-raised)',
            borderRadius: 'var(--radius-control)',
            border: '1px solid var(--color-border)',
            marginBottom: '16px',
          }}
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            onClick={() => {
              setMode('login');
              setError(null);
            }}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: 'none',
              fontSize: '13px',
              fontWeight: 700,
              backgroundColor: mode === 'login' ? 'var(--color-surface)' : 'transparent',
              color: mode === 'login' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: mode === 'login' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            Sign in
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'register'}
            onClick={() => {
              setMode('register');
              setError(null);
            }}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: 'none',
              fontSize: '13px',
              fontWeight: 700,
              backgroundColor: mode === 'register' ? 'var(--color-surface)' : 'transparent',
              color: mode === 'register' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: mode === 'register' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            Create account
          </button>
        </div>

        <form onSubmit={handleSubmit} noValidate style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {mode === 'register' && (
            <>
              <div>
                <span style={{ display: 'block', fontSize: '12px', fontWeight: 700, marginBottom: '6px', color: 'var(--color-text-muted)' }}>
                  Choose your path
                </span>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '6px' }}>
                  {(
                    [
                      { id: 'solo', label: 'Practise solo', icon: UserCheck },
                      { id: 'join_class', label: 'Join a class', icon: Users },
                      { id: 'instructor', label: 'Instructor', icon: GraduationCap },
                    ] as const
                  ).map((item) => {
                    const Icon = item.icon;
                    const active = path === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setPath(item.id)}
                        aria-pressed={active}
                        style={{
                          display: 'flex',
                          flexDirection: 'column',
                          alignItems: 'center',
                          gap: '4px',
                          padding: '8px 6px',
                          borderRadius: 'var(--radius-control)',
                          border: active ? '1.5px solid var(--color-accent)' : '1px solid var(--color-border)',
                          backgroundColor: active ? 'rgba(99, 102, 241, 0.12)' : 'var(--color-surface-raised)',
                          color: active ? 'var(--color-accent)' : 'var(--color-text)',
                          fontSize: '11.5px',
                          fontWeight: 700,
                        }}
                      >
                        <Icon size={15} />
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '12.5px', fontWeight: 600 }}>
                <span>Full name</span>
                <input
                  type="text"
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Ada Lovelace"
                  style={{
                    padding: '9px 12px',
                    borderRadius: 'var(--radius-control)',
                    border: '1px solid var(--color-border)',
                    backgroundColor: 'var(--color-code-bg)',
                    color: 'var(--color-text)',
                  }}
                />
              </label>

              {path === 'join_class' && (
                <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '12.5px', fontWeight: 600 }}>
                  <span>Class join code</span>
                  <input
                    type="text"
                    value={joinCode}
                    onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                    placeholder="e.g. A7K9P2"
                    style={{
                      padding: '9px 12px',
                      borderRadius: 'var(--radius-control)',
                      border: '1px solid var(--color-border)',
                      backgroundColor: 'var(--color-code-bg)',
                      color: 'var(--color-text)',
                      fontFamily: 'var(--font-mono)',
                      letterSpacing: '1px',
                    }}
                  />
                </label>
              )}
            </>
          )}

          <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '12.5px', fontWeight: 600 }}>
            <span>Email</span>
            <input
              type="email"
              autoFocus={mode === 'login'}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@university.edu"
              style={{
                padding: '9px 12px',
                borderRadius: 'var(--radius-control)',
                border: '1px solid var(--color-border)',
                backgroundColor: 'var(--color-code-bg)',
                color: 'var(--color-text)',
              }}
            />
          </label>

          <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '12.5px', fontWeight: 600 }}>
            <span>Password</span>
            <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 6 characters"
                style={{
                  width: '100%',
                  padding: '9px 40px 9px 12px',
                  borderRadius: 'var(--radius-control)',
                  border: '1px solid var(--color-border)',
                  backgroundColor: 'var(--color-code-bg)',
                  color: 'var(--color-text)',
                }}
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                style={{
                  position: 'absolute',
                  right: '8px',
                  border: 'none',
                  background: 'transparent',
                  color: 'var(--color-text-muted)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  padding: '4px',
                }}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </label>

          {error && (
            <div
              role="alert"
              style={{
                padding: '8px 12px',
                borderRadius: 'var(--radius-control)',
                backgroundColor: 'rgba(239, 68, 68, 0.1)',
                border: '1px solid rgba(239, 68, 68, 0.35)',
                color: 'var(--color-danger)',
                fontSize: '12.5px',
                fontWeight: 600,
              }}
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            style={{
              marginTop: '4px',
              minHeight: '44px',
              borderRadius: 'var(--radius-control)',
              border: 'none',
              background: 'var(--color-accent-gradient)',
              color: '#FFFFFF',
              fontSize: '14px',
              fontWeight: 700,
              boxShadow: 'var(--shadow-accent-glow)',
              opacity: isSubmitting ? 0.7 : 1,
            }}
          >
            {isSubmitting
              ? 'Working...'
              : mode === 'login'
              ? 'Sign in'
              : 'Create account'}
          </button>
        </form>
      </div>
    </div>
  );
};
