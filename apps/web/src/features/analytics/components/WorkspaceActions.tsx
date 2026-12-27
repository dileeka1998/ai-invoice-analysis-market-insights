import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../../shared/api/client';
import { DetailIcon } from '../../jobs/components/DetailIcon';
import { downloadReport, listWorkspaces, openWorkspace, removeWorkspace, saveWorkspace } from '../api/workspaces';
import type { SavedWorkspace, ViewSettings, WorkspaceSummary } from '../api/workspaces';
import './workspaces.css';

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
  const modal = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<'save' | 'list'>();
  const [items, setItems] = useState<WorkspaceSummary[]>();
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!mode) return;
    const element = modal.current!;
    element.showModal();
    const controller = new AbortController();
    if (mode === 'list') {
      listWorkspaces(controller.signal).then(result => {
        if (!controller.signal.aborted) setItems(result);
      }).catch(reason => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError('Unable to load saved workspaces. Close and try again.');
      });
    }
    return () => { controller.abort(); element.close(); };
  }, [mode, onSessionExpired]);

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

  function open(load: () => Promise<SavedWorkspace>) {
    void run(async () => {
      const item = await load();
      onOpen(item);
      show();
    });
  }

  function remove(item: WorkspaceSummary) {
    if (!window.confirm('Delete the saved workspace “' + item.name + '”? Your invoices will be kept.')) return;
    void run(async () => {
      await removeWorkspace(item.id);
      setItems(list => list?.filter(entry => entry.id !== item.id));
    });
  }

  return <>
    <button type="button" className="secondary" onClick={() => show('list')} disabled={busy}>
      <DetailIcon name="layers" />Saved workspaces
    </button>
    {current ? <button type="button" className="primary" disabled={busy}
      onClick={() => run(() => downloadReport(current.id))}><DetailIcon name="file" />Export report</button>
      : <button type="button" className="primary" onClick={() => show('save')} disabled={!version || busy}>
        <DetailIcon name="brief" />Save workspace</button>}
    {!mode && error && <p role="alert" className="error">{error}</p>}
    {mode && <dialog ref={modal} className="saved-dialog" aria-labelledby="saved-heading"
      onCancel={event => { event.preventDefault(); if (!busy) show(); }}>
      <header>
        <h2 id="saved-heading"><DetailIcon name="layers" />{mode === 'save' ? 'Save workspace' : 'Saved workspaces'}</h2>
        <button type="button" className="secondary" onClick={() => show()} disabled={busy}>Close</button>
      </header>
      {error && <p role="alert" className="error">{error}</p>}
      {mode === 'save' ? <form onSubmit={event => {
        event.preventDefault();
        if (name.trim() && version) open(() => saveWorkspace(name.trim(), settings, version));
      }}>
        <label>Workspace name
          <input autoFocus required maxLength={100} value={name} disabled={busy}
            placeholder="December supplier review" onChange={event => setName(event.target.value)} />
        </label>
        <p>Save a private copy of the results, filters and report layout. Later invoice changes won’t alter this copy.</p>
        <button className="primary" type="submit" disabled={busy || !name.trim() || !version}>
          {busy ? 'Saving…' : 'Save snapshot'}
        </button>
      </form> : <>
        <p>Open a snapshot or download its printable HTML report.</p>
        {!items && !error && <p role="status">Loading workspaces…</p>}
        {items?.length === 0 && <p>No workspaces saved yet. Save your current analysis to find it here.</p>}
        <ul>{items?.map(item => <li key={item.id}>
          <div><strong>{item.name}</strong><small>{savedTime(item)}</small></div>
          <div className="saved-buttons">
            <button className="secondary" type="button" disabled={busy} onClick={() => open(() => openWorkspace(item.id))}>Open</button>
            <button className="secondary" type="button" disabled={busy} onClick={() => run(() => downloadReport(item.id))}>Export</button>
            <button className="secondary" type="button" disabled={busy || current?.id === item.id}
              aria-label={'Delete ' + item.name} title={current?.id === item.id ? 'Switch to live data before deleting this snapshot' : 'Delete workspace'}
              onClick={() => remove(item)}><DetailIcon name="trash" /></button>
          </div>
        </li>)}</ul>
        {current && <p>Choose <strong>Use live data</strong> before deleting the open snapshot.</p>}
      </>}
    </dialog>}
  </>;
}
