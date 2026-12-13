/* Web Worker: runs optimizer jobs off the main thread so the page stays responsive.
   Message in:  {type:'run', jobId, label, params}   Message out: {type:'progress'|'done'|'error', jobId, ...} */
importScripts('vendor/highs.js', 'opt-core.js');
let highs = null, data = null;
const ready = (async () => {
  const [h, d] = await Promise.all([
    Module({ locateFile: f => 'vendor/' + f }),
    fetch('opt.json').then(r => { if (!r.ok) throw new Error('opt.json ' + r.status); return r.json(); }),
  ]);
  highs = h; data = d; postMessage({ type: 'ready', years: d.years, rep_days: d.rep_days, uri: d.uri, fleet: d.fleet, cost: d.cost, cmip6: d.cmip6_dT_month });
})().catch(e => postMessage({ type: 'error', jobId: null, message: 'Solver could not start: ' + e.message }));
const queue = []; let busy = false;
async function pump() {
  if (busy) return; busy = true;
  try {
    await ready;
    while (queue.length) {
      const job = queue.shift();
      postMessage({ type: 'progress', jobId: job.jobId, stage: 'solving', queued: queue.length });
      try {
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
