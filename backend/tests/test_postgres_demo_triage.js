// Node DOM/fetch harness for the HR triage panel and versioned threshold save.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Node {
  constructor(tag='div') {
    this.tag=tag; this.children=[]; this.listeners={}; this.value=''; this.textContent='';
    this.hidden=false; this.disabled=false; this.isConnected=true; this.dataset={};
    this.options=[]; this.statusOption={disabled:false};
  }
  addEventListener(name, fn) { this.listeners[name]=fn; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
  setAttribute(name, value) { this[name]=value; }
  querySelector(selector) { return selector==='option[value="application_status"]' ? this.statusOption : null; }
  reset() {}
}

const ids=new Map();
const document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id);},
  createElement(tag){return new Node(tag);},addEventListener(){}};
const response=(data,status=200)=>({status,ok:status>=200&&status<300,json:async()=>data});
let thresholdRequest;
let triageReads=0;
let provisionalReads=0;
let provisionalThresholdRequest;
const provisionalQueries=[];
const fetch=async(path,options={})=>{
  if(path==='/api/auth/me')return response({},401);
  if(path==='/api/admin/access')return response({is_admin:false});
  if(path==='/api/jobs')return response([]);
  if(path==='/api/applications'||path==='/api/interviews')return response([]);
  if(path.includes('interview-cancellations'))return response({items:[],next_before:null});
  if(path==='/api/hr/jobs')return response([{id:'job-1',title:'Synthetic role',revision:1,
    required_skills:[],preferred_skills:[],responsibilities:[]}]);
  if(path.startsWith('/api/jobs/job-1/provisional-queue')){
    provisionalReads++;
    provisionalQueries.push(path);
    const secondPage=path.endsWith('after=3');
    const applicationId=secondPage?4:3;
    return response({threshold:provisionalReads>2?50:null,version:provisionalReads>2?1:0,
      notice:'Local keyword-mention scores are provisional evidence only, not verified ability or a hiring decision. All applications require human review; none is rejected automatically.',
      items:[{application_id:applicationId,application_status:'submitted',score:60,required_mentioned:3,required_total:5,recommendation:'priority_review'}],next_after:secondPage?null:3});
  }
  if(path==='/api/jobs/job-1/provisional-threshold'&&options.method==='PUT'){
    provisionalThresholdRequest=JSON.parse(options.body); return response({threshold:provisionalThresholdRequest.threshold,version:1});
  }
  if(path==='/api/jobs/job-1/rubric/triage-threshold'&&options.method!=='PUT')return response({threshold:null,version:0});
  if(path==='/api/jobs/job-1/rubric/triage'){
    triageReads++;
    return response({threshold:triageReads>1?40:null,version:triageReads>1?1:0,
      notice:'Review priority only, based on current human judgments; not a hiring decision or verified ability. All applications require human review; no applicant is rejected automatically.',
      items:[
        {application_id:1,application_status:'submitted',assessment_status:'current',bounds:{minimum:70,maximum:90,coverage_percent:80},recommendation:'priority_review'},
        {application_id:2,application_status:'submitted',assessment_status:'not_assessed',bounds:null,recommendation:'unknown'},
      ]});
  }
  if(path==='/api/jobs/job-1/rubric/triage-threshold'&&options.method==='PUT'){
    thresholdRequest=JSON.parse(options.body); return response({threshold:thresholdRequest.threshold,version:1});
  }
  throw Error('Unexpected request '+path);
};
const context=vm.createContext({document,fetch,URLSearchParams,console,Date,Error,Promise,setTimeout,window:{}});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../../frontend/postgres-demo/app.js'),'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const descend=node=>[node,...node.children.flatMap(descend)];

async function run(){
  await tick();
  await vm.runInContext('openWorkspace({role:"hr",display_name:"HR"})',context);
  ids.get('list-hr-jobs').listeners.click(); await tick(); await tick();
  let nodes=descend(ids.get('hr-job-list'));
  const open=nodes.find(node=>node.textContent==='Review application priorities');
  assert(open,'HR should be able to open per-job triage');
  open.listeners.click(); await tick(); await tick();
  nodes=descend(ids.get('hr-job-list'));
  assert(nodes.some(node=>node.textContent==='Priority for human review'));
  assert(nodes.some(node=>node.textContent.includes('No assessment is saved')));
  const panel=nodes.find(node=>node.tag==='div'&&node.children.some(child=>child.tag==='form'));
  const form=panel.children.find(child=>child.tag==='form');
  const threshold=form.children[0].children[0]; threshold.value='40';
  form.listeners.submit({preventDefault(){}}); await tick(); await tick();
  assert.deepEqual(thresholdRequest,{threshold:40,expected_version:0});
  assert.equal(triageReads,2);

  nodes=descend(ids.get('hr-job-list'));
  const provisional=nodes.find(node=>node.textContent==='Review provisional keyword screening');
  assert(provisional,'HR should be able to open the provisional screening queue');
  provisional.listeners.click(); await tick(); await tick();
  nodes=descend(ids.get('hr-job-list'));
  assert(nodes.some(node=>node.textContent.includes('Keyword mentions: 60% (3/5 required skills)')));
  const provisionalPanel=nodes.find(node=>node.tag==='div'&&node.children.some(child=>child.tag==='h4'&&child.textContent==='Provisional keyword screening'));
  assert(provisionalPanel,'provisional panel should render for the selected job');
  const more=nodes.find(node=>node.textContent==='Load more applications');
  assert(more,'paginated queues should expose a load-more control');
  more.listeners.click(); await tick(); await tick();
  nodes=descend(ids.get('hr-job-list'));
  assert(nodes.some(node=>node.textContent==='Application #3'));
  assert(nodes.some(node=>node.textContent==='Application #4'));
  assert.equal(provisionalQueries[1],'/api/jobs/job-1/provisional-queue?after=3');
  const refreshedPanel=nodes.find(node=>node.tag==='div'&&node.children.some(child=>child.tag==='h4'&&child.textContent==='Provisional keyword screening'));
  const provisionalForm=refreshedPanel.children.find(child=>child.tag==='form');
  provisionalForm.children[0].children[0].value='50';
  provisionalForm.listeners.submit({preventDefault(){}}); await tick(); await tick();
  assert.deepEqual(provisionalThresholdRequest,{threshold:50,expected_version:0});
  assert.equal(provisionalReads,3);
}
run().catch(error=>{console.error(error);process.exitCode=1;});
