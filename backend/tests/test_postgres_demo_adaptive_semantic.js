// Semantic evidence is explicitly requested and discarded if its review becomes stale.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Node {
  constructor(tag='div') { this.tag=tag; this.children=[]; this.handlers={}; this.value=''; this.textContent=''; }
  addEventListener(name, fn) { this.handlers[name]=fn; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  reset() {}
}
const ids=new Map();
const document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id);},createElement(tag){return new Node(tag);}};
const response=data=>({status:200,ok:true,json:async()=>data});
let consent=false, stale=false, calls=0, defer=false, finish;
const fetch=async(path,options={})=>{
  if(path==='/api/auth/me') return {status:401,ok:false,json:async()=>({})};
  if(path==='/api/applications/7/graph-review-drafts') return response([{id:12,status:'pending'}]);
  if(path==='/api/graph-review-drafts/12') return response({status:'pending',stale,intent:'review',result:{},plan:['matching','status'],plan_source:'deterministic',preparation:{ready:true,completed:['matching','status'],next:'human_review',suggested_step:'review_rubric'}});
  if(path==='/api/applications/7/semantic-skill-suggestions') {
    calls++;
    assert.deepEqual(JSON.parse(options.body),{confirmed:true});
    if(defer) return new Promise(resolve=>{finish=resolve;});
    return response({notice:'Unverified evidence',criteria:[{category:'mandatory_skills',label:'Python',candidates:[{retrieval_method:'semantic',excerpt:'Python project'}]}]});
  }
  return response([]);
};
const context=vm.createContext({document,fetch,window:{confirm:()=>consent},URLSearchParams,console,Date,Error,Promise,setTimeout});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const descendants=node=>[node,...node.children.flatMap(descendants)];
const find=text=>descendants(ids.get('applications')).find(node=>node.textContent===text);
async function click(text){const node=find(text);assert(node,`Missing ${text}`);node.handlers.click();await tick();await tick();}
async function run(){
  await tick();
  vm.runInContext('user={role:"candidate"}; renderApplications([{id:7,status:"submitted",job_id:"j"}],[])',context);
  assert(!find('Suggest semantic evidence for this review'));
  vm.runInContext('user={role:"hr"}; renderApplications([{id:7,status:"submitted",job_id:"j",candidate_id:4}],[])',context);
  await click('Open saved reviews'); await click('Open review');
  await click('Suggest semantic evidence for this review'); assert.equal(calls,0);
  consent=true;
  await click('Suggest semantic evidence for this review');
  assert.equal(calls,1); assert(find('semantic: Python project'));
  assert(find('These optional leads are not saved in the review or used for approval.'));
  stale=true;
  await click('Suggest semantic evidence for this review');
  assert.equal(calls,2); assert(!find('semantic: Python project'));
  assert(find('Evidence unavailable or the review changed. Reopen the review and try again.'));
  stale=false;
  defer=true;
  await click('Suggest semantic evidence for this review');
  await click('Open saved reviews');
  finish(response({notice:'Unverified evidence',criteria:[{category:'mandatory_skills',label:'Python',candidates:[{retrieval_method:'semantic',excerpt:'Stale private evidence'}]}]}));
  await tick(); await tick();
  assert(!find('semantic: Stale private evidence'));
}
run().catch(error=>{console.error(error);process.exitCode=1;});
