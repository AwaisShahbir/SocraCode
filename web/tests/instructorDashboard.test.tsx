import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { InstructorDashboard } from '../src/features/instructor/InstructorDashboard';

const CLASS = { id: 'c1', instructor_id: 't', name: 'Course', join_code: 'ABC123', created_at: '2026-01-01T00:00:00Z', student_count: 2 };
const TASK = {
  id: 'a1', class_id: 'c1', title: 'Lab', language: 'python', description: 'Fix it', starter_code: 'x = 1\n',
  constraints: '', max_level_allowed: 3, has_reference_solution: true, created_at: '2026-01-01T00:00:00Z',
};
const student = (id: string, name: string, seconds: number | null) => ({
  student_id: id, name, email: `${id}@example.com`, attempts_count: seconds ? 1 : 0, resolved_count: seconds ? 1 : 0,
  avg_hints: 2, median_seconds_to_fix: seconds, last_active: null,
});
const DASHBOARD = {
  class_info: CLASS,
  students: [student('s1', 'Ada', null), student('s2', 'Bo', 125)],
  concept_heat: [],
  attempts: [{
    id: 't1', student_id: 's2', student_name: 'Bo', assignment_id: 'a1', assignment_title: 'Lab', language: 'python', category: 'x',
    concept: 'loops', concept_label: 'Loops', current_level: 2, started_at: '2026-01-01T10:00:00Z', resolved_at: '2026-01-01T10:02:05Z', seconds_to_fix: 125,
  }],
  assignment_results: [{ assignment_id: 'a1', students_started: 1, attempts: 1, resolved_count: 1, avg_hints: 2, median_seconds_to_fix: 125 }],
};

let sent: { path: string; method: string; body?: Record<string, unknown> }[];

beforeEach(() => {
  sent = [];
  vi.spyOn(window, 'scrollTo').mockImplementation(() => undefined);
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const path = new URL(String(input)).pathname;
    const method = init?.method ?? 'GET';
    sent.push({ path, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (method === 'DELETE') return new Response(null, { status: 204 });
    if (method === 'PUT') return Response.json(TASK);
    return Response.json(path === '/classes' ? [CLASS] : path.endsWith('/dashboard') ? DASHBOARD : [TASK]);
  });
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const changes = () => sent.filter((r) => r.method !== 'GET');

describe('InstructorDashboard', () => {
  it('changes an assignment without touching the saved solution', async () => {
    render(<InstructorDashboard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Lab' }));
    expect((screen.getByLabelText(/Your solution/) as HTMLTextAreaElement).value).toBe('');
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Lab 2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(changes()).toHaveLength(1));
    expect(changes()[0]).toMatchObject({ path: '/assignments/a1', method: 'PUT', body: { title: 'Lab 2', remove_solution: false } });
    expect(changes()[0].body).not.toHaveProperty('reference_solution');
  });

  it('deletes an assignment only after the question', async () => {
    render(<InstructorDashboard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Delete Lab' }));
    expect(changes()).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Delete assignment' }));
    await waitFor(() => expect(changes()).toMatchObject([{ path: '/assignments/a1', method: 'DELETE' }]));
  });

  it('opens one student and comes back to the class', async () => {
    render(<InstructorDashboard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Bo' }));
    expect(screen.getByRole('heading', { name: 'Bo' })).toBe(document.activeElement);
    expect(screen.getAllByText('2m 5s').length).toBeGreaterThan(0);
    expect(screen.queryByText('Ada')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Back to the class' }));
    await waitFor(() => expect(document.activeElement?.textContent).toBe('Bo'));
  });

  it('sorts by time to fix with unknown times last', async () => {
    render(<InstructorDashboard />);
    const sort = await screen.findByRole('button', { name: 'Sort by Time to fix' });
    const order = () => screen.getAllByTitle('Open this student').map((b) => b.textContent);
    fireEvent.click(sort);
    expect(order()).toEqual(['Bo', 'Ada']);
    fireEvent.click(sort);
    expect(order()).toEqual(['Bo', 'Ada']);
  });
});
