const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Node{constructor(tag='div'){this.tag=tag;this.children=[];this.handlers={};this.dataset={};this._value='';this.textContent='';this.hidden=false;this.selectionStart=0;this.selectionEnd=0;this.checked=false;}get value(){return this._value}set value(v){this._value=this.tag==="textarea"?v.replace(/\r\n?/g,"\n"):v}addEventListener(n,f){this.handlers[n]=f}append(...nodes){this.children.push(...nodes)}prepend(...nodes){this.children.unshift(...nodes)}replaceChildren(...nodes){this.children=nodes}setAttribute(){}reset(){}}
const ids=new Map(),document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id)},createElement(t){return new Node(t)},addEventListener(){}};
const criterion={criterion_ref:'c-1',category:'mandatory',label:'Python'};
const response=(data,status=200)=>({status,ok:status>=200&&status<300,json:async()=>data});let calls=[],delayed=null;
const fetch=async(path,options={})=>{calls.push([path,options]);if(path==='/api/auth/me')return response({},401);if(path.endsWith('hr-review-preview'))return response({reference:'a'.repeat(32),job:{title:'Example',required_skills:['Python']},status:'submitted',source_status:'reviewed',source:'Python developer',notice:'Review notice'});if(path.endsWith('rubric-source')){if(delayed)return await new Promise(r=>delayed(r));return response({source_digest:'d'.repeat(64),resume_text:'😀\r\nPython developer',job:{title:'Example'},criteria:[criterion]})}if(path.endsWith('rubric/evidence'))return options.method==='POST'?response({evidence_ref:'e-1',excerpt:'Python'}):response([{evidence_ref:'e-0',application_id:7,start:3,end:9,excerpt:'Python'}]);if(path.endsWith('rubric-assessment'))return response({lower:40,upper:100,audit_event_id:42});if(path.includes('interview-cancellations'))return response({items:[],next_before:null});return response([])};
const context=vm.createContext({document,fetch,window:{confirm:()=>true},URLSearchParams,console,Date,Error,Promise,setTimeout});vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),context);
const tick=()=>new Promise(r=>setImmediate(r)),all=n=>[n,...n.children.flatMap(all)];
async function run(){
  await tick();vm.runInContext('user={role:"hr"}',context);let container=new Node();context.container=container;
  await vm.runInContext('showRubric({id:7},container)',context);
  let nodes=all(container),cv=nodes.find(n=>n.tag==='textarea');assert(cv.readOnly);cv.selectionStart=3;cv.selectionEnd=9;
  const selects=nodes.filter(n=>n.tag==='select');assert.equal(selects.length,2);selects[1].value='e-0';
  await nodes.find(n=>n.textContent==='Attach saved evidence').handlers.click();
  const addEvidence=nodes.find(n=>n.textContent==='Add selected evidence');await addEvidence.handlers.click();
  nodes=all(container);const status=nodes.find(n=>n.tag==='select');status.value='met';
  const form=nodes.find(n=>n.tag==='form'),submit=nodes.find(n=>n.textContent==='Save HR rubric review');
  form.handlers.submit({preventDefault(){},submitter:submit});await tick();await tick();
  const body=JSON.parse(calls.find(([p,o])=>p.endsWith('rubric-assessment')&&o.method==='POST')[1].body);
  assert.deepEqual(body.judgments,[{criterion_ref:'c-1',status:'met',evidence_refs:['e-0','e-1'],reviewed_by_hr:true,absence_review_attested:false}]);
  assert.deepEqual(JSON.parse(calls.find(([p,o])=>p.endsWith('rubric/evidence')&&o.method==='POST')[1].body),{source_digest:'d'.repeat(64),start:3,end:9});
  assert(all(container).some(n=>n.textContent.includes('40 - 100')));
  all(container).find(n=>n.textContent==='Advance using this review').handlers.click();await tick();await tick();
  assert.equal(JSON.parse(calls.find(([p])=>p==='/api/applications/7/decision')[1].body).rubric_event_id,42);
  assert.equal(JSON.parse(calls.find(([p])=>p==='/api/applications/7/decision')[1].body).review_reference,'a'.repeat(32));
  assert(calls.some(([p])=>p==='/api/applications/7/hr-review-preview'));
  container=new Node();context.container=container;let resolve;delayed=r=>resolve=r;
  const pending=vm.runInContext('showRubric({id:7},container).catch(e=>e)',context);await tick();
  vm.runInContext('signedOut(); user={role:"candidate"}',context);resolve(response({source_digest:'x',resume_text:'private',job:{},criteria:[]}));
  await pending;assert.equal(container.children.length,0);
  vm.runInContext('user={role:"candidate"}; renderApplications([{id:7,status:"submitted",job_id:"j"}],[])',context);
  assert(!all(ids.get('applications')).some(n=>n.textContent==='Review weighted rubric'));
}
run().catch(e=>{console.error(e);process.exitCode=1});
