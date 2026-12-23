import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthModal } from '../src/features/auth/AuthModal';

const PREVIEW = { name: 'Programming 1', instructor_name: 'Ada', instructor_email: 'ada@example.com' };

function start(codeNeeded = false) {
  const sent: { path: string; body?: Record<string, unknown> }[] = [];
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const path = new URL(String(input)).pathname;
    sent.push({ path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (path === '/auth/options') return Response.json({ instructor_code_required: codeNeeded });
    if (path === '/classes/lookup') return Response.json(PREVIEW);
    return Response.json({ user: { id: 'u', name: 'Sam', role: 'student' } });
  });
  const onAuthenticated = vi.fn();
  render(<AuthModal initialMode="register" onClose={vi.fn()} onAuthenticated={onAuthenticated} />);
  const fill = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fill('Name', 'Sam');
  fill('Email', 'sam@example.com');
  fill('Password', 'secret-1');
  const registered = () => sent.filter((r) => r.path === '/auth/register');
  return { fill, registered, onAuthenticated };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('sign up', () => {
  it('shows whose class it is before the account is created', async () => {
    const { fill, registered, onAuthenticated } = start();
    fireEvent.click(screen.getByLabelText(/Join a class/));
    fill('Class code', 'abc123');
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByText('ada@example.com')).toBeTruthy();
    expect(registered()).toHaveLength(0);

    fireEvent.click(screen.getByRole('button', { name: 'Back' }));
    expect((screen.getByLabelText('Name') as HTMLInputElement).value).toBe('Sam');
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Join and create account' }));
    await waitFor(() => expect(onAuthenticated).toHaveBeenCalled());
    expect(registered()[0].body).toMatchObject({ join_code: 'ABC123', role: 'student' });
  });

  it('lets an instructor in without a code', async () => {
    const { registered } = start();
    fireEvent.click(screen.getByLabelText(/I am an instructor/));
    expect(screen.queryByLabelText('Instructor code')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    await waitFor(() => expect(registered()).toHaveLength(1));
    expect(registered()[0].body).toMatchObject({ role: 'instructor' });
  });

  it('asks for the code on a server that wants one', async () => {
    const { registered } = start(true);
    fireEvent.click(screen.getByLabelText(/I am an instructor/));
    await screen.findByLabelText('Instructor code');
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(screen.getByText('Enter the instructor code.')).toBeTruthy();
    expect(registered()).toHaveLength(0);
  });
});
