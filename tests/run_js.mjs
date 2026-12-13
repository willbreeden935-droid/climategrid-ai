// Solve one configuration with the browser model (site/opt-core.js) in Node; prints JSON summary.
import { createRequire } from 'module'; import fs from 'fs';
const require = createRequire(import.meta.url);
const highsLoader = require(process.env.HIGHS_JS || '../site/vendor/highs.js');
const CG = require('../site/opt-core.js');
const params = JSON.parse(process.argv[2] || '{}');
const region = params.region || 'TEX';
if (!/^[A-Z0-9]{2,5}$/.test(region)) throw new Error('bad region');
const data = JSON.parse(fs.readFileSync(new URL(`../site/regions/${region}.json`, import.meta.url)));
const highs = await highsLoader({ locateFile: f => new URL('../site/vendor/' + f, import.meta.url).pathname });
const r = CG.solveWith(highs, data, params); delete r.series; delete r.params;
console.log(JSON.stringify(r));
