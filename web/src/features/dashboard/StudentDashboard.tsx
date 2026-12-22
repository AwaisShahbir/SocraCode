import React, { useEffect, useState } from 'react';
import { ArrowRight, CircleAlert, CircleCheck, Clock, Flame, Lightbulb, LoaderCircle, Plus, TrendingUp } from 'lucide-react';
import { fetchAssignments, fetchClasses, fetchMyProgress, joinClass } from '../../lib/api';
import { languageLabel } from '../../lib/languages';
import { plural } from '../../lib/plural';
import type { Assignment, ClassSummary, ConceptPracticeItem, ProgressDashboard, User } from '../../types/runner';
import { Bar, Card, DataTable, ViewSwitch, type Tone, type View } from './parts';

interface StudentDashboardProps {
  user: User;
  onPracticeCategory: (category: string) => void;
  onOpenAssignment: (assignment: Assignment) => void;
  onGoToPractice: () => void;
}

function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return '—';
  const total = Math.round(seconds);
  return total < 60 ? `${total}s` : `${Math.floor(total / 60)}m ${total % 60}s`;
}

const formatDate = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });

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

  const handleJoinClass = async (e: React.FormEvent) => {
    e.preventDefault();
    const code = joinCode.trim();
    if (!code) {
      setJoinMessage({ text: 'Enter a class join code.', ok: false });
      return;
    }
    const { data, error } = await joinClass(code);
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
            <form className="field row" onSubmit={handleJoinClass}>
              <input value={joinCode} onChange={(e) => setJoinCode(e.target.value.toUpperCase())} placeholder="Join code" aria-label="Class join code" />
              <button type="submit" className="btn"><Plus size={16} /> Join class</button>
            </form>
          }
        >
          {joinMessage && <p className="tone" data-tone={joinMessage.ok ? 'success' : 'danger'} role="status">{joinMessage.text}</p>}
          {classes.length === 0 ? (
            <p className="muted">You have not joined a class yet. Ask your instructor for a join code, or keep practising on your own.</p>
          ) : (
            <p className="muted">
              {classes.map((c) => (c.instructor_name ? `${c.name} (${c.instructor_name})` : c.name)).join(', ')}
            </p>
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
