// Show recorded synthetic retrieval metrics only after explicit HR request.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Node {
  constructor() { this.children=[]; this.handlers={}; this.value=''; this.textContent=''; }
  addEventListener(name, fn) { this.handlers[name]=fn; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  reset() {}
}
const ids = new Map();
const document = {getElementById(id) { if (!ids.has(id)) ids.set(id,new Node()); return ids.get(id); }, createElement() { return new Node(); }};
const item = {answerable_cases:11,expected_in_excerpts:9,unsupported_cases:8,unsupported_abstentions:8,unsupported_with_suggestions:1,authorization_violations:0,filter_violations:0,citation_violations:0,http_errors:0};
let resolve;
const fetch = async path => {
  if(path === '/api/auth/me') return {status:401,ok:false,json:async()=>({})};
  if(path === '/api/hr/evaluations/retrieval-recorded') return new Promise(r=>{resolve=r;});
  return {status:200,ok:true,json:async()=>[]};
};
const ctx = vm.createContext({document,fetch,URLSearchParams,console,Date,Error,Promise,setTimeout});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),ctx);
const tick = () => new Promise(r=>setImmediate(r));
const response = {status:200,ok:true,json:async()=>({notice:'Historical synthetic diagnostic',created_utc:'2026-11-14',dataset:'fictional',summary:{lexical:item,hybrid:item}})};
async function run() {
  await tick();
  ids.get('load-evaluation').handlers.click();
  await tick(); resolve(response); await tick(); await tick();
  assert(ids.get('evaluation-results').children.some(n=>n.textContent==='Historical synthetic diagnostic'));
  assert(ids.get('evaluation-results').children.some(n=>n.children.some(c=>c.textContent==='Expected source found: 9 of 11 answerable questions.')));
  ids.get('load-evaluation').handlers.click(); await tick();
  vm.runInContext('signedOut()',ctx); resolve(response); await tick(); await tick();
  assert.equal(ids.get('evaluation-results').children.length,0);
}
run().catch(error=>{console.error(error);process.exitCode=1;});
