import React, { useState } from 'react';
import { createAssignment, updateAssignment } from '../../lib/api';
import { LANGUAGE_IDS, LANGUAGES } from '../../lib/languages';
import type { Assignment, SupportedLanguage } from '../../types/runner';

interface AssignmentFormProps {
  classId: string;
  /** The assignment to change. Without it, the form makes a new one. */
  editing?: Assignment;
  onSaved: (assignment: Assignment) => void;
  onCancel: () => void;
}

const HINT_LIMITS = ['Guiding question', 'Concept', 'Location', 'Similar example', 'Full solution'];

const EMPTY = {
  title: '',
  language: 'python' as SupportedLanguage,
  description: '',
  starter_code: 'def solve(n):\n    # Write your solution\n    pass\n',
  reference_solution: '',
  constraints: '',
  max_level_allowed: 4,
};

export const AssignmentForm: React.FC<AssignmentFormProps> = ({ classId, editing, onSaved, onCancel }) => {
  const [form, setForm] = useState(() =>
    editing
      ? {
          title: editing.title,
          language: editing.language,
          description: editing.description,
          starter_code: editing.starter_code,
          // The server never sends a saved solution to a browser, so the field starts empty.
          reference_solution: '',
          constraints: editing.constraints,
          max_level_allowed: editing.max_level_allowed,
        }
      : EMPTY
  );
  const [removeSolution, setRemoveSolution] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set =
    (name: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setForm((prev) => ({ ...prev, [name]: name === 'max_level_allowed' ? Number(e.target.value) : e.target.value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim() || !form.description.trim()) {
      setError('Enter a title and a description.');
      return;
    }
    const content = {
      ...form,
      title: form.title.trim(),
      description: form.description.trim(),
      constraints: form.constraints.trim(),
      reference_solution: form.reference_solution.trim() ? form.reference_solution : undefined,
    };
    setIsSaving(true);
    const { data, error: refused } = editing
      ? await updateAssignment(editing.id, { ...content, remove_solution: removeSolution })
      : await createAssignment(classId, content);
    setIsSaving(false);
    if (data) onSaved(data);
    else setError(refused ?? 'Could not save assignment.');
  };

  return (
    <form className="form-grid" onSubmit={handleSubmit}>
      <label className="field">
        Title
        <input autoFocus value={form.title} onChange={set('title')} />
      </label>
      <label className="field">
        Language
        <select value={form.language} onChange={set('language')}>
          {LANGUAGE_IDS.map((id) => <option key={id} value={id}>{LANGUAGES[id].label}</option>)}
        </select>
      </label>
      <label className="field">
        Hints available up to
        <select value={form.max_level_allowed} onChange={set('max_level_allowed')}>
          {HINT_LIMITS.map((name, index) => <option key={name} value={index + 1}>Level {index + 1}: {name}</option>)}
        </select>
      </label>
      <label className="field">
        Rules (optional)
        <input value={form.constraints} onChange={set('constraints')} />
      </label>
      <label className="field form-wide">
        Description
        <textarea rows={2} value={form.description} onChange={set('description')} />
      </label>
      <label className="field">
        Starter code
        <textarea rows={6} className="code-input" value={form.starter_code} onChange={set('starter_code')} />
      </label>
      <div className="field">
        <label htmlFor="assignment-solution">Your solution (optional)</label>
        <textarea
          id="assignment-solution"
          aria-describedby="assignment-solution-note"
          rows={6}
          className="code-input"
          value={form.reference_solution}
          disabled={removeSolution}
          onChange={set('reference_solution')}
        />
        {editing?.has_reference_solution && (
          <>
            <span className="field-note">A solution is saved. It stays as it is unless you write a new one here.</span>
            <label className="check">
              <input type="checkbox" checked={removeSolution} onChange={(e) => setRemoveSolution(e.target.checked)} />
              Remove the saved solution
            </label>
          </>
        )}
        <span id="assignment-solution-note" className="field-note">Kept on the server.{form.max_level_allowed === 5 ? ' Students can see it at level 5.' : ' Students cannot see it below level 5.'}</span>
      </div>
      {error && <p className="alert form-wide" role="alert">{error}</p>}
      <div className="row form-wide">
        <button type="submit" className="btn btn-primary" disabled={isSaving}>{isSaving ? 'Saving' : editing ? 'Save changes' : 'Save assignment'}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
};
