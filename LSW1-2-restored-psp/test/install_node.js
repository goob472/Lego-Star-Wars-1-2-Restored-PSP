/* node test/install_node.js DATA.js PSP_FOLDER OUT_FOLDER  - run the web installer's core in Node */
const io = require('./nodeio');
require(require('path').resolve(process.argv[2]));
const L = io.load();
L.install({ psp: io.srcDir(process.argv[3]), out: io.outDir(process.argv[4]), log: m => console.log(m) })
  .then(() => console.log('INSTALL OK'), e => { console.error('INSTALL FAILED:', e.message); process.exit(1); });
