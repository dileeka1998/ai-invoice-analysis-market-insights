import { request } from '../../../shared/api/client';
import { downloadFile, type WorkspaceSummary } from '../api/workspaces';
import type { ReportFormat } from '../exports/report';
import type { Release, Result, RowRef } from './market';

export interface SavedMarket extends WorkspaceSummary {
  snapshot: {
    result: Result;
    aluminium?: Release;
    rate?: Release;
    trend: { month: string; value: string | null }[];
    selected?: string;
  };
}

const path = 'market/reports';
const reportPath = (id: string) => path + '/' + encodeURIComponent(id);

export const marketReports = {
  list: (signal: AbortSignal) => request<WorkspaceSummary[]>(path, { signal }),
  load: (id: string) => request<SavedMarket>(reportPath(id)),
  erase: (id: string) => request<void>(reportPath(id), { method: 'DELETE' }),
  download: (id: string, format: ReportFormat) => downloadFile(path, id, 'market-report-', format, async () => {
    const { marketReport } = await import('../exports/report');
    return marketReport(await marketReports.load(id));
  }),
};

export function saveReport(name: string, ref: RowRef, version: string, commodity: string, fx: string,
  chart: { end: string; selected: string }) {
  return request<SavedMarket>(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      name, id: ref.id, revision: ref.revision, rowId: ref.rowId, version,
      ...(commodity && { commodity, end: chart.end, selected: chart.selected }),
      ...(fx && { fx }),
    }),
  });
}
