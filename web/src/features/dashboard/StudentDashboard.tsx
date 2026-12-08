import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Clock,
  Flame,
  HelpCircle,
  Loader2,
  Plus,
  Table as TableIcon,
  TrendingUp,
  Users,
} from 'lucide-react';
import {
  fetchAssignments,
  fetchClasses,
  fetchMyProgress,
  joinClass,
} from '../../lib/api';
import type {
  Assignment,
  ClassSummary,
  ProgressDashboard,
  User,
} from '../../types/runner';

interface StudentDashboardProps {
  user: User | null;
  onPracticeCategory: (category: string) => void;
  onOpenAssignment: (assignment: Assignment) => void;
  onGoToPractice: () => void;
  onOpenAuth: (mode: 'login' | 'register') => void;
}

function formatDuration(seconds: number | null): string {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const rem = Math.round(seconds % 60);
  return `${mins}m ${rem}s`;
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export const StudentDashboard: React.FC<StudentDashboardProps> = ({
  user,
  onPracticeCategory,
  onOpenAssignment,
  onGoToPractice,
  onOpenAuth,
}) => {
  const [progress, setProgress] = useState<ProgressDashboard | null>(null);
  const [classes, setClasses] = useState<ClassSummary[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [viewMode, setViewMode] = useState<'chart' | 'table'>('chart');
  const [joinCode, setJoinCode] = useState('');
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joinSuccess, setJoinSuccess] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const loadData = useCallback(async () => {
    try {
      const prog = await fetchMyProgress();
      setProgress(prog);
      if (user) {
        const [clsList, asgList] = await Promise.all([
          fetchClasses(),
          fetchAssignments(),
        ]);
        setClasses(clsList);
        setAssignments(asgList);
      } else {
        setClasses([]);
        setAssignments([]);
      }
    } finally {
      setIsLoading(false);
    }
  }, [user]);

  useEffect(() => {
    let cancelled = false;
    void fetchMyProgress()
      .then(async (prog) => {
        if (cancelled) return;
        setProgress(prog);
        if (user) {
          const [clsList, asgList] = await Promise.all([
            fetchClasses(),
            fetchAssignments(),
          ]);
          if (!cancelled) {
            setClasses(clsList);
            setAssignments(asgList);
          }
        } else {
          setClasses([]);
          setAssignments([]);
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [user]);

  const handleJoinClass = async (e: React.FormEvent) => {
    e.preventDefault();
    setJoinError(null);
    setJoinSuccess(null);
    if (!joinCode.trim()) {
      setJoinError('Enter a class join code.');
      return;
    }
    const res = await joinClass(joinCode.trim().toUpperCase());
    if (res.error || !res.data) {
      setJoinError(res.error || 'Could not join class.');
      return;
    }
    setJoinSuccess(`Joined ${res.data.name}.`);
    setJoinCode('');
    loadData();
  };

  if (isLoading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '10px', color: 'var(--color-text-muted)' }}>
        <Loader2 size={20} style={{ animation: 'spin 1s linear infinite' }} />
        <span>Loading your learning progress...</span>
      </div>
    );
  }

  const summary = progress?.summary;
  const concepts = progress?.concepts_to_practise || [];
  const attempts = progress?.recent_attempts || [];
  const maxScore = Math.max(1, ...concepts.map((c) => c.practice_score));

  return (
    <div style={{ height: '100%', overflowY: 'auto', padding: 'var(--space-6)' }}>
      <div style={{ maxWidth: '1160px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
        {/* Header Row */}
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-3)' }}>
          <div>
            <h1 style={{ fontSize: '24px', fontWeight: 800, letterSpacing: '-0.4px', margin: 0 }}>
              {user ? `${user.name}'s Progress` : 'Free Practice Progress'}
            </h1>
            <p style={{ fontSize: '13.5px', color: 'var(--color-text-muted)', marginTop: '4px', maxWidth: '72ch' }}>
              {user
                ? 'Track your debugging habits, concepts that need practice, and class assignments.'
                : 'Your local free-practice attempts are tracked automatically. Sign in to sync across devices or join a class.'}
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
            {!user && (
              <button
                type="button"
                onClick={() => onOpenAuth('register')}
                style={{
                  padding: '8px 14px',
                  borderRadius: 'var(--radius-control)',
                  border: '1px solid var(--color-border)',
                  backgroundColor: 'var(--color-surface)',
                  color: 'var(--color-text)',
                  fontSize: '13px',
                  fontWeight: 700,
                }}
              >
                Sign in / Join class
              </button>
            )}
            <button
              type="button"
              onClick={onGoToPractice}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '9px 16px',
                borderRadius: 'var(--radius-control)',
                border: 'none',
                background: 'var(--color-accent-gradient)',
                color: '#FFFFFF',
                fontSize: '13px',
                fontWeight: 700,
                boxShadow: 'var(--shadow-accent-glow)',
              }}
            >
              <span>Back to Practice</span>
              <ArrowRight size={14} />
            </button>
          </div>
        </div>

        {/* Top 3 Summary Cards (Section 9.4) */}
        <section aria-label="Weekly summary figures" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: 'var(--space-4)' }}>
          <div style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-4)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', color: 'var(--color-text-muted)', fontSize: '12.5px', fontWeight: 700 }}>
              <span>Bugs fixed this week</span>
              <CheckCircle2 size={16} color="var(--color-success)" />
            </div>
            <div style={{ fontSize: '28px', fontWeight: 800, marginTop: '8px' }}>
              {summary?.bugs_fixed_this_week ?? 0}
            </div>
            <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
              {summary?.bugs_fixed_delta_text || 'No bugs fixed yet this week'}
            </div>
          </div>

          <div style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-4)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', color: 'var(--color-text-muted)', fontSize: '12.5px', fontWeight: 700 }}>
              <span>Average hints per bug</span>
              <HelpCircle size={16} color="var(--color-accent)" />
            </div>
            <div style={{ fontSize: '28px', fontWeight: 800, marginTop: '8px' }}>
              {summary?.avg_hints_per_bug ?? 0}
            </div>
            <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
              {summary?.avg_hints_delta_text || 'No hints recorded yet'}
            </div>
          </div>

          <div style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-4)' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', color: 'var(--color-text-muted)', fontSize: '12.5px', fontWeight: 700 }}>
              <span>Average time to fix</span>
              <Clock size={16} color="var(--color-warning)" />
            </div>
            <div style={{ fontSize: '28px', fontWeight: 800, marginTop: '8px' }}>
              {formatDuration(summary?.avg_time_to_fix_seconds ?? null)}
            </div>
            <div style={{ fontSize: '12.5px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
              {summary?.avg_time_delta_text || 'Resolve an attempt to measure'}
            </div>
          </div>
        </section>

        {/* Concepts to Practise (Chart + Table Toggle) */}
        <section
          aria-label="Concepts to practise"
          style={{
            backgroundColor: 'var(--color-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-container)',
            padding: 'var(--space-5)',
          }}
        >
          <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-3)', marginBottom: 'var(--space-4)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <TrendingUp size={18} color="var(--color-accent)" />
              <h2 style={{ fontSize: '16px', fontWeight: 800, margin: 0 }}>Concepts to practise</h2>
            </div>

            <div role="group" aria-label="View mode" style={{ display: 'inline-flex', backgroundColor: 'var(--color-surface-raised)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-control)', padding: '2px', gap: '2px' }}>
              <button
                type="button"
                onClick={() => setViewMode('chart')}
                aria-pressed={viewMode === 'chart'}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  padding: '5px 10px',
                  border: 'none',
                  borderRadius: '6px',
                  fontSize: '12px',
                  fontWeight: 700,
                  backgroundColor: viewMode === 'chart' ? 'var(--color-surface)' : 'transparent',
                  color: viewMode === 'chart' ? 'var(--color-accent)' : 'var(--color-text-muted)',
                }}
              >
                <BarChart3 size={13} />
                <span>Chart view</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode('table')}
                aria-pressed={viewMode === 'table'}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  padding: '5px 10px',
                  border: 'none',
                  borderRadius: '6px',
                  fontSize: '12px',
                  fontWeight: 700,
                  backgroundColor: viewMode === 'table' ? 'var(--color-surface)' : 'transparent',
                  color: viewMode === 'table' ? 'var(--color-accent)' : 'var(--color-text-muted)',
                }}
              >
                <TableIcon size={13} />
                <span>Table view</span>
              </button>
            </div>
          </div>

          {concepts.length === 0 ? (
            <div style={{ padding: 'var(--space-6)', textAlign: 'center', color: 'var(--color-text-muted)', border: '1px dashed var(--color-border)', borderRadius: 'var(--radius-control)' }}>
              <p style={{ fontSize: '14px', marginBottom: '12px' }}>
                No attempts yet. Run some code and ask for a hint.
              </p>
              <button
                type="button"
                onClick={onGoToPractice}
                style={{
                  padding: '8px 16px',
                  borderRadius: 'var(--radius-control)',
                  border: 'none',
                  background: 'var(--color-accent-gradient)',
                  color: '#FFFFFF',
                  fontSize: '13px',
                  fontWeight: 700,
                }}
              >
                Open Practice Workspace
              </button>
            </div>
          ) : viewMode === 'chart' ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              {concepts.map((item) => {
                const widthPct = Math.max(8, Math.round((item.practice_score / maxScore) * 100));
                const isNeedsPractice = item.status_label === 'Needs practice';
                const isImproving = item.status_label === 'Improving';
                const statusColor = isNeedsPractice
                  ? 'var(--color-warning)'
                  : isImproving
                  ? 'var(--color-accent)'
                  : 'var(--color-success)';

                return (
                  <div
                    key={item.concept}
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'minmax(180px, 1.2fr) minmax(160px, 2fr) auto',
                      alignItems: 'center',
                      gap: 'var(--space-3)',
                      padding: '10px 12px',
                      borderRadius: 'var(--radius-control)',
                      backgroundColor: 'var(--color-surface-raised)',
                      border: '1px solid var(--color-border)',
                    }}
                  >
                    <div>
                      <div style={{ fontSize: '13.5px', fontWeight: 700 }}>{item.display_name}</div>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '11.5px', fontWeight: 700, color: statusColor, marginTop: '2px' }}>
                        {isNeedsPractice ? <Flame size={12} /> : isImproving ? <TrendingUp size={12} /> : <CheckCircle2 size={12} />}
                        <span>{item.status_label}</span>
                        <span style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>
                          • {item.attempts} attempts
                        </span>
                      </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                      <div style={{ flex: 1, height: '10px', borderRadius: '999px', backgroundColor: 'var(--color-border)', overflow: 'hidden' }}>
                        <div
                          style={{
                            width: `${widthPct}%`,
                            height: '100%',
                            backgroundColor: statusColor,
                            borderRadius: '999px',
                          }}
                        />
                      </div>
                      <span style={{ fontSize: '12px', fontWeight: 700, fontFamily: 'var(--font-mono)', minWidth: '64px', textAlign: 'right' }}>
                        {item.avg_hints} hints
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => onPracticeCategory(item.recommended_category)}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '5px',
                        padding: '6px 12px',
                        borderRadius: 'var(--radius-control)',
                        border: '1px solid var(--color-border)',
                        backgroundColor: 'var(--color-surface)',
                        color: 'var(--color-accent)',
                        fontSize: '12px',
                        fontWeight: 700,
                      }}
                    >
                      <span>Practise this</span>
                      <ArrowRight size={12} />
                    </button>
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', color: 'var(--color-text-muted)' }}>
                    <th style={{ padding: '10px 8px' }}>Concept</th>
                    <th style={{ padding: '10px 8px' }}>Status</th>
                    <th style={{ padding: '10px 8px' }}>Attempts</th>
                    <th style={{ padding: '10px 8px' }}>Avg Hints</th>
                    <th style={{ padding: '10px 8px' }}>Fixed</th>
                    <th style={{ padding: '10px 8px' }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {concepts.map((item) => (
                    <tr key={item.concept} style={{ borderBottom: '1px solid var(--color-border)' }}>
                      <td style={{ padding: '10px 8px', fontWeight: 700 }}>{item.display_name}</td>
                      <td style={{ padding: '10px 8px' }}>{item.status_label}</td>
                      <td style={{ padding: '10px 8px' }}>{item.attempts}</td>
                      <td style={{ padding: '10px 8px' }}>{item.avg_hints}</td>
                      <td style={{ padding: '10px 8px' }}>{item.resolved_count}</td>
                      <td style={{ padding: '10px 8px' }}>
                        <button
                          type="button"
                          onClick={() => onPracticeCategory(item.recommended_category)}
                          style={{
                            padding: '5px 10px',
                            borderRadius: 'var(--radius-control)',
                            border: '1px solid var(--color-border)',
                            backgroundColor: 'var(--color-surface-raised)',
                            color: 'var(--color-accent)',
                            fontSize: '12px',
                            fontWeight: 700,
                          }}
                        >
                          Practise this
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Classes & Assignments (Signed-in students) */}
        {user && user.role === 'student' && (
          <section
            aria-label="Enrolled classes and assignments"
            style={{
              backgroundColor: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-container)',
              padding: 'var(--space-5)',
              display: 'flex',
              flexDirection: 'column',
              gap: 'var(--space-4)',
            }}
          >
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-3)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Users size={18} color="var(--color-accent)" />
                <h2 style={{ fontSize: '16px', fontWeight: 800, margin: 0 }}>My Classes & Assignments</h2>
              </div>

              <form onSubmit={handleJoinClass} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <input
                  type="text"
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                  placeholder="Join code (e.g. A7K9P2)"
                  aria-label="Class join code"
                  style={{
                    padding: '7px 10px',
                    borderRadius: 'var(--radius-control)',
                    border: '1px solid var(--color-border)',
                    backgroundColor: 'var(--color-code-bg)',
                    color: 'var(--color-text)',
                    fontSize: '12.5px',
                    fontFamily: 'var(--font-mono)',
                  }}
                />
                <button
                  type="submit"
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '4px',
                    padding: '7px 12px',
                    borderRadius: 'var(--radius-control)',
                    border: 'none',
                    backgroundColor: 'var(--color-accent)',
                    color: '#FFFFFF',
                    fontSize: '12.5px',
                    fontWeight: 700,
                  }}
                >
                  <Plus size={14} />
                  <span>Join class</span>
                </button>
              </form>
            </div>

            {joinError && <div style={{ color: 'var(--color-danger)', fontSize: '12.5px', fontWeight: 600 }}>{joinError}</div>}
            {joinSuccess && <div style={{ color: 'var(--color-success)', fontSize: '12.5px', fontWeight: 600 }}>{joinSuccess}</div>}

            {classes.length === 0 ? (
              <p style={{ fontSize: '13px', color: 'var(--color-text-muted)' }}>
                You haven&apos;t joined a class yet. Ask your instructor for a 6-character join code, or continue using Free Practice.
              </p>
            ) : (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {classes.map((cls) => (
                  <span
                    key={cls.id}
                    style={{
                      padding: '5px 12px',
                      borderRadius: 'var(--radius-pill)',
                      backgroundColor: 'var(--color-surface-raised)',
                      border: '1px solid var(--color-border)',
                      fontSize: '12.5px',
                      fontWeight: 700,
                    }}
                  >
                    {cls.name} {cls.instructor_name ? `• ${cls.instructor_name}` : ''}
                  </span>
                ))}
              </div>
            )}

            {assignments.length > 0 && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 'var(--space-3)' }}>
                {assignments.map((asg) => (
                  <div
                    key={asg.id}
                    style={{
                      padding: 'var(--space-4)',
                      borderRadius: 'var(--radius-control)',
                      backgroundColor: 'var(--color-surface-raised)',
                      border: '1px solid var(--color-border)',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      gap: '10px',
                    }}
                  >
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                        <span style={{ fontSize: '14px', fontWeight: 700 }}>{asg.title}</span>
                        <span style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-accent)' }}>
                          {asg.language}
                        </span>
                      </div>
                      <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                        {asg.class_name || 'Class'} • Max hint level {asg.max_level_allowed}
                      </div>
                      <p style={{ fontSize: '12.5px', color: 'var(--color-text-muted)', marginTop: '8px', lineHeight: 1.5 }}>
                        {asg.description}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => onOpenAssignment(asg)}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        gap: '6px',
                        padding: '8px 12px',
                        borderRadius: 'var(--radius-control)',
                        border: 'none',
                        backgroundColor: 'var(--color-accent)',
                        color: '#FFFFFF',
                        fontSize: '12.5px',
                        fontWeight: 700,
                      }}
                    >
                      <BookOpen size={13} />
                      <span>Open Assignment</span>
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Recent Attempts Table (Section 9.4) */}
        <section
          aria-label="Recent attempts"
          style={{
            backgroundColor: 'var(--color-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-container)',
            padding: 'var(--space-5)',
          }}
        >
          <h2 style={{ fontSize: '16px', fontWeight: 800, margin: '0 0 14px 0' }}>Recent attempts</h2>
          {attempts.length === 0 ? (
            <p style={{ fontSize: '13px', color: 'var(--color-text-muted)' }}>
              Your debugging attempts will appear here after your first failing run.
            </p>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', color: 'var(--color-text-muted)' }}>
                    <th style={{ padding: '10px 8px' }}>Date</th>
                    <th style={{ padding: '10px 8px' }}>Language</th>
                    <th style={{ padding: '10px 8px' }}>Concept</th>
                    <th style={{ padding: '10px 8px' }}>Hints used</th>
                    <th style={{ padding: '10px 8px' }}>Time</th>
                    <th style={{ padding: '10px 8px' }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {attempts.map((att) => (
                    <tr key={att.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                      <td style={{ padding: '10px 8px', color: 'var(--color-text-muted)' }}>{formatDate(att.started_at)}</td>
                      <td style={{ padding: '10px 8px', fontWeight: 700, textTransform: 'uppercase' }}>{att.language}</td>
                      <td style={{ padding: '10px 8px', fontWeight: 600 }}>{att.concept_label}</td>
                      <td style={{ padding: '10px 8px' }}>{att.hints_used}</td>
                      <td style={{ padding: '10px 8px' }}>{formatDuration(att.time_to_fix_seconds)}</td>
                      <td style={{ padding: '10px 8px' }}>
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            fontSize: '12px',
                            fontWeight: 700,
                            color: att.status === 'Fixed' ? 'var(--color-success)' : 'var(--color-warning)',
                          }}
                        >
                          {att.status === 'Fixed' ? <CheckCircle2 size={13} /> : <AlertCircle size={13} />}
                          <span>{att.status}</span>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
