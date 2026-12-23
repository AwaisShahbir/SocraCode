import React, { useEffect, useState } from 'react';
import { ArrowRight, CircleAlert, CircleCheck, Clock, Flame, Lightbulb, LoaderCircle, Plus, TrendingUp } from 'lucide-react';
import { fetchAssignments, fetchClasses, fetchMyProgress, joinClass, leaveClass, lookUpClass } from '../../lib/api';
import { formatDate, formatDuration } from '../../lib/format';
import { languageLabel } from '../../lib/languages';
import { plural } from '../../lib/plural';
import type { Assignment, ClassPreview, ClassSummary, ConceptPracticeItem, ProgressDashboard, User } from '../../types/runner';
import { Dialog } from '../../components/Dialog';
import { JoinCheck } from '../auth/JoinCheck';
import { Bar, Card, DataTable, ViewSwitch, type Tone, type View } from './parts';

interface StudentDashboardProps {
  user: User;
  onPracticeCategory: (category: string) => void;
  onOpenAssignment: (assignment: Assignment) => void;
  onGoToPractice: () => void;
}

const STATUS: Record<string, { tone: Tone; icon: React.ReactNode }> = {
  'Needs practice': { tone: 'warning', icon: <Flame size={14} /> },
  Improving: { tone: 'accent', icon: <TrendingUp size={14} /> },
};
const STEADY = { tone: 'success' as Tone, icon: <CircleCheck size={14} /> };

