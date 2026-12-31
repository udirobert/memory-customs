#!/usr/bin/env node
/* Offline Future AGI local-evaluation bridge for rehearsal evidence.
 *
 * Input on stdin:
 *   {"checks":[{"id":"...","metric":"contains","response":"...","keywords":["..."]}]}
 * Output on stdout: structured pass/fail evidence. This intentionally uses
 * LocalEvaluator only: no hosted API keys are read and no network eval call is made.
 */
import { readFileSync } from 'node:fs';
import { LocalEvaluator } from '@future-agi/agent-learning-kit/local';

function readStdin() {
  return new Promise((resolve, reject) => {
    let data = '';
    process.stdin.setEncoding('utf8');
    process.stdin.on('data', (chunk) => { data += chunk; });
    process.stdin.on('end', () => resolve(data));
    process.stdin.on('error', reject);
  });
}

const raw = await readStdin();
let input;
try {
  input = JSON.parse(raw);
} catch (error) {
  console.error(`invalid JSON input: ${error.message}`);
  process.exit(2);
}
if (!Array.isArray(input.checks) || input.checks.length === 0) {
  console.error('input must contain a non-empty checks array');
  process.exit(2);
}

let packageVersion = 'unknown';
try {
  packageVersion = JSON.parse(readFileSync(new URL('./node_modules/@future-agi/agent-learning-kit/package.json', import.meta.url), 'utf8')).version;
} catch {
  // The version is evidence metadata only; evaluation failure below is what matters.
}

const evaluator = new LocalEvaluator();
const checks = [];
const errors = [];

for (const check of input.checks) {
  const config = {};
  if (Array.isArray(check.keywords)) config.keywords = check.keywords;
  if (typeof check.keyword === 'string') config.keyword = check.keyword;
  if (typeof check.expected === 'string') config.expected = check.expected;
  if (typeof check.reference === 'string') config.reference = check.reference;

  try {
    const result = evaluator.evaluate(
      check.metric,
      [{ response: String(check.response ?? '') }],
      config,
    );
    const row = result?.results?.eval_results?.[0] || {};
    const executedLocally = Array.isArray(result?.executedLocally)
      ? result.executedLocally.includes(check.metric)
      : false;
    const numericOutput = typeof row.output === 'number' ? row.output : Number(row.output);
    const passed = executedLocally && numericOutput === 1;
    if (Array.isArray(result?.errors)) errors.push(...result.errors.map(String));
    checks.push({
      id: String(check.id || check.metric),
      metric: String(check.metric),
      passed,
      output: row.output,
      reason: row.reason || null,
      executed_locally: executedLocally,
    });
  } catch (error) {
    errors.push(`${check.id || check.metric}: ${error.message}`);
    checks.push({
      id: String(check.id || check.metric),
      metric: String(check.metric),
      passed: false,
      output: null,
      reason: 'EVALUATOR_EXCEPTION',
      executed_locally: false,
    });
  }
}

const report = {
  evaluator: '@future-agi/agent-learning-kit/local',
  package_version: packageVersion,
  node_version: process.version,
  eval_mode: 'local-offline-heuristic',
  hosted_futureagi_api_used: false,
  checks,
  errors,
  all_passed: errors.length === 0 && checks.every((check) => check.passed),
};
process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
process.exit(errors.length || !report.all_passed ? 1 : 0);
