import React, { useEffect, useMemo, useState } from 'react';
import { Check, Copy, Download, Pencil, Plus, Trash2 } from 'lucide-react';
import { Dialog } from '../../components/Dialog';
import {
  createClass,
  deleteAssignment,
  downloadClassCsv,
  fetchAssignments,
  fetchClassAttemptDetail,
  fetchClassDashboard,
  fetchClasses,
} from '../../lib/api';
import { formatDuration } from '../../lib/format';
import { languageLabel } from '../../lib/languages';
import { plural } from '../../lib/plural';
import { useCopy } from '../../lib/useCopy';
import type { Assignment, ClassAttemptDetail, ClassDashboard, ClassSummary } from '../../types/runner';
import { Bar, Card, DataTable, ViewSwitch, type View } from '../dashboard/parts';
import { AssignmentForm } from './AssignmentForm';
import { AttemptsTable } from './AttemptsTable';
import { StudentDetail } from './StudentDetail';

type SortKey = 'name' | 'attempts_count' | 'resolved_count' | 'avg_hints' | 'median_seconds_to_fix';

const SORTABLE: { key: SortKey; label: string }[] = [
  { key: 'name', label: 'Student' },
  { key: 'attempts_count', label: 'Attempts' },
  { key: 'resolved_count', label: 'Fixed' },
  { key: 'avg_hints', label: 'Average hints' },
  { key: 'median_seconds_to_fix', label: 'Time to fix' },
];

