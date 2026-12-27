const { test } = require('node:test');
const assert = require('node:assert/strict');
const { parseRelease } = require('../dist/market/release.js');

const input = {
  format: 1, series: 'wb-aluminium', bulletin: null, sha256: 'a'.repeat(64),
  release: '2024-03-01', retrieved: '2024-03-05',
  points: [{ month: '2024-02', value: '12345678912345.0123456789' }, { month: '2023-12', value: '1' }],
};

test('market releases preserve decimals and gaps, deduplicate repeat retrievals and version corrections', () => {
  const old = parseRelease(input);
  assert.deepEqual(old.coverage, { first: '2023-12', last: '2024-02', count: 2, missing: ['2024-01'] });
  assert.equal(old.observations[1].value, '12345678912345.0123456789');
  assert.equal(parseRelease({ ...input, retrieved: '2024-04-01', points: [...input.points].reverse() }).id, old.id);
  assert.notEqual(parseRelease({ ...input, sha256: 'b'.repeat(64) }).id, old.id);
  assert.notEqual(parseRelease({ ...input, release: '2024-03-02' }).id, old.id);
  assert.notEqual(parseRelease({ ...input, points: [input.points[0]] }).id, old.id);
});

test('market checks reject inconsistent sources, malformed periods and amounts before storage', () => {
  for (const invalid of [
    { format: 2 }, { series: 'anything' }, { sha256: 'abc' }, { url: 'https://example.test' },
    { bulletin: 'MEI_202403_e.pdf' }, { release: '2024-02-30' }, { retrieved: '2024-02-29' },
    { retrieved: '2024-03-07' }, { points: [] }, { points: Array(2).fill(input.points[0]) },
    ...['2024-00', '2024-03', '2024-2', '2024-13'].map(month => ({ points: [{ month, value: '1' }] })),
    ...[1, '', '0', '0.00', '-1', '1e3', '3,000', '1.00000000001', '123456789123456']
      .map(value => ({ points: [{ month: '2024-01', value }] })),
  ]) assert.throws(() => parseRelease({ ...input, ...invalid }, '2024-03-06'), JSON.stringify(invalid));
});

test('CBSL pins the cited English bulletin, including revisions and the issue month', () => {
  const rate = { ...input, series: 'cbsl-lkr-per-usd', bulletin: 'MEI_202403_e.pdf', release: '2024-03',
    points: [{ month: '2024-03', value: '123.4567' }] };
  const release = parseRelease(rate);
  assert.match(release.url, /\/MEI_202403_e\.pdf$/);
  assert.notEqual(parseRelease({ ...rate, bulletin: 'MEI_202403_er.pdf' }).id, release.id);
  assert.throws(() => parseRelease({ ...rate, bulletin: 'MEI_202404_e.pdf' }));
  assert.throws(() => parseRelease({ ...rate, release: '2024-03-01' }));
});
