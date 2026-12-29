import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { downloadReport, listWorkspaces, openWorkspace, removeWorkspace, saveWorkspace } from '../api/workspaces';
import type { SavedWorkspace, ViewSettings, WorkspaceSummary } from '../api/workspaces';
import './workspaces.css';
import { ExportDialog } from '../exports/ExportDialog';
import type { ReportFormat } from '../exports/report';

const timestamp = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'long' });
export const savedTime = (item: WorkspaceSummary) => timestamp.format(new Date(item.savedAt));

interface Props {
  settings: ViewSettings;
  version?: string;
  current?: SavedWorkspace;
  onOpen: (item: SavedWorkspace) => void;
  onSessionExpired: () => void;
}

export function WorkspaceActions({ settings, version, current, onOpen, onSessionExpired }: Props) {
  return <SavedActions current={current} onOpen={onOpen} onSessionExpired={onSessionExpired}
    list={listWorkspaces} load={openWorkspace} download={downloadReport} erase={removeWorkspace}
    save={version ? name => saveWorkspace(name, settings, version) : undefined} />;
}

interface Actions<T extends WorkspaceSummary> {
  market?: boolean;
  disabled?: boolean;
  current?: T;
  onOpen: (item: T) => void;
  onSessionExpired: () => void;
  list: (signal: AbortSignal) => Promise<WorkspaceSummary[]>;
  load: (id: string) => Promise<T>;
  download: (id: string, format: ReportFormat) => Promise<void>;
  erase: (id: string) => Promise<void>;
  save?: (name: string) => Promise<T>;
}

export function SavedActions<T extends WorkspaceSummary>({ market, disabled, current, onOpen, onSessionExpired,
  list, load, download, erase, save }: Actions<T>) {
  const noun = market ? 'market report' : 'workspace';
  const heading = 'Saved ' + noun + 's';
  const modal = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<'save' | 'list'>();
  const [items, setItems] = useState<WorkspaceSummary[]>();
  const [exportItem, setExportItem] = useState<WorkspaceSummary>();
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!mode) return;
    const element = modal.current!;
    element.showModal();
    const controller = new AbortController();
    if (mode === 'list') {
      list(controller.signal).then(result => {
        if (!controller.signal.aborted) setItems(result);
      }).catch(reason => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError('Unable to load saved ' + noun + 's. Close and try again.');
      });
    }
    return () => { controller.abort(); element.close(); };
  }, [mode, onSessionExpired, list, noun]);

  function show(next?: 'save' | 'list') {
    setError('');
    setName('');
    setItems(undefined);
    setMode(next);
  }

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
      else setError(reason instanceof ApiError && reason.status < 500 ? reason.message : 'Unable to complete the request. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  function open(read: () => Promise<T>) {
    void run(async () => {
      const item = await read();
      onOpen(item);
      show();
    });
  }

  function remove(item: WorkspaceSummary) {
    if (!window.confirm('Delete the saved ' + noun + ' “' + item.name + '”? Your invoices will be kept.')) return;
    void run(async () => {
      await erase(item.id);
      setItems(list => list?.filter(entry => entry.id !== item.id));
    });
  }

  return <>
    <button type="button" className="secondary" onClick={() => show('list')} disabled={busy || disabled}>
      <DetailIcon name="layers" />{heading}
    </button>
    {current ? <button type="button" className="primary" disabled={busy}
      onClick={() => setExportItem(current)}><DetailIcon name="file" />Export report</button>
      : <button type="button" className="primary" onClick={() => show('save')} disabled={!save || busy || disabled}>
        <DetailIcon name="brief" />Save {market ? 'report' : 'workspace'}</button>}
    {!mode && error && <p role="alert" className="error">{error}</p>}
    {mode && <dialog ref={modal} className="saved-dialog" aria-labelledby="saved-heading"
      onCancel={event => { event.preventDefault(); if (!busy) show(); }}>
      <header>
        <h2 id="saved-heading"><DetailIcon name="layers" />{mode === 'save' ? 'Save ' + noun : heading}</h2>
        <button type="button" className="secondary" onClick={() => show()} disabled={busy}>Close</button>
      </header>
      {error && <p role="alert" className="error">{error}</p>}
      {mode === 'save' ? <form onSubmit={event => {
        event.preventDefault();
        if (name.trim() && save) open(() => save(name.trim()));
      }}>
        <label>{market ? 'Report name' : 'Workspace name'}
          <input autoFocus required maxLength={100} value={name} disabled={busy}
            placeholder="December supplier review" onChange={event => setName(event.target.value)} />
        </label>
        <p>{market ? 'Save the purchase, comparison outcome, selected releases and chart. The private copy includes recorded evidence and excludes unsubmitted notes.'
          : 'Save a private copy of the results, filters and report layout. Later invoice changes won’t alter this copy.'}</p>
        <button className="primary" type="submit" disabled={busy || !name.trim() || !save}>
          {busy ? 'Saving…' : 'Save snapshot'}
        </button>
      </form> : <>
        <p>Open a snapshot or export it as PDF, Excel, CSV or HTML.</p>
        {!items && !error && <p role="status">Loading {noun}s…</p>}
        {items?.length === 0 && <p>No {noun}s saved yet. Save your current analysis to find it here.</p>}
        <ul>{items?.map(item => <li key={item.id}>
          <div><strong>{item.name}</strong><small>{savedTime(item)}</small></div>
          <div className="saved-buttons">
            <button className="secondary" type="button" disabled={busy} onClick={() => open(() => load(item.id))}>Open</button>
            <button className="secondary" type="button" disabled={busy} onClick={() => setExportItem(item)}>Export</button>
            <button className="secondary" type="button" disabled={busy || current?.id === item.id}
              aria-label={'Delete ' + item.name} title={current?.id === item.id ? 'Switch to live data before deleting this snapshot' : 'Delete ' + noun}
              onClick={() => remove(item)}><DetailIcon name="trash" /></button>
          </div>
        </li>)}</ul>
        {current && <p>Choose <strong>Use live data</strong> before deleting the open snapshot.</p>}
      </>}
    </dialog>}
    {exportItem && <ExportDialog item={exportItem} download={download}
      close={() => setExportItem(undefined)} onSessionExpired={onSessionExpired} />}
  </>;
}
