import React from 'react';
import { CircleHelp, LogOut, Settings } from 'lucide-react';
import { Logo } from './Logo';
import type { ThemeMode, User } from '../types/runner';

export type AppView = 'practice' | 'dashboard' | 'instructor' | 'settings';

interface HeaderProps {
  themeMode: ThemeMode;
  onThemeChange: (mode: ThemeMode) => void;
  activeView: AppView;
  onNavigate: (view: AppView) => void;
  user: User | null;
  onOpenAuth: (mode: 'login' | 'register') => void;
  onLogout: () => void;
  onOpenTour: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  themeMode,
  onThemeChange,
  activeView,
  onNavigate,
  user,
  onOpenAuth,
  onLogout,
  onOpenTour,
}) => {
  const views: { id: AppView; label: string }[] = [
    { id: 'practice', label: 'Practice' },
    { id: 'dashboard', label: 'My progress' },
  ];
  // Fewer choices for students: only instructors see their own area.
  if (user?.role === 'instructor') views.push({ id: 'instructor', label: 'Instructor' });

  return (
    <header className="app-header">
      <Logo />

      <nav className="main-nav" aria-label="Main">
        {views.map((view) => (
          <button
            key={view.id}
            type="button"
            onClick={() => onNavigate(view.id)}
            aria-current={activeView === view.id ? 'page' : undefined}
          >
            {view.label}
          </button>
        ))}
      </nav>

      <div className="header-actions">
        <button type="button" className="btn btn-quiet btn-small" onClick={onOpenTour} aria-label="Help" title="How SocraCode works">
          <CircleHelp size={20} />
        </button>
        <button
          type="button"
          className="btn btn-quiet btn-small"
          onClick={() => onNavigate('settings')}
          aria-label="Settings"
          aria-current={activeView === 'settings' ? 'page' : undefined}
          title="Settings"
        >
          <Settings size={20} />
        </button>
        <label>
          <span className="visually-hidden">Theme</span>
          <select
            className="select"
            value={themeMode}
            onChange={(e) => onThemeChange(e.target.value as ThemeMode)}
            title="Theme"
          >
            <option value="system">System theme</option>
            <option value="light">Light theme</option>
            <option value="dark">Dark theme</option>
          </select>
        </label>
        {user ? (
          <>
            <div className="header-user">
              <span title={user.email}>{user.name}</span>
              <small>{user.role === 'instructor' ? 'Instructor' : 'Student'}</small>
            </div>
            <button type="button" className="btn btn-small" onClick={onLogout} aria-label="Sign out" title="Sign out">
              <LogOut size={16} />
            </button>
          </>
        ) : (
          <button type="button" className="btn" onClick={() => onOpenAuth('login')}>
            Sign in
          </button>
        )}
      </div>
    </header>
  );
};
