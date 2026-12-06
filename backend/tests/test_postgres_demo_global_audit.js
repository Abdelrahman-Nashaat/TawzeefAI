// HR audit view applies filters and appends keyset pages without exposing details.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Node {
  constructor(tag='div') {
    this.tag=tag; this.children=[]; this.handlers={}; this.value=''; this.textContent='';
    this.hidden=false; this.disabled=false; this.isConnected=true; this.dataset={};
  }
  addEventListener(name, fn) { this.handlers[name]=fn; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  setAttribute(name, value) { this[name]=value; }
  reset() {}
}

const ids=new Map();
const document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id);},
  createElement(tag){return new Node(tag);},addEventListener(){}};
const $=id=>document.getElementById(id);
const response=data=>({status:200,ok:true,json:async()=>data});
const requests=[];
const rubricRequests=[];
const fetch=async(path)=>{
  if(path==='/api/auth/me')return {status:401,ok:false,json:async()=>({})};
  if(path.startsWith('/api/audit/timeline?')){
    requests.push(path);
    if(path.includes('before=5'))return response({events:[{id:4,application_id:42,job_id:'role-a',actor_id:2,
      action:'decision',created_at:'older',summary:{decision:'advance'}}],next_before:null});
    return response({events:[{id:5,application_id:42,job_id:'role-a',actor_id:2,action:'screened',
      created_at:'newer',summary:{score:70}}],next_before:5});
  }
  if(path.startsWith('/api/audit/rubric?')){
    rubricRequests.push(path);
    if(path.includes('before=7'))return response({events:[{id:6,application_id:42,job_id:'role-a',actor_id:2,
      action:'evidence_created',reference_id:3,created_at:'older rubric'}],next_before:null});
    return response({events:[{id:7,application_id:42,job_id:'role-a',actor_id:2,
      action:'assessment_created',reference_id:9,created_at:'newer rubric'}],next_before:7});
  }
  return response({});
};
const context=vm.createContext({document,fetch,URLSearchParams,console,Date,Error,Promise,setTimeout,window:{}});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,
  '../../frontend/postgres-demo/app.js'),'utf8'),context);
const descendants=node=>[node,...node.children.flatMap(descendants)];

async function run(){
  await new Promise(resolve=>setImmediate(resolve));
  vm.runInContext('sessionGeneration=42; user={role:"hr"}',context);
  $('audit-application-filter').value='42';
  $('audit-job-filter').value='role-a';
  $('audit-action-filter').value='screened';
  await vm.runInContext('loadRecruitmentAudit(false)',context);
  let nodes=descendants($('audit-timeline'));
  assert(nodes.some(node=>node.textContent.includes('newer')));
  assert.equal($('more-audit-timeline').hidden,false);
  await vm.runInContext('loadRecruitmentAudit(true)',context);
  nodes=descendants($('audit-timeline'));
  assert(nodes.some(node=>node.textContent.includes('newer')));
  assert(nodes.some(node=>node.textContent.includes('older')));
  assert.equal($('more-audit-timeline').hidden,true);
  assert.equal(requests[0],'/api/audit/timeline?application_id=42&job_id=role-a&action=screened');
  assert.equal(requests[1],'/api/audit/timeline?application_id=42&job_id=role-a&action=screened&before=5');
  $('audit-job-filter').value='role-b';
  await vm.runInContext('loadRecruitmentAudit(true)',context);
  nodes=descendants($('audit-timeline'));
  assert(nodes.some(node=>node.textContent.includes('newer')));
  assert(!nodes.some(node=>node.textContent.includes('older')));
  assert.equal(requests[2],'/api/audit/timeline?application_id=42&job_id=role-b&action=screened');

  $('audit-job-filter').value='role-a';
  await vm.runInContext('loadRubricAudit(false)',context);
  nodes=descendants($('rubric-audit-timeline'));
  assert(nodes.some(node=>node.textContent.includes('newer rubric')&&node.textContent.includes('reference 9')));
  assert.equal($('more-rubric-audit').hidden,false);
  await vm.runInContext('loadRubricAudit(true)',context);
  nodes=descendants($('rubric-audit-timeline'));
  assert(nodes.some(node=>node.textContent.includes('newer rubric')));
  assert(nodes.some(node=>node.textContent.includes('older rubric')));
  assert.equal($('more-rubric-audit').hidden,true);
  assert.equal(rubricRequests[0],'/api/audit/rubric?application_id=42&job_id=role-a');
  assert.equal(rubricRequests[1],'/api/audit/rubric?application_id=42&job_id=role-a&before=7');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
