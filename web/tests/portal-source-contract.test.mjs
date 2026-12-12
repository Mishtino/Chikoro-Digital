import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const fees = readFileSync(new URL('../pages/portal/fees.js', import.meta.url), 'utf8');
const parent = readFileSync(new URL('../pages/portal/parent.js', import.meta.url), 'utf8');

test('portal source contains no literal escaped newline sequences', () => {
  const escapedNewline = String.fromCharCode(92) + 'n';
  assert.equal(fees.includes(escapedNewline), false);
  assert.equal(parent.includes(escapedNewline), false);
});

test('parent portal declares payment history state exactly once', () => {
  const declarations = parent.match(/const \[paymentHistory, setPaymentHistory\] = useState\(\[\]\);/g) || [];
  assert.equal(declarations.length, 1);
});
