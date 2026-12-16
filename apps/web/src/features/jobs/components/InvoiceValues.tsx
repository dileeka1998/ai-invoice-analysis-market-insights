import { fieldLabel } from '../../../shared/utils/field-label';
import type { ExtractedField } from '../api/jobs';
import type { ReviewField } from '../../review/api/review';

type Field = ExtractedField | ReviewField;
type Row = { id: number; fields: Field[] };

function Value({ field, sources }: { field: Field; sources: boolean }) {
  const page = 'originalValue' in field
    ? field.manualSource?.pageIndex ?? field.source?.pageIndex ?? field.sourcePage
    : field.source.pageIndex;
  const score = 'confidence' in field && field.confidence?.score_type === 'probability' ? field.confidence.value : null;
  return <span className="invoice-value">
    {'printedValue' in field ? field.printedValue ?? field.value : field.value}
    {sources && <small>
      {page !== undefined && <span>Page {page + 1}</span>}
      {score !== null && <span>Model score {score.toFixed(3)}</span>}
      {'edited' in field && field.edited && <span>Edited</span>}
    </small>}
  </span>;
}

export function FieldList({ fields, sources }: { fields: Field[]; sources: boolean }) {
  if (!fields.length) return <p className="detail-empty">No invoice fields detected.</p>;
  return <dl className="invoice-fields">
    {fields.map(field => <div key={field.id} className={field.value.length > 65 ? 'wide-field' : undefined}>
      <dt>{fieldLabel(field.label, field.printedLabel ?? ('custom' in field ? field.custom?.printedLabel : undefined))}</dt>
      <dd><Value field={field} sources={sources} /></dd>
    </div>)}
  </dl>;
}

const columns = new Map([
  ['line_item_description', 'Description'], ['line_item_quantity', 'Quantity'],
  ['line_item_unit_price_gross', 'Unit price'], ['line_item_amount_gross', 'Amount'],
]);

// Keep the same column for every value, even when the model skips or repeats a field.
// Uncommon, net and user-defined fields retain their own labels inside the row.
export function LineTable({ items, sources = false }: { items: Row[]; sources?: boolean }) {
  if (!items.length) return <p className="detail-empty">No line items detected.</p>;
  return <div className="line-table extraction-items">
    <table aria-label="Line items">
      <thead><tr><th scope="col">#</th>
        {Array.from(columns, ([key, label]) => <th key={key} scope="col">{label}</th>)}
      </tr></thead>
      <tbody>{items.map((row, index) => {
        const extras = row.fields.filter(f => !columns.has(f.label) || 'custom' in f && f.custom);
        return <tr key={row.id}>
          <th scope="row">{index + 1}</th>
          {Array.from(columns, ([key, label]) => {
            const fields = row.fields.filter(f => f.label === key && !extras.includes(f));
            return <td key={key} data-column={label}>
              {fields.length ? fields.map(field => <Value key={field.id} field={field} sources={sources} />)
                : <span className="absent-value" aria-label="Missing">—</span>}
              {key === 'line_item_description' && extras.length > 0 && <FieldList fields={extras} sources={sources} />}
            </td>;
          })}
        </tr>;
      })}</tbody>
    </table>
  </div>;
}
