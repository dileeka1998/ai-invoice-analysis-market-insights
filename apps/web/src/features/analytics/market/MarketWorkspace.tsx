import { useCallback, useMemo, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { BannerWaves } from '../../../shared/ui/BannerWaves';
import { defaultFilters, getInvoice, getInvoices } from '../../invoices/api/invoices';
import { formatDate } from '../../invoices/utils/format';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { marketLayout } from '../canvas/layout';
import { ReportCanvas } from '../canvas/ReportCanvas';
import { EvidenceProvider } from '../evidence/EvidenceDialog';
import { getComparison, getReleases, price, rowPath, saveDecision, type Confirmation } from './market';
import { marketError, useMarketData } from './useMarketData';
import { Comparison, History, SourceButton } from './PurchasePanels';
import { Reference } from './Reference';
import './market.css';

interface Props {
  onSessionExpired: () => void;
  onBack: () => void;
}

export function MarketWorkspace(props: Props) {
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion(v => v + 1);
  return <EvidenceProvider key={version} onRefresh={refresh} onSessionExpired={props.onSessionExpired}>
    <MarketView {...props} refresh={refresh} />
  </EvidenceProvider>;
}

function MarketView({ onBack, onSessionExpired, refresh }: Props & { refresh: () => void }) {
  const [page, setPage] = useState(1);
  const [invoiceId, setInvoiceId] = useState('');
  const [rowId, setRowId] = useState<number>();
  const [commodity, setCommodity] = useState('');
  const [rate, setRate] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [change, setChange] = useState(0);
  const releases = useMarketData(getReleases, onSessionExpired);
  const register = useMarketData(useCallback((signal: AbortSignal) =>
    getInvoices({ ...defaultFilters, page }, signal), [page]), onSessionExpired);
  const invoices = register.data?.items;
  const id = invoiceId || invoices?.[0]?.id;
  const loadInvoice = useMemo(() => id ? (signal: AbortSignal) => getInvoice(id, signal) : null, [id]);
  const invoice = useMarketData(loadInvoice, onSessionExpired);
  const rows = invoice.data?.lineItems;
  const row = rowId === undefined ? rows?.[0] : rows?.find(item => item.id === rowId);
  const fx = row?.currency === 'LKR' ? rate : '';
  const ref = useMemo(() => invoice.data && row
    ? { id: invoice.data.id, revision: invoice.data.revision, rowId: row.id } : null, [invoice.data, row]);
  const loadComparison = useMemo(() => ref &&
    ((signal: AbortSignal) => getComparison(ref, commodity, fx, signal)), [ref, commodity, fx, change]);
  const result = useMarketData(loadComparison, onSessionExpired);
  const data = result.data;
  const failure = register.error || invoice.error || result.error;
  const pageCount = Math.ceil((register.data?.total ?? 0) / defaultFilters.pageSize);

  function selectInvoice(value: string) {
    setInvoiceId(value);
    selectRow(undefined);
  }

  function selectRow(value?: number) {
    setRowId(value);
    setRate('');
    setError('');
  }

  async function decide(decision: Confirmation | null) {
    if (!data || saving) return;
    setError('');
    setSaving(true);
    try {
      await saveDecision(data.item.source, decision);
      setChange(v => v + 1);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) return onSessionExpired();
      if (failure instanceof ApiError && (failure.status === 404 || failure.status === 409)) {
        setChange(v => v + 1);
      }
      setError(marketError(failure));
    } finally {
      setSaving(false);
    }
  }

  return <main className="workspace-page analytics-workspace market-workspace">
    <header>
      <div>
        <button className="market-back" onClick={onBack} disabled={saving}><DetailIcon name="back" />Back to analytics</button>
        <h1>Market insights</h1>
        <p>Compare a verified purchase with its monthly aluminium benchmark or earlier purchases.</p>
      </div>
      <button className="secondary" onClick={refresh} disabled={saving}><DetailIcon name="refresh" />Refresh</button>
    </header>
    <div className="workspace-panel market-picker" role="group" aria-label="Purchase selection">
      <label>Verified invoice
        <select value={id ?? ''} disabled={!invoices?.length || saving} onChange={e => selectInvoice(e.target.value)}>
          {!invoices?.length && <option value="">{register.data ? 'No verified invoices' : 'Select invoice'}</option>}
          {invoices?.map(item => <option key={item.id} value={item.id}>
            {item.number || item.filename} · {item.supplier || 'Unknown supplier'} · {formatDate(item.issuedOn)}
          </option>)}
        </select>
      </label>
      <label>Line item
        <select value={row?.id ?? ''} disabled={!rows?.length || saving} onChange={e => selectRow(Number(e.target.value))}>
          {!rows?.length && <option value="">{rows ? 'No line items' : 'Select line item'}</option>}
          {rows?.map((item, i) => <option key={item.id} value={item.id}>
            {i + 1} · {item.description || 'Missing description'} · {item.unitPrice ?? 'No price'} {item.unit}
          </option>)}
        </select>
      </label>
      {pageCount > 1 && <div className="market-pager">
        <button className="secondary" disabled={saving || page === 1}
          onClick={() => { selectInvoice(''); setPage(page - 1); }}>Previous</button>
        {page} / {pageCount}
        <button className="secondary" disabled={saving || page >= pageCount}
          onClick={() => { selectInvoice(''); setPage(page + 1); }}>Next</button>
      </div>}
    </div>
    {failure ? <p role="alert" className="error">{failure}</p> : data ?
      <section className="workspace-banner market-purchase" aria-label="Selected purchase">
        <BannerWaves />
        <div>
          <small>{data.item.supplier || 'Unknown supplier'} · {formatDate(data.item.issuedOn)}</small>
          <h2>{data.item.description || 'Missing description'}</h2>
          <small>{invoice.data?.filename} · Revision {data.item.source.revision} · Row ID {data.item.source.rowId}</small>
        </div>
        <div><small>Gross unit price</small><strong>{price(data.item)}</strong>
          <SourceButton item={data.item} />
        </div>
      </section> :
      <p role="status">{register.data?.total === 0 ? 'Verify an invoice in Uploads to compare a purchase.'
        : rows?.length === 0 ? 'This invoice has no verified line items. Choose another invoice.'
        : 'Loading verified purchase…'}</p>}
    <ReportCanvas layout={marketLayout} panels={{
      MarketComparison: <Comparison key={ref && rowPath(ref)} result={data}
        saving={saving} error={error} decide={decide} />,
      MarketReference: <Reference releases={releases.data} error={releases.error}
        month={invoice.data?.issuedOn?.slice(0, 7)} showRate={row?.currency === 'LKR'} saving={saving} commodity={commodity} rate={rate}
        onCommodity={setCommodity} onRate={setRate} onSessionExpired={onSessionExpired} />,
      MarketHistory: <History result={data} />,
    }} />
  </main>;
}
