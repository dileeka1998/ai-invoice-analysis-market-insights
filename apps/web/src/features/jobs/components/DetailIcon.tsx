const paths = {
  upload: 'M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
  refresh: 'M20 5v6h-6m6 0a8 8 0 1 0-1.5 6',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
  trash: 'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
  back: 'M20 12H4m7-7-7 7 7 7',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  edit: 'M13.5 6.5l4 4M4 20l4.5-1L20 7.5a2 2 0 0 0 0-3l-.5-.5a2 2 0 0 0-3 0L5 15.5 4 20Z',
  file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6Zm0 0v6h6M8 12h8m-8 4h5',
  brief: 'M4 4h16v16H4zM4 10h16m-9 0v10',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1',
  check: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-13 0 3 3 5-6',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-5v5l3 2',
  alert: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v6m0 3h.01',
  compare: 'M3 19V9h4v10zm7 0V4h4v15zm7 0V7h4v12z',
  activity: 'M2 12h5l3-9 4 18 3-9h5',
  vendor: 'M3 21h18M5 21V4l10-2v19m0-13h4v13M9 7h2m-2 4h2m-2 4h2',
  layers: 'm2 7 10-5 10 5-10 5L2 7Zm0 5 10 5 10-5M2 17l10 5 10-5',
};

export function DetailIcon({ name }: { name: keyof typeof paths }) {
  return <svg className="detail-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>;
}
