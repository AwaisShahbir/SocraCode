import React from 'react';
import { formatDate, formatDuration } from '../../lib/format';
import { languageLabel } from '../../lib/languages';
import type { ClassAttemptSummary } from '../../types/runner';
import { DataTable } from '../dashboard/parts';

interface AttemptsTableProps {
  attempts: ClassAttemptSummary[];
  /** The page of one student does not repeat the name on every row. */
  showStudent?: boolean;
  onView: (attemptId: string) => void;
}

/** Attempts without their code. The code opens only when the instructor asks for it. */
export const AttemptsTable: React.FC<AttemptsTableProps> = ({ attempts, showStudent = false, onView }) => (
  <DataTable head={[...(showStudent ? ['Student'] : []), 'Assignment', 'Started', 'Language', 'Concept', 'Hint level', 'Time to fix', 'Status', 'Code']}>
    {attempts.map((item) => (
      <tr key={item.id}>
        {showStudent && <th scope="row">{item.student_name}</th>}
        <td>{item.assignment_title ?? 'Free practice'}</td>
        <td>{formatDate(item.started_at)}</td>
        <td>{languageLabel(item.language)}</td>
        <td>{item.concept_label}</td>
        <td>{item.current_level}</td>
        <td>{formatDuration(item.seconds_to_fix)}</td>
        <td><span className="tone" data-tone={item.resolved_at ? 'success' : 'warning'}>{item.resolved_at ? 'Fixed' : 'In progress'}</span></td>
        <td>
          <button
            type="button"
            className="btn btn-small"
            aria-label={`View attempt: ${item.student_name}, ${item.concept_label}, ${formatDate(item.started_at)}`}
            onClick={() => onView(item.id)}
          >
            View attempt
          </button>
        </td>
      </tr>
    ))}
  </DataTable>
);
