import React, { useEffect, useMemo, useState } from 'react';
import { Check, Copy, Download, Plus } from 'lucide-react';
import { Dialog } from '../../components/Dialog';
import {
  createClass,
  downloadClassCsv,
  fetchAssignments,
  fetchClassAttemptDetail,
  fetchClassDashboard,
  fetchClasses,
} from '../../lib/api';
import { languageLabel } from '../../lib/languages';
import { plural } from '../../lib/plural';
import { useCopy } from '../../lib/useCopy';
import type { Assignment, ClassAttemptDetail, ClassDashboard, ClassSummary } from '../../types/runner';
import { Bar, Card, DataTable, ViewSwitch, type View } from '../dashboard/parts';
import { AssignmentForm } from './AssignmentForm';

type SortKey = 'name' | 'attempts_count' | 'resolved_count' | 'avg_hints';

const SORTABLE: { key: SortKey; label: string }[] = [
  { key: 'name', label: 'Student' },
  { key: 'attempts_count', label: 'Attempts' },
  { key: 'resolved_count', label: 'Fixed' },
  { key: 'avg_hints', label: 'Average hints' },
];

/** Classes, assignments and progress. Shown only to a signed-in instructor. */
export const InstructorDashboard: React.FC = () => {
  const [classes, setClasses] = useState<ClassSummary[] | null>(null);
  const [classId, setClassId] = useState('');
  const [dashboard, setDashboard] = useState<ClassDashboard | null>(null);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [newClassName, setNewClassName] = useState('');
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);
  const [showForm, setShowForm] = useState(false);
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
  }, [classId]);

  const students = useMemo(() => {
    const text = query.trim().toLowerCase();
    const direction = sort.ascending ? 1 : -1;
    return (dashboard?.students ?? [])
      .filter((s) => `${s.name}\n${s.email}`.toLowerCase().includes(text))
      .sort((a, b) => {
        const [x, y] = [a[sort.key], b[sort.key]];
        return direction * (typeof x === 'string' ? x.localeCompare(String(y)) : x - Number(y));
      });
  }, [dashboard, query, sort]);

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
    setClassId(data.id);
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

      {selected && (
        <>
          <div className="card row">
            <label className="row muted">
              Class
              <select className="select" value={classId} onChange={(e) => setClassId(e.target.value)}>
                {classes?.map((c) => <option key={c.id} value={c.id}>{c.name} ({plural(c.student_count, 'student')})</option>)}
              </select>
            </label>
            <button type="button" className="btn" title="Copy the join code" onClick={() => void copy(selected.join_code)}>
              Join code: <code>{selected.join_code}</code> {copied ? <Check size={16} /> : <Copy size={16} />}
            </button>
            <div className="toolbar-end">
              <button type="button" className="btn" onClick={() => void handleExport(selected)}><Download size={16} /> Export CSV</button>
              <button type="button" className="btn btn-primary" aria-expanded={showForm} onClick={() => setShowForm(!showForm)}>
                <Plus size={16} /> New assignment
              </button>
            </div>
          </div>

          {showForm && (
            <Card title="New assignment">
              <AssignmentForm
                classId={classId}
                onCancel={() => setShowForm(false)}
                onSaved={(saved) => {
                  setAssignments((prev) => [saved, ...prev]);
                  setShowForm(false);
                  setMessage({ text: `Saved the assignment "${saved.title}".`, ok: true });
                }}
              />
            </Card>
          )}

          {assignments.length > 0 && (
            <Card title="Assignments">
              <ul className="tile-grid">
                {assignments.map((item) => (
                  <li key={item.id} className="example-card">
                    <h3>{item.title}</h3>
                    <p>{languageLabel(item.language)} · Hints up to level {item.max_level_allowed}</p>
                    <span className="step-note">{item.has_reference_solution ? 'Your solution is saved' : 'No solution added'}</span>
                  </li>
                ))}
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
                    <th scope="row">{s.name}</th>
                    <td>{s.attempts_count}</td>
                    <td>{s.resolved_count}</td>
                    <td>{s.avg_hints}</td>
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
              <DataTable head={['Student', 'Assignment', 'Language', 'Concept', 'Hint level', 'Status', 'Code']}>
                {attempts.map((item) => (
                  <tr key={item.id}>
                    <th scope="row">{item.student_name}</th>
                    <td>{item.assignment_title ?? 'Free practice'}</td>
                    <td>{languageLabel(item.language)}</td>
                    <td>{item.concept_label}</td>
                    <td>{item.current_level}</td>
                    <td><span className="tone" data-tone={item.resolved_at ? 'success' : 'warning'}>{item.resolved_at ? 'Fixed' : 'In progress'}</span></td>
                    <td><button type="button" className="btn btn-small" onClick={() => void handleViewAttempt(item.id)}>View attempt</button></td>
                  </tr>
                ))}
              </DataTable>
            )}
          </Card>
        </>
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
