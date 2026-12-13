/* Web Worker: runs optimizer jobs off the main thread so the page stays responsive.
   Each job names its region (params.region, default US48); that region's inputs (regions/<R>.json) are fetched once and cached.
   Message in:  {type:'run', jobId, label, params}   Message out: {type:'progress'|'done'|'error', jobId, ...} */
importScripts('vendor/highs.js', 'opt-core.js');
let highs = null;
const cache = {};
const regionData = code => {
  if (!/^[A-Z0-9]{2,5}$/.test(code)) return Promise.reject(new Error('unknown region ' + code));
  if (!cache[code]) cache[code] = fetch('regions/' + code + '.json').then(r => { if (!r.ok) throw new Error('regions/' + code + '.json ' + r.status); return r.json(); });
  return cache[code];
};
const ready = Module({ locateFile: f => 'vendor/' + f }).then(h => { highs = h; postMessage({ type: 'ready' }); })
  .catch(e => postMessage({ type: 'error', jobId: null, message: 'Solver could not start: ' + e.message }));
const queue = []; let busy = false;
async function pump() {
  if (busy) return; busy = true;
  try {
    await ready;
    while (queue.length) {
      const job = queue.shift();
      postMessage({ type: 'progress', jobId: job.jobId, stage: 'solving', queued: queue.length });
      try {
        const data = await regionData((job.params && job.params.region) || 'US48');
        const r = CGOpt.solveWith(highs, data, job.params);
        postMessage({ type: 'done', jobId: job.jobId, result: r });
      } catch (e) { postMessage({ type: 'error', jobId: job.jobId, message: String(e && e.message || e) }); }
    }
  } finally { busy = false; }
}
onmessage = e => {
  const m = e.data;
  if (m.type === 'run') { queue.push(m); postMessage({ type: 'progress', jobId: m.jobId, stage: 'queued', queued: queue.length }); pump(); }
  if (m.type === 'cancel') { const i = queue.findIndex(j => j.jobId === m.jobId); if (i >= 0) { queue.splice(i, 1); postMessage({ type: 'error', jobId: m.jobId, message: 'cancelled' }); } }
};
