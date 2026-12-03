import * as assert from 'node:assert/strict';
import test from 'node:test';
import { extractJavaClassName, runCodeLocally } from '../src/localRunner';

test('extractJavaClassName finds public class or falls back to Solution', () => {
  assert.equal(extractJavaClassName('public class Main { public static void main(String[] a){} }'), 'Main');
  assert.equal(extractJavaClassName('class Helper {}'), 'Solution');
});

test('runCodeLocally executes Python code and captures stdout cleanly', async () => {
  const res = await runCodeLocally('python', 'print("hello-ext")', { timeoutMs: 4000 });
  assert.equal(res.exit_code, 0);
  assert.equal(res.timed_out, false);
  assert.match(res.stdout, /hello-ext/);
  assert.equal(res.phase, 'run');
});

test('runCodeLocally captures Python syntax errors', async () => {
  const res = await runCodeLocally('python', 'def broken(x)\n    return x\n', { timeoutMs: 4000 });
  assert.notEqual(res.exit_code, 0);
  assert.equal(res.timed_out, false);
  assert.match(res.stderr, /SyntaxError/);
});

test('runCodeLocally stops infinite loops at timeout', async () => {
  const res = await runCodeLocally('python', 'while True:\n    pass\n', { timeoutMs: 600 });
  assert.equal(res.timed_out, true);
  assert.notEqual(res.exit_code, 0);
  assert.match(res.stderr, /timed out/i);
});

test('runCodeLocally reports missing executable cleanly without throwing', async () => {
  const res = await runCodeLocally('python', 'print(1)', {
    pythonPath: 'definitely-nonexistent-socracode-binary-xyz',
  });
  assert.equal(res.phase, 'spawn_error');
  assert.notEqual(res.exit_code, 0);
  assert.match(res.stderr, /was not found/i);
});
