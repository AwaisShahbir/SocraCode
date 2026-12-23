import * as assert from 'node:assert/strict';
import * as fs from 'node:fs/promises';
import * as os from 'node:os';
import * as path from 'node:path';
import test from 'node:test';
import { AssignmentLinks, type LinkStorage } from '../src/assignmentLinks';
import { runCodeLocally } from '../src/localRunner';
import { judgeRun, readsInput } from '../src/runCheck';
import type { Assignment, LocalRunResult } from '../src/types';

const result = (change: Partial<LocalRunResult>): LocalRunResult => ({
  stdout: '', stderr: '', exit_code: 0, duration_ms: 1, timed_out: false, phase: 'run', ...change,
});

test('judgeRun tells mistakes from a missing compiler, missing input and wrong results', () => {
  assert.equal(judgeRun(result({}), ''), 'clean');
  assert.equal(judgeRun(result({ stdout: '12\r\n' }), '12'), 'as_expected');
  assert.equal(judgeRun(result({ stdout: '7\n' }), '12'), 'wrong_output');
  assert.equal(judgeRun(result({ exit_code: 1, stderr: 'NameError: x' }), '12'), 'failed');
  assert.equal(judgeRun(result({ exit_code: 1, stderr: 'EOFError: EOF when reading a line' }), ''), 'needs_input');
  assert.equal(judgeRun(result({ timed_out: true, exit_code: -1 }), ''), 'failed');
  assert.equal(judgeRun(result({ timed_out: true, exit_code: -1, phase: 'compile' }), ''), 'not_started');
  assert.equal(judgeRun(result({ exit_code: -1, phase: 'blocked' }), ''), 'not_started');
});

test('readsInput ignores comments', () => {
  assert.equal(readsInput('x = input()', 'python'), true);
  assert.equal(readsInput('# input()\nx = 1', 'python'), false);
  assert.equal(readsInput('int x; std::cin >> x;', 'cpp'), true);
});

test('a program gets its input, finds the files next to it and never reveals folder names', async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), 'socracode-test-'));
  try {
    await fs.writeFile(path.join(dir, 'data.txt'), 'hello');
    await fs.writeFile(path.join(dir, 'helper.py'), 'def fail():\n    raise ValueError("no")\n');
    const ok = await runCodeLocally('python', 'print(input(), input(), open("data.txt").read())', { stdin: 'a\nb', workingDir: dir });
    assert.equal(ok.stdout.trim(), 'a b hello');
    const bad = await runCodeLocally('python', 'import helper\nhelper.fail()\n', { workingDir: dir });
    assert.match(bad.stderr, /File "solution\.py", line 2/);
    assert.match(bad.stderr, /File "helper\.py", line 2/);
    assert.ok(!bad.stderr.includes(os.tmpdir()));
    assert.deepEqual((await fs.readdir(dir)).sort(), ['data.txt', 'helper.py'], 'nothing is left behind');
  } finally {
    await fs.rm(dir, { recursive: true, force: true });
  }
});

test('AssignmentLinks remembers, refreshes and forgets', async () => {
  const data = new Map<string, unknown>();
  const storage: LinkStorage = {
    get: <T>(key: string, fallback: T) => (data.has(key) ? (data.get(key) as T) : fallback),
    update: async (key, value) => void data.set(key, value),
  };
  const task = { id: 'a1', title: 'Old' } as Assignment;
  const links = new AssignmentLinks(storage);
  await links.set('file:///a.py', task);
  await links.refresh([{ ...task, title: 'New' }]);
  assert.equal(new AssignmentLinks(storage).get('file:///a.py')?.title, 'New');
  await links.remove('file:///a.py');
  assert.equal(links.get('file:///a.py'), null);
});
