import React from 'react';
import {
  BarChart2,
  Code2,
  GraduationCap,
  HelpCircle,
  LogIn,
  LogOut,
  Monitor,
  Moon,
  Sparkles,
  Sun,
  Terminal,
  User as UserIcon,
} from 'lucide-react';
import type { SupportedLanguage, ThemeMode, User } from '../types/runner';

export type AppView = 'practice' | 'dashboard' | 'instructor';

interface HeaderProps {
  themeMode: ThemeMode;
  onThemeChange: (mode: ThemeMode) => void;
  language: SupportedLanguage;
  onLanguageChange: (lang: SupportedLanguage) => void;
  activeView: AppView;
  onNavigate: (view: AppView) => void;
  user: User | null;
  activeAssignmentTitle?: string | null;
  onOpenAuth: (mode: 'login' | 'register') => void;
  onLogout: () => void;
  onOpenTour: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  themeMode,
  onThemeChange,
  language,
  onLanguageChange,
  activeView,
  onNavigate,
  user,
  activeAssignmentTitle,
  onOpenAuth,
  onLogout,
  onOpenTour,
}) => {
  return (
    <header
      style={{
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: 'var(--space-2)',
        padding: '8px var(--space-5)',
        minHeight: '60px',
        backgroundColor: 'var(--color-surface-glass)',
        backdropFilter: 'blur(16px)',
        WebkitBackdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--color-border)',
        position: 'relative',
        zIndex: 20,
        flexShrink: 0,
      }}
    >
      {/* Brand, Navigation & Context */}
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-3)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '34px',
              height: '34px',
              borderRadius: '10px',
              background: 'var(--color-accent-gradient)',
              color: '#FFFFFF',
              boxShadow: 'var(--shadow-accent-glow)',
            }}
            aria-hidden="true"
          >
            <Sparkles size={18} />
          </div>
          <span
            style={{
              fontWeight: 800,
              fontSize: '18px',
              letterSpacing: '-0.5px',
              background: 'linear-gradient(135deg, var(--color-text) 60%, var(--color-accent) 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
            }}
          >
            SocraCode
          </span>
        </div>

        {/* Primary Navigation */}
        <nav aria-label="Primary navigation" style={{ display: 'flex', alignItems: 'center', gap: '4px', backgroundColor: 'var(--color-surface-raised)', padding: '3px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)' }}>
          <button
            type="button"
            onClick={() => onNavigate('practice')}
            aria-current={activeView === 'practice' ? 'page' : undefined}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              padding: '5px 11px',
              borderRadius: '6px',
              border: 'none',
              fontSize: '12.5px',
              fontWeight: 700,
              backgroundColor: activeView === 'practice' ? 'var(--color-surface)' : 'transparent',
              color: activeView === 'practice' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: activeView === 'practice' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            <Code2 size={14} />
            <span>Practice</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('dashboard')}
            aria-current={activeView === 'dashboard' ? 'page' : undefined}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              padding: '5px 11px',
              borderRadius: '6px',
              border: 'none',
              fontSize: '12.5px',
              fontWeight: 700,
              backgroundColor: activeView === 'dashboard' ? 'var(--color-surface)' : 'transparent',
              color: activeView === 'dashboard' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: activeView === 'dashboard' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            <BarChart2 size={14} />
            <span>My Progress</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('instructor')}
            aria-current={activeView === 'instructor' ? 'page' : undefined}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              padding: '5px 11px',
              borderRadius: '6px',
              border: 'none',
              fontSize: '12.5px',
              fontWeight: 700,
              backgroundColor: activeView === 'instructor' ? 'var(--color-surface)' : 'transparent',
              color: activeView === 'instructor' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: activeView === 'instructor' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            <GraduationCap size={14} />
            <span>Instructor</span>
          </button>
        </nav>

        {/* Active Context Pill */}
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            padding: '3px 10px',
            fontSize: '12px',
            fontWeight: 600,
            color: 'var(--color-success)',
            background: 'rgba(16, 185, 129, 0.08)',
            border: '1px solid rgba(16, 185, 129, 0.2)',
            borderRadius: 'var(--radius-pill)',
          }}
        >
          <span className="pulsing-live-dot" aria-hidden="true" />
          <span>{activeAssignmentTitle ? `Assignment: ${activeAssignmentTitle}` : 'Free Practice'}</span>
        </div>
      </div>

      {/* Right Controls: Language, Tour, Account, Theme */}
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-2)' }}>
        {activeView === 'practice' && (
          <div
            role="group"
            aria-label="Programming Language"
            style={{
              display: 'flex',
              alignItems: 'center',
              background: 'var(--color-surface-raised)',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-pill)',
              padding: '3px',
              gap: '2px',
            }}
          >
            {(
              [
                { id: 'python', label: 'Python' },
                { id: 'java', label: 'Java' },
                { id: 'cpp', label: 'C++' },
              ] as const
            ).map((item) => {
              const isSelected = language === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onLanguageChange(item.id)}
                  aria-pressed={isSelected}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '4px',
                    padding: '3px 9px',
                    fontSize: '12px',
                    fontWeight: isSelected ? 700 : 500,
                    border: 'none',
                    borderRadius: 'var(--radius-pill)',
                    backgroundColor: isSelected ? 'var(--color-accent)' : 'transparent',
                    color: isSelected ? '#FFFFFF' : 'var(--color-text-muted)',
                  }}
                >
                  {item.id === 'python' ? <Terminal size={12} /> : <Code2 size={12} />}
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        )}

        {/* Tour Trigger */}
        <button
          type="button"
          onClick={onOpenTour}
          title="Show quick workspace tour"
          aria-label="Show quick workspace tour"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            width: '32px',
            height: '32px',
            borderRadius: 'var(--radius-pill)',
            border: '1px solid var(--color-border)',
            backgroundColor: 'var(--color-surface-raised)',
            color: 'var(--color-text-muted)',
          }}
        >
          <HelpCircle size={15} />
        </button>

        {/* Auth Status / Button */}
        {user ? (
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', padding: '3px 8px 3px 10px', borderRadius: 'var(--radius-pill)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-surface-raised)', fontSize: '12px' }}>
            <UserIcon size={13} color="var(--color-accent)" />
            <span style={{ fontWeight: 700 }}>{user.name}</span>
            <span style={{ color: 'var(--color-text-muted)', textTransform: 'capitalize' }}>({user.role})</span>
            <button
              type="button"
              onClick={onLogout}
              title="Sign out"
              aria-label="Sign out"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                border: 'none',
                background: 'transparent',
                color: 'var(--color-text-muted)',
                padding: '2px',
              }}
            >
              <LogOut size={13} />
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => onOpenAuth('login')}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '5px',
              padding: '5px 12px',
              borderRadius: 'var(--radius-pill)',
              border: '1px solid var(--color-border)',
              backgroundColor: 'var(--color-surface-raised)',
              color: 'var(--color-text)',
              fontSize: '12px',
              fontWeight: 700,
            }}
          >
            <LogIn size={13} color="var(--color-accent)" />
            <span>Sign in</span>
          </button>
        )}

        {/* Theme Segmented Switcher */}
        <div
          role="group"
          aria-label="Theme selection"
          style={{
            display: 'flex',
            alignItems: 'center',
            background: 'var(--color-surface-raised)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-pill)',
            padding: '3px',
            gap: '2px',
          }}
        >
          <button
            type="button"
            onClick={() => onThemeChange('light')}
            aria-pressed={themeMode === 'light'}
            aria-label="Light theme"
            title="Light Theme"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '28px',
              height: '28px',
              border: 'none',
              borderRadius: 'var(--radius-pill)',
              backgroundColor: themeMode === 'light' ? 'var(--color-surface)' : 'transparent',
              color: themeMode === 'light' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: themeMode === 'light' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            <Sun size={15} />
          </button>
          <button
            type="button"
            onClick={() => onThemeChange('dark')}
            aria-pressed={themeMode === 'dark'}
            aria-label="Dark theme"
            title="Dark Theme"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '28px',
              height: '28px',
              border: 'none',
              borderRadius: 'var(--radius-pill)',
              backgroundColor: themeMode === 'dark' ? 'var(--color-surface)' : 'transparent',
              color: themeMode === 'dark' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: themeMode === 'dark' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            <Moon size={15} />
          </button>
          <button
            type="button"
            onClick={() => onThemeChange('system')}
            aria-pressed={themeMode === 'system'}
            aria-label="System theme"
            title="System Preference"
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: '28px',
              height: '28px',
              border: 'none',
              borderRadius: 'var(--radius-pill)',
              backgroundColor: themeMode === 'system' ? 'var(--color-surface)' : 'transparent',
              color: themeMode === 'system' ? 'var(--color-accent)' : 'var(--color-text-muted)',
              boxShadow: themeMode === 'system' ? 'var(--shadow-sm)' : 'none',
            }}
          >
            <Monitor size={15} />
          </button>
        </div>
      </div>
    </header>
  );
};
