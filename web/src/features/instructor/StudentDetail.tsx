import React, { useEffect, useRef } from 'react';
import { ArrowLeft } from 'lucide-react';
import { formatDate, formatDuration } from '../../lib/format';
import type { Assignment, ClassAttemptSummary, ClassStudentRow } from '../../types/runner';
import { Card, DataTable } from '../dashboard/parts';
import { AttemptsTable } from './AttemptsTable';

interface StudentDetailProps {
  student: ClassStudentRow;
  /** This student's attempts, newest first. */
  attempts: ClassAttemptSummary[];
  assignments: Assignment[];
  onBack: () => void;
  onViewAttempt: (attemptId: string) => void;
}

/** One student: what they worked on, where they needed hints and how long fixing took. */
export const StudentDetail: React.FC<StudentDetailProps> = ({ student, attempts, assignments, onBack, onViewAttempt }) => {
  const headingRef = useRef<HTMLHeadingElement | null>(null);
  useEffect(() => {
    // The page changed under the keyboard, so start reading at its title.
    window.scrollTo(0, 0);
    headingRef.current?.focus({ preventScroll: true });
  }, []);

  const concepts = [...new Map(attempts.map((a) => [a.concept, a.concept_label]))]
    .map(([concept, label]) => {
      const found = attempts.filter((a) => a.concept === concept);
      return {
        concept,
        label,
        attempts: found.length,
        hints: found.reduce((sum, a) => sum + a.current_level, 0),
        fixed: found.filter((a) => a.resolved_at).length,
      };
    })
    .sort((a, b) => b.hints - a.hints || b.attempts - a.attempts);

  return (
    <>
      <div>
        <button type="button" className="btn btn-quiet" onClick={onBack}><ArrowLeft size={16} /> Back to the class</button>
      </div>
      <div className="page-head">
        <div>
          <h2 ref={headingRef} tabIndex={-1} className="student-name">{student.name}</h2>
          <p>{student.email}{attempts[0] && ` · Last active ${formatDate(attempts[0].started_at)}`}</p>
        </div>
      </div>

      <dl className="tile-grid">
        {[
          ['Programs with a problem', student.attempts_count],
          ['Fixed', student.resolved_count],
          ['Average hint level', student.avg_hints],
          ['Usual time to fix', formatDuration(student.median_seconds_to_fix)],
        ].map(([label, value]) => (
          <div key={label} className="card stat-plain"><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>

      {assignments.length > 0 && (
        <Card title="Assignments">
          <DataTable head={['Assignment', 'Attempts', 'Fixed', 'Highest hint level', 'Last worked on']}>
            {assignments.map((item) => {
              const found = attempts.filter((a) => a.assignment_id === item.id);
              return (
                <tr key={item.id}>
                  <th scope="row">{item.title}</th>
                  <td>{found.length || 'None yet'}</td>
                  <td>{found.length ? found.filter((a) => a.resolved_at).length : '—'}</td>
                  <td>{found.length ? `${Math.max(...found.map((a) => a.current_level))} of ${item.max_level_allowed}` : '—'}</td>
                  <td>{found[0] ? formatDate(found[0].started_at) : '—'}</td>
                </tr>
              );
            })}
          </DataTable>
          <p className="field-note table-note">An attempt is saved when a run has a problem, so a program that worked at once is not listed.</p>
        </Card>
      )}

      <Card title="Concepts">
        {concepts.length === 0 ? (
          <p className="muted">No attempts yet.</p>
        ) : (
          <DataTable head={['Concept', 'Attempts', 'Hints used', 'Fixed']}>
            {concepts.map((item) => (
              <tr key={item.concept}>
                <th scope="row">{item.label}</th>
                <td>{item.attempts}</td>
                <td>{item.hints}</td>
                <td>{item.fixed}</td>
              </tr>
            ))}
          </DataTable>
        )}
      </Card>

      <Card title="Attempts">
        {attempts.length === 0 ? <p className="muted">No attempts yet.</p> : <AttemptsTable attempts={attempts} onView={onViewAttempt} />}
      </Card>
    </>
  );
};
