import * as assert from 'node:assert/strict';
import test from 'node:test';
import {
  EXTENSION_PRIVACY_SUMMARY,
  buildPrivacySafeAttemptPayload,
  mapVsCodeLanguageId,
} from '../src/privacy';

test('mapVsCodeLanguageId maps supported languages and rejects unsupported ones', () => {
  assert.equal(mapVsCodeLanguageId('python'), 'python');
  assert.equal(mapVsCodeLanguageId('java'), 'java');
  assert.equal(mapVsCodeLanguageId('cpp'), 'cpp');
  assert.equal(mapVsCodeLanguageId('typescript'), null);
  assert.equal(mapVsCodeLanguageId('plaintext'), null);
});

test('buildPrivacySafeAttemptPayload strictly excludes file paths and workspace metadata', () => {
  const payload = buildPrivacySafeAttemptPayload({
    language: 'python',
    code: 'print(x)\n',
    errorText: "NameError: name 'x' is not defined",
    timedOut: false,
    guestOrUserId: 'guest-ext-123',
  });

  assert.deepEqual(Object.keys(payload).sort(), [
    'code',
    'error_text',
    'language',
    'source',
    'timed_out',
    'user_id',
  ]);
  assert.equal(payload.source, 'extension');
  assert.match(EXTENSION_PRIVACY_SUMMARY, /runs locally/i);
  assert.match(EXTENSION_PRIVACY_SUMMARY, /only your active file code/i);
});
