import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const SCRIPT_PATH = resolve(
  dirname(fileURLToPath(import.meta.url)),
  'check-squash-message.mjs',
);

function runCheck(env) {
  return spawnSync(process.execPath, [SCRIPT_PATH], {
    env: { ...process.env, ...env },
    encoding: 'utf8',
  });
}

test('fails with parser error and offending line on unparseable PR body', () => {
  const filler = Array.from({ length: 17 }, (_, index) => `Body line ${index + 1}.`).join('\n');
  const offendingLine = 'sum_over_time((<query>)[$__range:$__interval])';
  const result = runCheck({
    PR_TITLE: 'fix(monitoring): give the dashboard series the design colors',
    PR_NUMBER: '8700',
    PR_BODY: `${filler}\n${offendingLine}`,
  });

  assert.equal(result.status, 1);
  const output = `${result.stdout}${result.stderr}`;
  assert.match(output, /unexpected token '\(' at 20:15/);
  assert.ok(output.includes(offendingLine));
});

test('passes when the squash message is valid for release-please', () => {
  const result = runCheck({
    PR_TITLE: 'fix(ci): fail a PR whose squash message release-please cannot parse',
    PR_NUMBER: '8724',
    PR_BODY: '## What changed\n\n- Added squash message check.\n',
  });

  assert.equal(result.status, 0);
  assert.equal(result.stderr, '');
});

test('uses BEGIN_COMMIT_OVERRIDE block and ignores lines outside it', () => {
  const result = runCheck({
    PR_TITLE: 'fix(ci): fail a PR whose squash message release-please cannot parse',
    PR_NUMBER: '8724',
    PR_BODY: [
      'BEGIN_COMMIT_OVERRIDE',
      'fix(monitoring): give the dashboard series the design colors (#8692)',
      'END_COMMIT_OVERRIDE',
      '',
      'sum_over_time((<query>)[$__range:$__interval])',
    ].join('\n'),
  });

  assert.equal(result.status, 0);
  assert.equal(result.stderr, '');
});
