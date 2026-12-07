// Resumable reviews must complete preparation before HR may approve.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Node {
  constructor(tag='div') { this.tag=tag; this.children=[]; this.handlers={}; this.value=''; this.textContent=''; this.dataset={}; }
  addEventListener(name, fn) { this.handlers[name]=fn; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  reset() {}
}
const ids=new Map();
const document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id);},createElement(tag){return new Node(tag);},addEventListener(){}};
const response=(data,status=200)=>({status,ok:status>=200&&status<300,json:async()=>data});
const requests=[]; let ready=false, proposedSlot, proposedIntent='advance', proposedTerms, consent=false;
const fetch=async(path,opts={})=>{
  requests.push({path,opts});
  if(path==='/api/auth/me') return response({},401);
  if(path==='/api/applications/7/graph-review-preparations') { const body=JSON.parse(opts.body); proposedSlot=body.slot; proposedIntent=body.intent; proposedTerms=body.offer_details; return response({id:9}); }
  if(path==='/api/applications/7/graph-review-drafts') return response([{id:9,status:'pending'}]);
  if(path==='/api/graph-review-drafts/9') return response({status:'pending',intent:proposedIntent,stale:false,result:{},slot:proposedSlot,offer_details:proposedTerms,
    preparation:{completed:ready?['parser','matching','status','scheduling','policy']:['parser'],next:ready?'human_review':'matching',ready,suggested_step:ready?'review_advance':null}});
  if(path==='/api/graph-review-drafts/9/prepare') { ready=true; return response({}); }
  if(path==='/api/graph-review-drafts/9/prepare-all') { ready=true; return response({}); }
  if(path==='/api/graph-review-drafts/9/ai-suggestion') return response({suggested_step:'review_rubric',notice:'No action taken.'});
  if(path==='/api/graph-review-drafts/9/resume') return response({});
  if(path==='/api/applications') return response([{id:7,status:'advanced',job_id:'j',candidate_id:4}]);
  if(path==='/api/workflows/7' && opts.method==='POST') return response({application_id:7,status:'submitted',screened:true,last_step:'screen',next_step:'human_review'});
  if(path==='/api/workflows/7') return response({application_id:7,status:'advanced',screened:true,next_step:'schedule_interview'});
  if(path==='/api/hr/interview-cancellations') return response({items:[],next_before:null});
  return response([]);
};
const context=vm.createContext({document,fetch,URLSearchParams,console,Date,Error,Promise,setTimeout,window:{confirm:()=>consent}});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const descendants=n=>[n,...n.children.flatMap(descendants)];
const find=text=>descendants(ids.get('applications')).find(n=>n.textContent===text);
async function click(text){const node=find(text);assert(node,`Missing ${text}`);node.handlers.click();await tick();await tick();}
async function run(){
  await tick();
  vm.runInContext('user={role:"hr"}; renderApplications([{id:7,status:"submitted",job_id:"j",candidate_id:4}],[])',context);
  await click('View workflow status');
  assert(requests.some(r=>r.path==='/api/workflows/7'));
  assert(find('Next step: Schedule an interview'));
  assert(find('HR decisions remain manual; this status summarizes saved records.'));
  await click('Run next workflow step');
  assert(requests.some(r=>r.path==='/api/workflows/7' && r.opts.method==='POST'));
  assert(find('Next step: Human review'));
  vm.runInContext('renderApplications([{id:7,status:"submitted",job_id:"j",candidate_id:4}],[])',context);
  await click('Start resumable advancement proposal');
  await click('Open saved reviews'); await click('Open review');
  assert(find('Continue preparation')); assert(!find('Approve advancement'));
  await click('Complete remaining preparation');
  assert.equal(requests.filter(r=>r.path.endsWith('/prepare-all')).length,1);
  assert(find('Approve advancement'));
  await click('Ask AI for a review suggestion');
  assert.equal(requests.filter(r=>r.path.endsWith('/ai-suggestion')).length,0);
  consent=true; await click('Ask AI for a review suggestion');
  assert.equal(requests.filter(r=>r.path.endsWith('/ai-suggestion')).length,1);
  assert(find("AI suggestion: Review the applicant's assessment. No action taken."));
  assert.equal(requests.filter(r=>r.path.endsWith('/resume')).length,0);
  await click('Approve advancement');
  assert.equal(JSON.parse(requests.find(r=>r.path.endsWith('/resume')).opts.body).reviewed,true);
  vm.runInContext('renderApplications([{id:7,status:"submitted",job_id:"j",candidate_id:4}],[])',context);
  const start=find('Proposed interview start (local time) ').children[0];
  const end=find('Proposed interview end (local time) ').children[0];
  const interviewer=find('Proposed interviewer ').children[0];
  start.value='2027-01-04T10:00'; end.value='2027-01-04T11:00'; interviewer.value='Synthetic interviewer';
  const resumable=find('Start resumable advancement and private slot');
  const form=descendants(ids.get('applications')).find(n=>n.tag==='form' && n.children.includes(resumable));
  form.handlers.submit({preventDefault(){},submitter:resumable}); await tick(); await tick();
  assert.deepEqual(proposedSlot, {start_at:new Date(start.value).toISOString(),end_at:new Date(end.value).toISOString(),interviewer:'Synthetic interviewer'});
  ready=false; await click('Open saved reviews'); await click('Open review');
  assert(find(`Proposed private slot (UTC): ${proposedSlot.start_at} to ${proposedSlot.end_at}; interviewer: Synthetic interviewer`));
  assert(!find('Approve advancement and private slot'));
  await click('Continue preparation');
  assert(find('Approve advancement and private slot'));
  assert.equal(requests.filter(r=>r.path.endsWith('/resume')).length,1);
  await click('Approve advancement and private slot');
  assert.equal(requests.filter(r=>r.path.endsWith('/resume')).length,2);
  vm.runInContext('renderApplications([{id:7,status:"advanced",job_id:"j",candidate_id:4}],[])',context);
  const start2=find('Proposed interview start (local time) ').children[0];
  const end2=find('Proposed interview end (local time) ').children[0];
  const interviewer2=find('Proposed interviewer ').children[0];
  start2.value='2027-01-05T10:00'; end2.value='2027-01-05T11:00'; interviewer2.value='Synthetic interviewer';
  const reserve=find('Start resumable private slot proposal');
  const form2=descendants(ids.get('applications')).find(n=>n.tag==='form' && n.children.includes(reserve));
  form2.handlers.submit({preventDefault(){},submitter:reserve}); await tick(); await tick();
  assert.equal(proposedIntent,'reserve_slot');
  ready=false; await click('Open saved reviews'); await click('Open review');
  assert(find('Approval reserves this slot; the candidate must still book it.'));
  assert(!find('Approve private slot'));
  await click('Complete remaining preparation'); await click('Approve private slot');
  assert.equal(requests.filter(r=>r.path.endsWith('/resume')).length,3);
  vm.runInContext('renderApplications([{id:7,status:"advanced",job_id:"j",candidate_id:4}],[])',context);
  const terms=find('Proposed offer terms ').children[0]; terms.value='Synthetic terms';
  const startOffer=find('Start resumable offer review');
  const offerForm=descendants(ids.get('applications')).find(n=>n.tag==='form' && n.children.includes(startOffer));
  offerForm.handlers.submit({preventDefault(){},submitter:startOffer}); await tick(); await tick();
  assert.equal(proposedIntent,'present_offer'); assert.equal(proposedTerms,'Synthetic terms');
  ready=false; await click('Open saved reviews'); await click('Open review');
  assert(find('Synthetic terms')); assert(!find('Approve offer'));
  await click('Complete remaining preparation'); await click('Approve offer');
  assert.equal(requests.filter(r=>r.path.endsWith('/resume')).length,4);
}
run().catch(error=>{console.error(error);process.exitCode=1;});
