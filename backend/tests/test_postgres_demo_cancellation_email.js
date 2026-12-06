// The original recipient and cancellation text are explicitly reviewed.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Node {
  constructor() { this.children=[]; this.handlers={}; this.value=''; this.textContent=''; this.dataset={}; }
  addEventListener(name, handler) { this.handlers[name]=handler; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  reset() {}
}
const ids=new Map();
const document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id);},createElement(){return new Node();},addEventListener(){}};
let approved=false, sent=0, state=null;
const response=data=>({status:200,ok:true,json:async()=>data});
const payload=()=>({recipient:'test@example.com',start_at:'2099-01-01T10:00:00Z',end_at:'2099-01-01T11:00:00Z',subject:'Interview cancellation',body:'Cancelled.',notice:'Recipient unverified.',state,can_send:!state||state==='rejected',fingerprint:'a'.repeat(64)});
const fetch=async(path, options={})=>{
  if(path==='/api/auth/me') return {status:401,ok:false,json:async()=>({})};
  if(path==='/api/google/interviews/7/cancellation-email') {
    if(options.method==='POST') { const body=JSON.parse(options.body); assert.equal(body.fingerprint,'a'.repeat(64)); assert.equal(body.confirmed,true); sent++; state='confirmed'; }
    return response(payload());
  }
  return response([]);
};
const context=vm.createContext({document,window:{confirm:()=>approved},fetch,URLSearchParams,console,Date,Error,Promise,setTimeout});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const all=node=>[node,...node.children.flatMap(all)];
const find=text=>all(ids.get('interviews')).find(node=>node.textContent===text);
async function click(text) { const node=find(text); assert(node,`Missing ${text}`); await node.handlers.click(); await tick(); }
async function run() {
  await tick();
  const item='[{id:7,application_id:1,status:"cancelled",completed:false,start_at:"2099-01-01T10:00:00Z",end_at:"2099-01-01T11:00:00Z",interviewer:"HR"}]';
  vm.runInContext(`user={role:"candidate"}; renderInterviews(${item})`,context);
  assert(!find('Review cancellation email'));
  vm.runInContext(`user={role:"hr"}; renderInterviews(${item})`,context);
  await click('Review cancellation email');
  assert(find('Original recipient (unverified): test@example.com'));
  assert(find('Interview cancellation') || find('Subject: Interview cancellation'));
  await click('Send reviewed cancellation email');
  assert.equal(sent,0);
  approved=true;
  await click('Send reviewed cancellation email');
  assert.equal(sent,1);
  assert(find('Cancellation email state: confirmed'));
  assert(!find('Send reviewed cancellation email'));
}
run().catch(error=>{console.error(error);process.exitCode=1;});
