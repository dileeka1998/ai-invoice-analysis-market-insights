import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import type { WorkspaceSummary } from '../api/workspaces';
import type { ReportFormat } from './report';

const formats = [
  ['pdf', 'PDF', 'Print-ready document'],
  ['xlsx', 'Excel', 'Formatted report and filterable data'],
  ['csv', 'CSV', 'Data for import'],
  ['html', 'HTML', 'Offline web page'],
] as const;

interface Props {
  item: WorkspaceSummary;
  download: (id: string, format: ReportFormat) => Promise<void>;
  close: () => void;
  onSessionExpired: () => void;
}

export function ExportDialog({ item, download, close, onSessionExpired }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [format, setFormat] = useState<ReportFormat>('pdf');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  async function submit() {
    if (busy) return;
    setError('');
    setBusy(true);
    try {
      await download(item.id, format);
      close();
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) return onSessionExpired();
      setError(reason instanceof ApiError && reason.status === 404 ? reason.message
        : 'Unable to export this report. Try again or choose a different format.');
      setBusy(false);
    }
  }

  return <dialog className="saved-dialog export-dialog" ref={dialog} aria-labelledby="export-title"
    onCancel={event => { event.preventDefault(); if (!busy) close(); }}>
    <header><h2 id="export-title">Export report</h2></header>
    <p>{item.name}</p>
    <form onSubmit={event => { event.preventDefault(); void submit(); }}>
      <fieldset disabled={busy}>
        <legend>File format</legend>
        {formats.map(([key, label, hint]) => <label key={key} className="export-choice">
          <input type="radio" name="format" value={key} checked={format === key}
            onChange={() => setFormat(key)} aria-label={label} />
          <span>{label} <small>.{key}</small><span>{hint}</span></span>
        </label>)}
      </fieldset>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="saved-buttons">
        <button type="button" className="secondary" disabled={busy} onClick={close}>Cancel</button>
        <button type="submit" className="primary" disabled={busy}>{busy ? 'Preparing…' : 'Download'}</button>
      </div>
    </form>
  </dialog>;
}