export const StudentDashboard: React.FC<StudentDashboardProps> = ({
  user,
  onPracticeCategory,
  onOpenAssignment,
  onGoToPractice,
}) => {
  const [progress, setProgress] = useState<ProgressDashboard | null>(null);
  const [classes, setClasses] = useState<ClassSummary[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [view, setView] = useState<View>('chart');
  const [joinCode, setJoinCode] = useState('');
  const [joinMessage, setJoinMessage] = useState<{ text: string; ok: boolean } | null>(null);

  const [joining, setJoining] = useState<ClassPreview | null>(null);
  const [leaving, setLeaving] = useState<ClassSummary | null>(null);
  const [isSending, setIsSending] = useState(false);

  // Counting up loads everything again, for example after joining a class.
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void Promise.all([fetchMyProgress(), fetchClasses(), fetchAssignments()]).then(([myProgress, myClasses, myAssignments]) => {
      if (cancelled) return;
      setProgress(myProgress);
      setClasses(myClasses);
      setAssignments(myAssignments);
      setIsLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [version, user.id]);

  const handleCheckCode = async (e: React.FormEvent) => {
    e.preventDefault();
    const code = joinCode.trim();
    if (!code) {
      setJoinMessage({ text: 'Enter a class join code.', ok: false });
      return;
    }
    const { data, error } = await lookUpClass(code);
    if (data) {
      setJoinMessage(null);
      setJoining(data);
    } else {
      setJoinMessage({ text: error ?? 'Could not check this code.', ok: false });
    }
  };

  const handleLeave = async () => {
    if (!leaving) return;
    setIsSending(true);
    const problem = await leaveClass(leaving.id);
    setIsSending(false);
    setLeaving(null);
    setJoinMessage(problem ? { text: problem, ok: false } : { text: `You left ${leaving.name}.`, ok: true });
    if (!problem) setVersion((v) => v + 1);
  };

  const handleJoin = async () => {
    setIsSending(true);
    const { data, error } = await joinClass(joinCode.trim());
    setIsSending(false);
    setJoining(null);
    if (!data) {
      setJoinMessage({ text: error ?? 'Could not join class.', ok: false });
      return;
    }
    setJoinMessage({ text: `Joined ${data.name}.`, ok: true });
    setJoinCode('');
    setVersion((v) => v + 1);
  };

  if (isLoading) {
    return <p className="page muted loading" role="status"><LoaderCircle size={16} className="spin" /> Loading your progress</p>;
  }

  const summary = progress?.summary;
  const concepts = progress?.concepts_to_practise ?? [];
  const attempts = progress?.recent_attempts ?? [];
  const maxScore = Math.max(...concepts.map((c) => c.practice_score));

  const stats = [
    { label: 'Bugs fixed this week', level: 5, icon: <CircleCheck size={20} />, value: summary?.bugs_fixed_this_week ?? 0, note: summary?.bugs_fixed_delta_text },
    { label: 'Average hints per bug', level: 2, icon: <Lightbulb size={20} />, value: summary?.avg_hints_per_bug ?? 0, note: summary?.avg_hints_delta_text },
    { label: 'Average time to fix', level: 4, icon: <Clock size={20} />, value: formatDuration(summary?.avg_time_to_fix_seconds), note: summary?.avg_time_delta_text },
  ];

  const practise = (item: ConceptPracticeItem) => (
    <button
      type="button"
      className="btn btn-small"
      aria-label={`Practise ${item.display_name}`}
      onClick={() => onPracticeCategory(item.recommended_category)}
    >
      Practise this
    </button>
  );

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>My progress</h1>
          <p>See what you fixed, which concepts need practice, and your class assignments.</p>
        </div>
        <button type="button" className="btn btn-primary" onClick={onGoToPractice}>Go to practice <ArrowRight size={16} /></button>
      </div>

      <section className="tile-grid" aria-label="This week">
        {stats.map(({ label, level, icon, value, note }) => (
          <div key={label} className="card stat">
            <span className="stat-icon" data-level={level} aria-hidden="true">{icon}</span>
            <h2>{label}</h2>
            <strong>{value}</strong>
            <p>{note}</p>
          </div>
        ))}
      </section>

      <Card title="Concepts to practise" actions={concepts.length > 0 && <ViewSwitch view={view} onChange={setView} />}>
        {concepts.length === 0 ? (
          <p className="muted">Nothing here yet. Run some code and ask for a hint.</p>
        ) : view === 'chart' ? (
          <ul className="bar-list">
            {concepts.map((item) => {
              const { tone, icon } = STATUS[item.status_label] ?? STEADY;
              return (
                <li key={item.concept}>
                  <div>
                    <strong>{item.display_name}</strong>
                    <span className="step-note"><span className="tone" data-tone={tone}>{icon} {item.status_label}</span> {plural(item.attempts, 'attempt')}</span>
                  </div>
                  <Bar value={item.practice_score} max={maxScore} tone={tone} />
                  <span className="muted">Average hints: {item.avg_hints}</span>
                  {practise(item)}
                </li>
              );
            })}
          </ul>
        ) : (
          <DataTable head={['Concept', 'Status', 'Attempts', 'Average hints', 'Fixed', 'Practise']}>
            {concepts.map((item) => (
              <tr key={item.concept}>
                <th scope="row">{item.display_name}</th>
                <td>{item.status_label}</td>
                <td>{item.attempts}</td>
                <td>{item.avg_hints}</td>
                <td>{item.resolved_count}</td>
                <td>{practise(item)}</td>
              </tr>
            ))}
          </DataTable>
        )}
      </Card>

      {user.role === 'student' && (
        <Card
          title="Classes and assignments"
          actions={
            <form className="field row" onSubmit={handleCheckCode}>
              <input value={joinCode} onChange={(e) => setJoinCode(e.target.value.toUpperCase())} placeholder="Join code" aria-label="Class join code" />
              <button type="submit" className="btn"><Plus size={16} /> Join class</button>
            </form>
          }
        >
          {joinMessage && <p className="tone" data-tone={joinMessage.ok ? 'success' : 'danger'} role="status">{joinMessage.text}</p>}
          {classes.length === 0 ? (
            <p className="muted">You have not joined a class yet. Ask your instructor for a join code, or keep practising on your own.</p>
          ) : (
            <ul className="setting-list">
              {classes.map((c) => (
                <li key={c.id}>
                  <span><strong>{c.name}</strong><small>{c.instructor_name}</small></span>
                  <button type="button" className="btn btn-small" aria-label={`Leave class: ${c.name}`} onClick={() => setLeaving(c)}>Leave</button>
                </li>
              ))}
            </ul>
          )}
          {assignments.length > 0 && (
            <ul className="tile-grid">
              {assignments.map((item) => (
                <li key={item.id} className="example-card">
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                  <div className="example-foot">
                    <span className="step-note">{languageLabel(item.language)} · Hints up to level {item.max_level_allowed}</span>
                    <button type="button" className="btn btn-small" aria-label={`Open assignment: ${item.title}`} onClick={() => onOpenAssignment(item)}>
                      Open
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {joining && (
        <Dialog title={`Join "${joining.name}"?`} onClose={() => setJoining(null)}>
          <JoinCheck preview={joining} />
          <div className="dialog-actions">
            <button type="button" className="btn" data-autofocus onClick={() => setJoining(null)}>Cancel</button>
            <button type="button" className="btn btn-primary" disabled={isSending} onClick={() => void handleJoin()}>Join class</button>
          </div>
        </Dialog>
      )}

      {leaving && (
        <Dialog title={`Leave "${leaving.name}"?`} onClose={() => setLeaving(null)}>
          <p>You can no longer open its assignments. The instructor still sees your work on those assignments, but not your free practice or anything new.</p>
          <div className="dialog-actions">
            <button type="button" className="btn" data-autofocus onClick={() => setLeaving(null)}>Stay</button>
            <button type="button" className="btn btn-primary" disabled={isSending} onClick={() => void handleLeave()}>Leave class</button>
          </div>
        </Dialog>
      )}

      <Card title="Recent attempts">
        {attempts.length === 0 ? (
          <p className="muted">Your attempts appear here after your first run with a problem.</p>
        ) : (
          <DataTable head={['Date', 'Language', 'Concept', 'Hints used', 'Time', 'Status']}>
            {attempts.map((item) => (
              <tr key={item.id}>
                <td>{formatDate(item.started_at)}</td>
                <td>{languageLabel(item.language)}</td>
                <th scope="row">{item.concept_label}</th>
                <td>{item.hints_used}</td>
                <td>{formatDuration(item.time_to_fix_seconds)}</td>
                <td>
                  <span className="tone" data-tone={item.status === 'Fixed' ? 'success' : 'warning'}>
                    {item.status === 'Fixed' ? <CircleCheck size={14} /> : <CircleAlert size={14} />} {item.status}
                  </span>
                </td>
              </tr>
            ))}
          </DataTable>
        )}
      </Card>
    </div>
  );
};
