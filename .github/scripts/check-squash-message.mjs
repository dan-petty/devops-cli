import { parser } from '@conventional-commits/parser';

const OVERRIDE_RE = /^BEGIN_COMMIT_OVERRIDE\n([\s\S]*?)\nEND_COMMIT_OVERRIDE$/m;

function normalizeNewlines(value) {
  return (value ?? '').replace(/\r\n?/g, '\n');
}

function buildSquashMessage(env) {
  const title = (env.PR_TITLE ?? '').trim();
  const number = (env.PR_NUMBER ?? '').trim();
  const body = normalizeNewlines(env.PR_BODY);
  const override = body.match(OVERRIDE_RE);
  if (override) {
    return override[1];
  }
  const header = number ? `${title} (#${number})` : title;
  return body ? `${header}\n\n${body}` : header;
}

const message = buildSquashMessage(process.env);
try {
  parser(message);
} catch (error) {
  const errorMessage = error instanceof Error ? error.message : String(error);
  console.error(errorMessage);
  const location = errorMessage.match(/at (\d+):(\d+)/);
  if (location) {
    const lineNumber = Number(location[1]);
    const lines = message.split('\n');
    const offendingLine = lines[lineNumber - 1];
    if (offendingLine !== undefined) {
      console.error(`Line ${lineNumber}: ${offendingLine}`);
    }
  }
  process.exit(1);
}
