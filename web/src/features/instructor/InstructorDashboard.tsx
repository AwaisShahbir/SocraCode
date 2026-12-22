import React, { useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  Check,
  Copy,
  Download,
  Eye,
  GraduationCap,
  Loader2,
  Lock,
  Plus,
  Search,
  Table as TableIcon,
  Users,
  X,
} from 'lucide-react';
import {
  createAssignment,
  createClass,
  downloadClassCsv,
  fetchAssignments,
  fetchClassAttemptDetail,
  fetchClassDashboard,
  fetchClasses,
} from '../../lib/api';
import type {
  Assignment,
  ClassAttemptDetail,
  ClassDashboard,
  ClassSummary,
  SupportedLanguage,
  User,
} from '../../types/runner';

interface InstructorDashboardProps {
  user: User | null;
  onOpenAuth: (mode: 'login' | 'register') => void;
}

type SortKey = 'name' | 'attempts_count' | 'resolved_count' | 'avg_hints';

export const InstructorDashboard: React.FC<InstructorDashboardProps> = ({
  user,
  onOpenAuth,
}) => {
  const [classes, setClasses] = useState<ClassSummary[]>([]);
  const [selectedClassId, setSelectedClassId] = useState<string>('');
  const [dashboard, setDashboard] = useState<ClassDashboard | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(false);

  // Create class state
  const [newClassName, setNewClassName] = useState('');
  const [classMessage, setClassMessage] = useState<string | null>(null);
  const [copiedJoinCode, setCopiedJoinCode] = useState(false);

  // Assignment modal state
  const [showAssignmentForm, setShowAssignmentForm] = useState(false);
  const [asgTitle, setAsgTitle] = useState('');
  const [asgLang, setAsgLang] = useState<SupportedLanguage>('python');
  const [asgDesc, setAsgDesc] = useState('');
  const [asgStarter, setAsgStarter] = useState('def solve(n):\n    # Write your solution\n    pass\n');
  const [asgRefSolution, setAsgRefSolution] = useState('');
  const [asgConstraints, setAsgConstraints] = useState('');
  const [asgMaxLevel, setAsgMaxLevel] = useState(4);
  const [asgError, setAsgError] = useState<string | null>(null);

  // Student filtering & sorting
  const [studentQuery, setStudentQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('name');
  const [sortAsc, setSortAsc] = useState(true);
  const [heatView, setHeatView] = useState<'chart' | 'table'>('chart');

  // Attempt drill-down modal (Section 9.4 explicit View attempt)
  const [attemptDetail, setAttemptDetail] = useState<ClassAttemptDetail | null>(null);
  const [loadingAttemptDetail, setLoadingAttemptDetail] = useState(false);

  useEffect(() => {
    if (!user || user.role !== 'instructor') return;
    let cancelled = false;
    void fetchClasses()
      .then((list) => {
        if (cancelled) return;
        setClasses(list);
        if (list.length > 0 && !list.some((c) => c.id === selectedClassId)) {
          setSelectedClassId(list[0].id);
        }
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [user, selectedClassId]);

  useEffect(() => {
    if (!selectedClassId || !user || user.role !== 'instructor') {
      return;
    }
    let cancelled = false;
    void Promise.all([
      fetchClassDashboard(selectedClassId),
      fetchAssignments(selectedClassId),
    ])
      .then(([dash, asgs]) => {
        if (!cancelled) {
          setDashboard(dash);
          setAssignments(asgs);
        }
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [selectedClassId, user]);

  const sortedStudents = useMemo(() => {
    if (!dashboard) return [];
    const q = studentQuery.trim().toLowerCase();
    const filtered = dashboard.students.filter(
      (s) => s.name.toLowerCase().includes(q) || s.email.toLowerCase().includes(q)
    );
    return [...filtered].sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (typeof av === 'string' && typeof bv === 'string') {
        return sortAsc ? av.localeCompare(bv) : bv.localeCompare(av);
      }
      return sortAsc ? Number(av) - Number(bv) : Number(bv) - Number(av);
    });
  }, [dashboard, studentQuery, sortKey, sortAsc]);

  if (!user || user.role !== 'instructor') {
    return (
      <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 'var(--space-6)' }}>
        <div style={{ maxWidth: '460px', width: '100%', backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: '28px', textAlign: 'center' }}>
          <GraduationCap size={32} color="var(--color-accent)" style={{ marginBottom: '12px' }} />
          <h1 style={{ fontSize: '20px', fontWeight: 600, margin: '0 0 8px 0' }}>Instructor Workspace</h1>
          <p style={{ fontSize: '14px', color: 'var(--color-text-muted)', lineHeight: 1.6, marginBottom: '18px' }}>
            Sign in with an instructor account to create classes, publish assignments with server-only reference solutions, review concept heatmaps, and export CSV reports.
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: '10px' }}>
            <button
              type="button"
              onClick={() => onOpenAuth('login')}
              style={{
                padding: '9px 16px',
                borderRadius: 'var(--radius-control)',
                border: '1px solid var(--color-border)',
                backgroundColor: 'var(--color-surface-raised)',
                color: 'var(--color-text)',
                fontSize: '14px',
                fontWeight: 600,
              }}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => onOpenAuth('register')}
              style={{
                padding: '9px 16px',
                borderRadius: 'var(--radius-control)',
                border: 'none',
                background: 'var(--color-accent)',
                color: 'var(--color-on-accent)',
                fontSize: '14px',
                fontWeight: 600,
              }}
            >
              Create instructor account
            </button>
          </div>
        </div>
      </div>
    );
  }

  const handleCreateClass = async (e: React.FormEvent) => {
    e.preventDefault();
    setClassMessage(null);
    if (!newClassName.trim()) return;
    const res = await createClass(newClassName.trim());
    if (res.data) {
      setClasses((prev) => [res.data!, ...prev]);
      setSelectedClassId(res.data.id);
      setNewClassName('');
      setClassMessage(`Created "${res.data.name}" with join code ${res.data.join_code}`);
    } else {
      setClassMessage(res.error || 'Could not create class.');
    }
  };

  const handleSaveAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    setAsgError(null);
    if (!selectedClassId) {
      setAsgError('Create or select a class first.');
      return;
    }
    if (!asgTitle.trim() || !asgDesc.trim()) {
      setAsgError('Title and description are required.');
      return;
    }

    const res = await createAssignment({
      class_id: selectedClassId,
      title: asgTitle.trim(),
      language: asgLang,
      description: asgDesc.trim(),
      starter_code: asgStarter,
      reference_solution: asgRefSolution.trim() ? asgRefSolution : undefined,
      constraints: asgConstraints.trim(),
      max_level_allowed: asgMaxLevel,
    });

    if (res.error || !res.data) {
      setAsgError(res.error || 'Could not save assignment.');
      return;
    }

    setAssignments((prev) => [res.data!, ...prev]);
    setAsgTitle('');
    setAsgDesc('');
    setAsgRefSolution('');
    setAsgConstraints('');
    setShowAssignmentForm(false);
  };

  const handleViewAttempt = async (attemptId: string) => {
    if (!selectedClassId) return;
    setLoadingAttemptDetail(true);
    try {
      const detail = await fetchClassAttemptDetail(selectedClassId, attemptId);
      setAttemptDetail(detail);
    } finally {
      setLoadingAttemptDetail(false);
    }
  };

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortAsc((prev) => !prev);
    } else {
      setSortKey(key);
      setSortAsc(true);
    }
  };

  const selectedClass = classes.find((c) => c.id === selectedClassId) || null;
  const conceptHeat = dashboard?.concept_heat || [];
  const maxHeatAttempts = Math.max(1, ...conceptHeat.map((c) => c.attempts));

  return (
    <div style={{ height: '100%', overflowY: 'auto', padding: 'var(--space-6)' }}>
      <div style={{ maxWidth: '1200px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 'var(--space-6)' }}>
        {/* Top Bar: Class Creation & Selection */}
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-4)' }}>
          <div>
            <h1 style={{ fontSize: '24px', fontWeight: 600, margin: 0 }}>Instructor dashboard</h1>
            <p style={{ fontSize: '14px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
              Manage classes, assignments with hidden reference solutions, and student progress.
            </p>
          </div>

          <form onSubmit={handleCreateClass} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <input
              type="text"
              value={newClassName}
              onChange={(e) => setNewClassName(e.target.value)}
              placeholder="New class name (e.g. CS101)"
              aria-label="New class name"
              style={{
                padding: '8px 12px',
                borderRadius: 'var(--radius-control)',
                border: '1px solid var(--color-border)',
                backgroundColor: 'var(--color-surface)',
                color: 'var(--color-text)',
                fontSize: '14px',
              }}
            />
            <button
              type="submit"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '5px',
                padding: '8px 14px',
                borderRadius: 'var(--radius-control)',
                border: 'none',
                background: 'var(--color-accent)',
                color: 'var(--color-on-accent)',
                fontSize: '14px',
                fontWeight: 600,
              }}
            >
              <Plus size={14} />
              <span>Create class</span>
            </button>
          </form>
        </div>

        {classMessage && (
          <div style={{ padding: '10px 14px', borderRadius: 'var(--radius-control)', backgroundColor: 'var(--color-surface-raised)', border: '1px solid var(--color-success)', color: 'var(--color-success)', fontSize: '14px', fontWeight: 600 }}>
            {classMessage}
          </div>
        )}

        {/* Class Controls */}
        {isLoading ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--color-text-muted)' }}>
            <Loader2 size={16} style={{ animation: 'spin 1s linear infinite' }} />
            <span>Loading classes...</span>
          </div>
        ) : classes.length === 0 ? (
          <div style={{ padding: 'var(--space-6)', backgroundColor: 'var(--color-surface)', border: '1px dashed var(--color-border)', borderRadius: 'var(--radius-container)', textAlign: 'center', color: 'var(--color-text-muted)' }}>
            No classes yet. Create your first class above to generate a student join code.
          </div>
        ) : (
          <>
            <div
              style={{
                display: 'flex',
                flexWrap: 'wrap',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 'var(--space-3)',
                padding: 'var(--space-4)',
                backgroundColor: 'var(--color-surface)',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius-container)',
              }}
            >
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-3)' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '14px', fontWeight: 600 }}>
                  <span>Active class:</span>
                  <select
                    value={selectedClassId}
                    onChange={(e) => setSelectedClassId(e.target.value)}
                    style={{
                      minHeight: '36px', padding: '0 12px',
                      borderRadius: 'var(--radius-control)',
                      border: '1px solid var(--color-border)',
                      backgroundColor: 'var(--color-surface-raised)',
                      color: 'var(--color-text)',
                      fontWeight: 600,
                    }}
                  >
                    {classes.map((cls) => (
                      <option key={cls.id} value={cls.id}>
                        {cls.name} ({cls.student_count} students)
                      </option>
                    ))}
                  </select>
                </label>

                {selectedClass && (
                  <button
                    type="button"
                    onClick={() => {
                      void navigator.clipboard.writeText(selectedClass.join_code).catch(() => undefined);
                      setCopiedJoinCode(true);
                      setTimeout(() => setCopiedJoinCode(false), 1500);
                    }}
                    title="Copy student join code"
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      minHeight: '36px', padding: '0 12px',
                      borderRadius: 'var(--radius-pill)',
                      border: '1px solid var(--color-border)',
                      backgroundColor: 'var(--color-surface-raised)',
                      color: 'var(--color-text)',
                      fontSize: '14px',
                      fontWeight: 600,
                      fontFamily: 'var(--font-mono)',
                    }}
                  >
                    <span>Join code: {selectedClass.join_code}</span>
                    {copiedJoinCode ? <Check size={13} color="var(--color-success)" /> : <Copy size={13} />}
                  </button>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
                <button
                  type="button"
                  onClick={() => setShowAssignmentForm((prev) => !prev)}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '6px',
                    padding: '8px 14px',
                    borderRadius: 'var(--radius-control)',
                    border: '1px solid var(--color-border)',
                    backgroundColor: 'var(--color-surface-raised)',
                    color: 'var(--color-text)',
                    fontSize: '14px',
                    fontWeight: 600,
                  }}
                >
                  <Plus size={14} />
                  <span>{showAssignmentForm ? 'Close assignment form' : 'New assignment'}</span>
                </button>

                {selectedClass && (
                  <button
                    type="button"
                    onClick={() => downloadClassCsv(selectedClass.id, selectedClass.name)}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      padding: '8px 14px',
                      borderRadius: 'var(--radius-control)',
                      border: 'none',
                      backgroundColor: 'var(--color-accent)',
                      color: 'var(--color-on-accent)',
                      fontSize: '14px',
                      fontWeight: 600,
                    }}
                  >
                    <Download size={14} />
                    <span>Export CSV</span>
                  </button>
                )}
              </div>
            </div>

            {/* Assignment Creator Form (Section 9.4) */}
            {showAssignmentForm && (
              <section
                aria-label="Create assignment"
                style={{
                  backgroundColor: 'var(--color-surface)',
                  border: '1px solid var(--color-accent)',
                  borderRadius: 'var(--radius-container)',
                  padding: 'var(--space-5)',
                }}
              >
                <h2 style={{ fontSize: '16px', fontWeight: 600, margin: '0 0 14px 0' }}>
                  Create Assignment
                </h2>
                <form onSubmit={handleSaveAssignment} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '14px' }}>
                  <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span>Title</span>
                    <input
                      type="text"
                      value={asgTitle}
                      onChange={(e) => setAsgTitle(e.target.value)}
                      placeholder="Lab 2: Array Bounds"
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span>Language</span>
                    <select
                      value={asgLang}
                      onChange={(e) => setAsgLang(e.target.value as SupportedLanguage)}
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)' }}
                    >
                      <option value="python">Python</option>
                      <option value="java">Java</option>
                      <option value="cpp">C++</option>
                    </select>
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span>Maximum hint level (1–5)</span>
                    <select
                      value={asgMaxLevel}
                      onChange={(e) => setAsgMaxLevel(Number(e.target.value))}
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)' }}
                    >
                      <option value={1}>Level 1 (Nudge only)</option>
                      <option value={2}>Level 2 (Up to Concept)</option>
                      <option value={3}>Level 3 (Up to Location)</option>
                      <option value={4}>Level 4 (Up to Worked Example)</option>
                      <option value={5}>Level 5 (Allow Full Solution)</option>
                    </select>
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span>Constraints</span>
                    <input
                      type="text"
                      value={asgConstraints}
                      onChange={(e) => setAsgConstraints(e.target.value)}
                      placeholder="e.g. Iterative only, no built-in max()"
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)' }}
                    />
                  </label>

                  <label style={{ gridColumn: '1 / -1', display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span>Description</span>
                    <textarea
                      rows={2}
                      value={asgDesc}
                      onChange={(e) => setAsgDesc(e.target.value)}
                      placeholder="Describe the goal and edge cases for students..."
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span>Starter code</span>
                    <textarea
                      rows={5}
                      value={asgStarter}
                      onChange={(e) => setAsgStarter(e.target.value)}
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)', fontFamily: 'var(--font-mono)', fontSize: '12px' }}
                    />
                  </label>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', fontWeight: 600 }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                      <Lock size={13} color="var(--color-warning)" />
                      <span>Reference solution (Hidden from students)</span>
                    </span>
                    <textarea
                      rows={5}
                      value={asgRefSolution}
                      onChange={(e) => setAsgRefSolution(e.target.value)}
                      placeholder="Stored server-side only. Never sent to browsers or extensions."
                      style={{ padding: '8px 10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', color: 'var(--color-text)', fontFamily: 'var(--font-mono)', fontSize: '12px' }}
                    />
                  </label>

                  {asgError && (
                    <div style={{ gridColumn: '1 / -1', color: 'var(--color-danger)', fontSize: '14px', fontWeight: 600 }}>
                      {asgError}
                    </div>
                  )}

                  <div style={{ gridColumn: '1 / -1', display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                    <button
                      type="button"
                      onClick={() => setShowAssignmentForm(false)}
                      style={{ padding: '8px 14px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'transparent', color: 'var(--color-text-muted)', fontSize: '14px', fontWeight: 600 }}
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      style={{ padding: '8px 18px', borderRadius: 'var(--radius-control)', border: 'none', background: 'var(--color-accent)', color: 'var(--color-on-accent)', fontSize: '14px', fontWeight: 600 }}
                    >
                      Save assignment
                    </button>
                  </div>
                </form>
              </section>
            )}

            {/* Published Assignments */}
            {assignments.length > 0 && (
              <section aria-label="Class assignments" style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-4)' }}>
                <h2 style={{ fontSize: '15px', fontWeight: 600, margin: '0 0 10px 0' }}>
                  Assignments ({assignments.length})
                </h2>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '10px' }}>
                  {assignments.map((a) => (
                    <div key={a.id} style={{ padding: '12px', borderRadius: 'var(--radius-control)', backgroundColor: 'var(--color-surface-raised)', border: '1px solid var(--color-border)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 600, fontSize: '14px' }}>
                        <span>{a.title}</span>
                        <span style={{ textTransform: 'uppercase', fontSize: '12px', color: 'var(--color-accent)' }}>{a.language}</span>
                      </div>
                      <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                        Max level: {a.max_level_allowed} • {a.has_reference_solution ? 'Reference stored server-side' : 'No reference solution'}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Concept Heat Summary */}
            <section aria-label="Concept heat summary" style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-5)' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                <h2 style={{ fontSize: '16px', fontWeight: 600, margin: 0 }}>Concept Heat Summary</h2>
                <div role="group" aria-label="Heat summary view" style={{ display: 'inline-flex', backgroundColor: 'var(--color-surface-raised)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-control)', padding: '2px', gap: '2px' }}>
                  <button
                    type="button"
                    onClick={() => setHeatView('chart')}
                    aria-pressed={heatView === 'chart'}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '4px 10px', border: 'none', borderRadius: '6px', fontSize: '12px', fontWeight: 600, backgroundColor: heatView === 'chart' ? 'var(--color-surface)' : 'transparent', color: heatView === 'chart' ? 'var(--color-accent)' : 'var(--color-text-muted)' }}
                  >
                    <BarChart3 size={13} />
                    <span>Chart</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setHeatView('table')}
                    aria-pressed={heatView === 'table'}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '4px 10px', border: 'none', borderRadius: '6px', fontSize: '12px', fontWeight: 600, backgroundColor: heatView === 'table' ? 'var(--color-surface)' : 'transparent', color: heatView === 'table' ? 'var(--color-accent)' : 'var(--color-text-muted)' }}
                  >
                    <TableIcon size={13} />
                    <span>Table</span>
                  </button>
                </div>
              </div>

              {conceptHeat.length === 0 ? (
                <p style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>
                  No class attempts recorded yet.
                </p>
              ) : heatView === 'chart' ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {conceptHeat.map((item) => {
                    const pct = Math.max(8, Math.round((item.attempts / maxHeatAttempts) * 100));
                    return (
                      <div key={item.concept} style={{ display: 'grid', gridTemplateColumns: 'minmax(170px, 1fr) 2fr auto', alignItems: 'center', gap: '12px' }}>
                        <span style={{ fontSize: '14px', fontWeight: 600 }}>{item.display_name}</span>
                        <div style={{ height: '10px', borderRadius: '999px', backgroundColor: 'var(--color-surface-raised)', overflow: 'hidden', border: '1px solid var(--color-border)' }}>
                          <div style={{ width: `${pct}%`, height: '100%', backgroundColor: 'var(--color-accent)', borderRadius: '999px' }} />
                        </div>
                        <span style={{ fontSize: '12px', fontFamily: 'var(--font-mono)', color: 'var(--color-text-muted)' }}>
                          {item.attempts} attempts • {item.hints_used} hints
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
                    <thead>
                      <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', color: 'var(--color-text-muted)' }}>
                        <th style={{ padding: '8px' }}>Concept</th>
                        <th style={{ padding: '8px' }}>Attempts</th>
                        <th style={{ padding: '8px' }}>Hints used</th>
                        <th style={{ padding: '8px' }}>Resolved</th>
                      </tr>
                    </thead>
                    <tbody>
                      {conceptHeat.map((item) => (
                        <tr key={item.concept} style={{ borderBottom: '1px solid var(--color-border)' }}>
                          <td style={{ padding: '8px', fontWeight: 600 }}>{item.display_name}</td>
                          <td style={{ padding: '8px' }}>{item.attempts}</td>
                          <td style={{ padding: '8px' }}>{item.hints_used}</td>
                          <td style={{ padding: '8px' }}>{item.resolved_count}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Students Table (Sortable & Filterable) */}
            <section aria-label="Class students" style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-5)' }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '10px', marginBottom: '12px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Users size={17} color="var(--color-accent)" />
                  <h2 style={{ fontSize: '16px', fontWeight: 600, margin: 0 }}>Students</h2>
                </div>
                <div style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
                  <Search size={14} color="var(--color-text-muted)" style={{ position: 'absolute', left: '10px' }} />
                  <input
                    type="search"
                    value={studentQuery}
                    onChange={(e) => setStudentQuery(e.target.value)}
                    placeholder="Filter students..."
                    aria-label="Filter students by name or email"
                    style={{
                      padding: '6px 10px 6px 30px',
                      borderRadius: 'var(--radius-control)',
                      border: '1px solid var(--color-border)',
                      backgroundColor: 'var(--color-code-bg)',
                      color: 'var(--color-text)',
                      fontSize: '14px',
                    }}
                  />
                </div>
              </div>

              {sortedStudents.length === 0 ? (
                <p style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>
                  No enrolled students match your filter. Share join code <strong>{selectedClass?.join_code}</strong> with your class.
                </p>
              ) : (
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
                    <thead>
                      <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', color: 'var(--color-text-muted)' }}>
                        <th style={{ padding: '8px' }}>
                          <button type="button" onClick={() => handleSort('name')} style={{ border: 'none', background: 'transparent', color: 'inherit', fontWeight: 600 }}>
                            Student {sortKey === 'name' ? (sortAsc ? '↑' : '↓') : ''}
                          </button>
                        </th>
                        <th style={{ padding: '8px' }}>Email</th>
                        <th style={{ padding: '8px' }}>
                          <button type="button" onClick={() => handleSort('attempts_count')} style={{ border: 'none', background: 'transparent', color: 'inherit', fontWeight: 600 }}>
                            Attempts {sortKey === 'attempts_count' ? (sortAsc ? '↑' : '↓') : ''}
                          </button>
                        </th>
                        <th style={{ padding: '8px' }}>
                          <button type="button" onClick={() => handleSort('resolved_count')} style={{ border: 'none', background: 'transparent', color: 'inherit', fontWeight: 600 }}>
                            Fixed {sortKey === 'resolved_count' ? (sortAsc ? '↑' : '↓') : ''}
                          </button>
                        </th>
                        <th style={{ padding: '8px' }}>
                          <button type="button" onClick={() => handleSort('avg_hints')} style={{ border: 'none', background: 'transparent', color: 'inherit', fontWeight: 600 }}>
                            Average hints {sortKey === 'avg_hints' ? (sortAsc ? '↑' : '↓') : ''}
                          </button>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {sortedStudents.map((stu) => (
                        <tr key={stu.student_id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                          <td style={{ padding: '8px', fontWeight: 600 }}>{stu.name}</td>
                          <td style={{ padding: '8px', color: 'var(--color-text-muted)' }}>{stu.email}</td>
                          <td style={{ padding: '8px' }}>{stu.attempts_count}</td>
                          <td style={{ padding: '8px' }}>{stu.resolved_count}</td>
                          <td style={{ padding: '8px' }}>{stu.avg_hints}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Student Attempts Log (Source code hidden until explicit View attempt action) */}
            <section aria-label="Class attempts drill-down" style={{ backgroundColor: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-container)', padding: 'var(--space-5)' }}>
              <h2 style={{ fontSize: '16px', fontWeight: 600, margin: '0 0 12px 0' }}>
                Recent Class Attempts
              </h2>
              {!dashboard || dashboard.attempts.length === 0 ? (
                <p style={{ fontSize: '14px', color: 'var(--color-text-muted)' }}>
                  No attempts logged in this class yet.
                </p>
              ) : (
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '14px' }}>
                    <thead>
                      <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', color: 'var(--color-text-muted)' }}>
                        <th style={{ padding: '8px' }}>Student</th>
                        <th style={{ padding: '8px' }}>Assignment</th>
                        <th style={{ padding: '8px' }}>Language</th>
                        <th style={{ padding: '8px' }}>Concept</th>
                        <th style={{ padding: '8px' }}>Hints</th>
                        <th style={{ padding: '8px' }}>Status</th>
                        <th style={{ padding: '8px' }}>Code</th>
                      </tr>
                    </thead>
                    <tbody>
                      {dashboard.attempts.map((att) => (
                        <tr key={att.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                          <td style={{ padding: '8px', fontWeight: 600 }}>{att.student_name}</td>
                          <td style={{ padding: '8px' }}>{att.assignment_title || 'Free Practice'}</td>
                          <td style={{ padding: '8px', textTransform: 'uppercase', fontWeight: 600 }}>{att.language}</td>
                          <td style={{ padding: '8px' }}>{att.concept_label}</td>
                          <td style={{ padding: '8px' }}>{att.current_level}</td>
                          <td style={{ padding: '8px', color: att.resolved_at ? 'var(--color-success)' : 'var(--color-warning)', fontWeight: 600 }}>
                            {att.resolved_at ? 'Fixed' : 'In progress'}
                          </td>
                          <td style={{ padding: '8px' }}>
                            <button
                              type="button"
                              onClick={() => handleViewAttempt(att.id)}
                              style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                                minHeight: '36px', padding: '0 12px',
                                borderRadius: 'var(--radius-control)',
                                border: '1px solid var(--color-border)',
                                backgroundColor: 'var(--color-surface-raised)',
                                color: 'var(--color-accent)',
                                fontSize: '12px',
                                fontWeight: 600,
                              }}
                            >
                              <Eye size={12} />
                              <span>View attempt</span>
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </div>

      {/* Explicit View Attempt Modal */}
      {(attemptDetail || loadingAttemptDetail) && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="attempt-detail-title"
          style={{
            position: 'fixed',
            inset: 0,
            backgroundColor: 'rgba(0, 0, 0, 0.72)',
            backdropFilter: 'blur(10px)',
            WebkitBackdropFilter: 'blur(10px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 130,
            padding: 'var(--space-4)',
          }}
        >
          <div
            style={{
              backgroundColor: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: 'var(--radius-container)',
              padding: '24px',
              maxWidth: '720px',
              width: '100%',
              maxHeight: '85vh',
              overflowY: 'auto',
              boxShadow: 'var(--shadow-floating)',
            }}
          >
            {loadingAttemptDetail || !attemptDetail ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '24px' }}>
                <Loader2 size={18} style={{ animation: 'spin 1s linear infinite' }} />
                <span>Loading attempt code...</span>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <div>
                    <h3 id="attempt-detail-title" style={{ fontSize: '17px', fontWeight: 600, margin: 0 }}>
                      {attemptDetail.student_name} — {attemptDetail.assignment_title || 'Free Practice'}
                    </h3>
                    <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                      {attemptDetail.language.toUpperCase()} • {attemptDetail.category} • Line {attemptDetail.buggy_line} • Level {attemptDetail.current_level}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setAttemptDetail(null)}
                    aria-label="Close attempt detail"
                    style={{
                      width: '32px',
                      height: '32px',
                      borderRadius: 'var(--radius-control)',
                      border: '1px solid var(--color-border)',
                      backgroundColor: 'transparent',
                      color: 'var(--color-text-muted)',
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>

                <div>
                  <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>Submitted source code</div>
                  <pre style={{ padding: '12px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-border)', backgroundColor: 'var(--color-code-bg)', fontFamily: 'var(--font-mono)', fontSize: '12px', overflowX: 'auto' }}>
                    <code>{attemptDetail.code}</code>
                  </pre>
                </div>

                <div>
                  <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-danger)' }}>Error output</div>
                  <pre style={{ padding: '10px', borderRadius: 'var(--radius-control)', border: '1px solid var(--color-danger)', backgroundColor: 'var(--color-surface-raised)', fontFamily: 'var(--font-mono)', fontSize: '12px', overflowX: 'auto', whiteSpace: 'pre-wrap' }}>
                    <code>{attemptDetail.error_text}</code>
                  </pre>
                </div>

                {attemptDetail.reflection && (
                  <div style={{ padding: '10px 12px', borderRadius: 'var(--radius-control)', backgroundColor: 'var(--color-surface-raised)', border: '1px solid var(--color-border)' }}>
                    <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>Student reflection</div>
                    <p style={{ fontSize: '14px', margin: 0 }}>{attemptDetail.reflection}</p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