/** Classes, assignments and progress. Shown only to a signed-in instructor. */
export const InstructorDashboard: React.FC = () => {
  const [classes, setClasses] = useState<ClassSummary[] | null>(null);
  const [classId, setClassId] = useState('');
  const [dashboard, setDashboard] = useState<ClassDashboard | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [newClassName, setNewClassName] = useState('');
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);
  // The open form: a new assignment, or the one that is being changed.
  const [form, setForm] = useState<'new' | Assignment | null>(null);
  const [deleting, setDeleting] = useState<Assignment | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [studentId, setStudentId] = useState<string | null>(null);
  // Counts up to fetch the class again after a change.
  const [version, setVersion] = useState(0);
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ key: SortKey; ascending: boolean }>({ key: 'name', ascending: true });
  const [view, setView] = useState<View>('chart');
  const [detail, setDetail] = useState<ClassAttemptDetail | null>(null);
  const { copied, copy } = useCopy();

  useEffect(() => {
    void fetchClasses().then((list) => {
      setClasses(list);
      setClassId(list[0]?.id ?? '');
    });
  }, []);

  useEffect(() => {
    if (!classId) return;
    let cancelled = false;
    void Promise.all([fetchClassDashboard(classId), fetchAssignments(classId)]).then(([found, list]) => {
      if (cancelled) return;
      setDashboard(found);
      setAssignments(list);
    });
    return () => {
      cancelled = true;
    };
  }, [classId, version]);

  const students = useMemo(() => {
    const text = query.trim().toLowerCase();
    const direction = sort.ascending ? 1 : -1;
    return (dashboard?.students ?? [])
      .filter((s) => `${s.name}\n${s.email}`.toLowerCase().includes(text))
      .sort((a, b) => {
        const [x, y] = [a[sort.key], b[sort.key]];
        // Students without a value come last in both directions.
        if (x === null || y === null) return Number(x === null) - Number(y === null);
        return direction * (typeof x === 'string' ? x.localeCompare(String(y)) : x - Number(y));
      });
  }, [dashboard, query, sort]);

  const openClass = (id: string) => {
    setClassId(id);
    setForm(null);
    setStudentId(null);
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setIsDeleting(true);
    const problem = await deleteAssignment(deleting.id);
    setIsDeleting(false);
    if (problem) {
      setDeleteError(problem);
      return;
    }
    if (typeof form === 'object' && form?.id === deleting.id) setForm(null);
    setMessage({ text: `Deleted the assignment "${deleting.title}".`, ok: true });
    setDeleting(null);
    setVersion((n) => n + 1);
  };

  const handleBackFromStudent = () => {
    const id = studentId;
    setStudentId(null);
    // Back to the row the instructor came from.
    window.setTimeout(() => document.getElementById(`student-${id}`)?.focus());
  };

  const handleCreateClass = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newClassName.trim();
    if (!name) {
      setMessage({ text: 'Enter a name for the class.', ok: false });
      return;
    }
    const { data, error } = await createClass(name);
    if (!data) {
      setMessage({ text: error ?? 'Could not create class.', ok: false });
      return;
    }
    setClasses((prev) => [data, ...(prev ?? [])]);
    openClass(data.id);
    setNewClassName('');
    setMessage({ text: `Created ${data.name}. Give students the join code ${data.join_code}.`, ok: true });
  };

  const handleViewAttempt = async (attemptId: string) => {
    const found = await fetchClassAttemptDetail(classId, attemptId);
    if (found) setDetail(found);
    else setMessage({ text: 'The server did not send this attempt. Try again.', ok: false });
  };

  const handleExport = async (chosen: ClassSummary) => {
    if (!(await downloadClassCsv(chosen.id, chosen.name))) {
      setMessage({ text: 'The server did not send the file. Try again.', ok: false });
    }
  };

  const selected = classes?.find((c) => c.id === classId);
  const concepts = dashboard?.concept_heat ?? [];
  const attempts = dashboard?.attempts ?? [];
  const student = dashboard?.students.find((s) => s.student_id === studentId);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Instructor dashboard</h1>
          <p>Manage your classes and assignments, and see where students need help.</p>
        </div>
        <form className="field row" onSubmit={handleCreateClass}>
          <input value={newClassName} onChange={(e) => setNewClassName(e.target.value)} placeholder="New class name" aria-label="New class name" />
          <button type="submit" className="btn"><Plus size={16} /> Create class</button>
        </form>
      </div>

      {message && <p className="tone" data-tone={message.ok ? 'success' : 'danger'} role="status">{message.text}</p>}
      {classes?.length === 0 && <p className="card muted">No classes yet. Create your first class to get a join code for your students.</p>}

      {selected && student && (
        <StudentDetail
          student={student}
          attempts={attempts.filter((a) => a.student_id === student.student_id)}
          assignments={assignments}
          onBack={handleBackFromStudent}
          onViewAttempt={(id) => void handleViewAttempt(id)}
        />
      )}

      {selected && !student && (
        <>
          <div className="card row">
            <label className="row muted">
              Class
              <select className="select" value={classId} onChange={(e) => openClass(e.target.value)}>
                {classes?.map((c) => <option key={c.id} value={c.id}>{c.name} ({plural(c.student_count, 'student')})</option>)}
              </select>
            </label>
            <button type="button" className="btn" title="Copy the join code" onClick={() => void copy(selected.join_code)}>
              Join code: <code>{selected.join_code}</code> {copied ? <Check size={16} /> : <Copy size={16} />}
            </button>
            <div className="toolbar-end">
              <button type="button" className="btn" onClick={() => void handleExport(selected)}><Download size={16} /> Export CSV</button>
              <button type="button" className="btn btn-primary" aria-expanded={form === 'new'} onClick={() => setForm(form === 'new' ? null : 'new')}>
                <Plus size={16} /> New assignment
              </button>
            </div>
          </div>

          {form && (
            <Card title={form === 'new' ? 'New assignment' : `Edit "${form.title}"`}>
              <AssignmentForm
                key={form === 'new' ? 'new' : form.id}
                editing={form === 'new' ? undefined : form}
                classId={classId}
                onCancel={() => setForm(null)}
                onSaved={(saved) => {
                  setVersion((n) => n + 1);
                  setForm(null);
                  setMessage({ text: `Saved the assignment "${saved.title}".`, ok: true });
                }}
              />
            </Card>
          )}

          {assignments.length > 0 && (
            <Card title="Assignments">
              <ul className="tile-grid">
                {assignments.map((item) => {
                  const result = dashboard?.assignment_results.find((r) => r.assignment_id === item.id);
                  return (
                  <li key={item.id} className="example-card">
                    <h3>{item.title}</h3>
                    <p>{languageLabel(item.language)} · Hints up to level {item.max_level_allowed}</p>
                    <span className="step-note">{item.has_reference_solution ? 'Your solution is saved' : 'No solution added'}</span>
                    <p>
                      {result
                        ? `${plural(result.students_started, 'student')} needed help · ${result.resolved_count} of ${plural(result.attempts, 'attempt')} fixed · Average hint level ${result.avg_hints} · Time to fix ${formatDuration(result.median_seconds_to_fix)}`
                        : 'No attempts yet'}
                    </p>
                    <div className="row">
                      <button type="button" className="btn btn-small" aria-label={`Edit ${item.title}`} onClick={() => setForm(item)}><Pencil size={16} /> Edit</button>
                      <button
                        type="button"
                        className="btn btn-small btn-danger"
                        aria-label={`Delete ${item.title}`}
                        onClick={() => {
                          setDeleteError(null);
                          setDeleting(item);
                        }}
                      >
                        <Trash2 size={16} /> Delete
                      </button>
                    </div>
                  </li>
                  );
                })}
              </ul>
            </Card>
          )}

          <Card title="Concepts students struggle with" actions={concepts.length > 0 && <ViewSwitch view={view} onChange={setView} />}>
            {concepts.length === 0 ? (
              <p className="muted">No attempts in this class yet.</p>
            ) : view === 'chart' ? (
              <ul className="bar-list">
                {concepts.map((item) => (
                  <li key={item.concept}>
                    <strong>{item.display_name}</strong>
                    <Bar value={item.attempts} max={Math.max(...concepts.map((c) => c.attempts))} />
                    <span className="muted">{plural(item.attempts, 'attempt')}, {plural(item.hints_used, 'hint')}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <DataTable head={['Concept', 'Attempts', 'Hints used', 'Fixed']}>
                {concepts.map((item) => (
                  <tr key={item.concept}>
                    <th scope="row">{item.display_name}</th>
                    <td>{item.attempts}</td>
                    <td>{item.hints_used}</td>
                    <td>{item.resolved_count}</td>
                  </tr>
                ))}
              </DataTable>
            )}
          </Card>

          <Card
            title="Students"
            actions={
              <div className="field">
                <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a student" aria-label="Find a student by name or email" />
              </div>
            }
          >
            {students.length === 0 ? (
              <p className="muted">
                {query ? 'No student matches your search.' : `No students yet. Give your class the join code ${selected.join_code}.`}
              </p>
            ) : (
              <DataTable
                head={[
                  ...SORTABLE.map(({ key, label }) => (
                    <button
                      key={key}
                      type="button"
                      className="sort-btn"
                      aria-label={`Sort by ${label}`}
                      onClick={() => setSort({ key, ascending: sort.key === key ? !sort.ascending : true })}
                    >
                      {label} {sort.key === key && (sort.ascending ? '↑' : '↓')}
                    </button>
                  )),
                  'Email',
                ]}
              >
                {students.map((s) => (
                  <tr key={s.student_id}>
                    <th scope="row"><button type="button" id={`student-${s.student_id}`} className="link-btn" title="Open this student" onClick={() => setStudentId(s.student_id)}>{s.name}</button></th>
                    <td>{s.attempts_count}</td>
                    <td>{s.resolved_count}</td>
                    <td>{s.avg_hints}</td>
                    <td>{formatDuration(s.median_seconds_to_fix)}</td>
                    <td>{s.email}</td>
                  </tr>
                ))}
              </DataTable>
            )}
          </Card>

          <Card title="Recent attempts">
            {attempts.length === 0 ? (
              <p className="muted">No attempts in this class yet.</p>
            ) : (
              <AttemptsTable attempts={attempts} showStudent onView={(id) => void handleViewAttempt(id)} />
            )}
          </Card>
        </>
      )}

      {deleting && (
        <Dialog title={`Delete "${deleting.title}"?`} onClose={() => setDeleting(null)}>
          <p>Students can no longer open this assignment, and your saved solution is removed. Their attempts stay, listed as free practice. It cannot be undone.</p>
          {deleteError && <p className="alert" role="alert">{deleteError}</p>}
          <div className="dialog-actions">
            <button type="button" className="btn" data-autofocus onClick={() => setDeleting(null)}>Keep it</button>
            <button type="button" className="btn btn-danger" disabled={isDeleting} onClick={() => void handleDelete()}>
              {isDeleting ? 'Deleting' : 'Delete assignment'}
            </button>
          </div>
        </Dialog>
      )}

      {detail && (
        <Dialog title={`${detail.student_name}: ${detail.assignment_title ?? 'Free practice'}`} wide onClose={() => setDetail(null)}>
          <p>{languageLabel(detail.language)}, line {detail.buggy_line}, hint level {detail.current_level}</p>
          <h3 className="hint-heading">Code</h3>
          <pre className="code-block" tabIndex={0}><code>{detail.code}</code></pre>
          <h3 className="hint-heading">Error message</h3>
          <pre className="code-block output-text" tabIndex={0}><code>{detail.error_text}</code></pre>
          {detail.reflection && (
            <>
              <h3 className="hint-heading">What the student wrote about it</h3>
              <p>{detail.reflection}</p>
            </>
          )}
        </Dialog>
      )}
    </div>
  );
};
