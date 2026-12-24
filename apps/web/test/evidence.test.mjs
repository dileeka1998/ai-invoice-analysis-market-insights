import { test } from 'node:test';
import assert from 'node:assert/strict';
import { resolveContributor, sourceSelection } from '../src/features/analytics/evidence/evidence.ts';

const invoice = { id: 'a', revision: 4, totalFieldId: 'custom-total', lineItems: [{ id: 8 }, { id: 0 }] };
const ref = { id: 'a', revision: 4, rowId: 0 };
const price = { label: 'line_item_unit_price_gross', value: '0', source: { pageIndex: 1 }, manualSource: { pageIndex: 3 } };
const review = {
  status: 'verified', revision: 4,
  headerFields: [{ id: 'custom-total', value: '35', sourcePage: 2 }, { label: 'date_issue', value: '2026-01-01' }],
  lineItems: [{ id: 8, fields: [{ ...price, manualSource: undefined }] }, { id: 0, fields: [price] }],
};

test('resolve exact contributors, including row zero, without substituting another record or revision', () => {
  assert.equal(resolveContributor(ref, invoice).row.id, 0);
  assert.equal(resolveContributor({ ...ref, rowId: 4 }, invoice), null);
  assert.equal(resolveContributor(ref, { ...invoice, revision: 5 }), null);
  assert.equal(resolveContributor(ref, { ...invoice, id: 'b' }), null);
  assert.deepEqual(resolveContributor({ id: 'a', revision: 4 }, invoice), { invoice });
});

test('source preview rejects reopened reviews, later revisions and removed price rows', () => {
  const entry = resolveContributor(ref, invoice);
  for (const changes of [{ status: 'corrected' }, { revision: 6 }, { lineItems: [] }]) {
    assert.equal(sourceSelection(entry, { ...review, ...changes }, 'price'), null);
  }
});

test('source location uses the contributing row, manual mark, original location or linked page', () => {
  const entry = resolveContributor(ref, invoice);
  assert.equal(sourceSelection(entry, review, 'price').page, 4);
  const other = resolveContributor({ ...ref, rowId: 8 }, invoice);
  assert.equal(sourceSelection(other, review, 'price').page, 2);
  assert.equal(sourceSelection({ invoice }, review, 'total').page, 3);
  const date = sourceSelection({ invoice }, review, 'date');
  assert.equal(date.linked, false);
  assert.equal(date.page, 1);
});
