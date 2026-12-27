// One consistent set of small, stroke-based interface symbols.
const paths = {
  live: 'M2 12h5l3-9 4 18 3-9h5',
  chart: 'M3 3v17h18M6 15l4-5 4 3 6-8',
  lab: 'M9 3h6m-5 0v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3M7 14h10',
  history: 'M3 11A9 9 0 1 1 5 18M3 5v6h6m3-4v5l3 2',
  stack: 'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  chip: 'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  gpu: 'M3 5h17v13H3zM3 8H1m10 3.5a2.5 2.5 0 1 0 0 .1M16 9v5M7 18v2h8v-2m5-8h2v4h-2',
  ram: 'M2 6h20v12H2zM6 9v4m4-4v4m4-4v4m4-4v4M6 18v2m4-2v2m4-2v2m4-2v2',
  pulse: 'M2 18h2M6 18v-8m4 8V5m4 13v-6m4 6V7m4 11v-3',
  swap: 'M4 7h15l-3-3m4 13H5l3 3M4 7l3 3m13 7-3-3',
  energy: 'M13 2 3 14h8l-1 8 11-13h-9z',
  speed: 'M3.8 18a10 10 0 1 1 16.4 0M12 14l5-6m-6 7a1 1 0 1 0 2 0 1 1 0 1 0-2 0M5 12h1m12 0h1M12 5v1',
  time: 'M20 14a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 10v4l3 1M9 2h6m-3 0v4m6 2 2-2',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l4 2',
  cube: 'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  tune:
    'M4 6h10m4 0h2M4 12h3m4 0h9M4 18h8m4 0h4M14 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0M7 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0m5 6a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
  play: 'M6 4l13 8-13 8z',
  stop: 'M5 5h14v14H5z',
  down: 'm6 9 6 6 6-6',
  right: 'm9 5 7 7-7 7',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  exit: 'M5 4h8v16H5M9 12h13m-5-5 5 5-5 5',
  x: 'm6 6 12 12m0-12L6 18',
  check: 'm5 12 4 4L19 6',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.5',
  copy: 'M8 8h12v13H8zM4 16V3h12',
  expand: 'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
  refresh: 'M20 5v6h-6m6 0a8 8 0 1 0-1 5',
  save: 'M4 8V4h12l4 4v12H4zM8 20v-8h8v8M8 4v4h6V4',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5',
  plus: 'M12 5v14M5 12h14',
  compare: 'M4 8h16m-4-4 4 4-4 4M20 16H4m4-4-4 4 4 4',
  search: 'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0m-2 6 5 5',
  folder: 'M2 5h8l2 3h10v12H2z',
  window: 'M3 4h18v16H3zM3 9h18M6 6.5h.1M9 6.5h.1',
  warning: 'M12 3 2 21h20zM12 10v4m0 3v.2',
  flash: 'M5 3h14v18H5zM8 7h8M8 11h8m-8 4h4',
  book: 'M5 3h15v18H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM3 17h17M8 7h7M8 11h5',
}
export function icon(id, size = 17) {
  return '<svg class="icon" width="' + size + '" height="' + size +
    '" aria-hidden="true" viewBox="0 0 24 24" fill="' +
    (['play', 'stop'].includes(id) ? 'currentColor' : 'none') +
    '" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[id] + '"/></svg>'
}
