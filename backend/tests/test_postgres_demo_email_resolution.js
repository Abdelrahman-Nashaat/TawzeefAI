// Gmail recovery controls require an HR attestation and never auto-retry.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Node {
  constructor(tag='div'){this.tag=tag;this.children=[];this.handlers={};this.value='';this.textContent='';this.dataset={};}
  addEventListener(name,fn){this.handlers[name]=fn;}
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  reset(){}
}
const ids=new Map(), document={getElementById(id){if(!ids.has(id))ids.set(id,new Node());return ids.get(id);},createElement(tag){return new Node(tag);},addEventListener(){}};
let approve=false, state='uncertain', attemptState='uncertain';
const calls=[];
const attempt=()=>({id:31,generation:0,state:attemptState,actor_id:2,resolved_by:attemptState.startsWith('verified_')?2:null,
  created_at:'now',updated_at:'now'});
const data=()=>({id:7,interview_id:9,application_id:3,state,generation:0,recipient:'candidate@example.test',
  subject:'Interview',body:'Reviewed message',start_at:'2099-01-01T10:00:00Z',end_at:'2099-01-01T11:00:00Z',
  context_changed:false,attempts:[attempt()],last_attempt:attempt()});
const response=value=>({status:200,ok:true,json:async()=>value});
const fetch=async(path,options={})=>{
  if(path==='/api/auth/me')return {status:401,ok:false,json:async()=>({})};
  if(path==='/api/google/interviews/9/email' && (options.method||'GET')==='GET')return response(data());
  if(path==='/api/google/email-attempts/31/resolve'){
    const body=JSON.parse(options.body); calls.push(body);
    attemptState=body.outcome==='sent'?'verified_sent':'verified_not_sent';
    state=body.outcome==='sent'?'confirmed':'rejected';
    return response({id:31,delivery_id:7,state:attemptState});
  }
  if(path==='/api/google/interviews/9/email/revise')return response(data());
  return response([]);
};
const context=vm.createContext({document,fetch,window:{confirm:()=>approve},URLSearchParams,console,Date,Error,Promise,setTimeout,encodeURIComponent});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../../frontend/postgres-demo/app.js'),'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const descendants=node=>[node,...node.children.flatMap(descendants)];
const find=text=>descendants(ids.get('interviews')).find(node=>node.textContent===text);
async function click(text){const node=find(text);assert(node,`Missing ${text}`);await node.handlers.click();await tick();}
context.testInterviews=[{id:9,application_id:3,status:'scheduled',completed:false,
  start_at:'2099-01-01T10:00:00Z',end_at:'2099-01-01T11:00:00Z',interviewer:'HR'}];
async function run(){
  await tick();
  vm.runInContext('user={role:"candidate"}; renderInterviews(testInterviews)',context);
  assert(!find('Record verified sent'));
  vm.runInContext('user={role:"hr"}; renderInterviews(testInterviews)',context);
  await click('Check Gmail confirmation status');
  assert(find('Email attempts:'));
  assert(find('Check the authorized Gmail account outside this app before recording the outcome. The HR attestation is not provider proof.'));
  await click('Record verified not sent');
  assert.equal(calls.length,0);
  approve=true;
  await click('Record verified not sent');
  assert.deepEqual(calls[0],{confirmed:true,outcome:'not_sent'});
  assert(find('Email state: rejected'));
  assert(find('HR verified that the previous attempt was not sent. Review and revise the draft before trying again.'));
  assert(!find('Send reviewed Gmail confirmation'));
  state='uncertain'; attemptState='uncertain';
  await click('Check Gmail confirmation status');
  await click('Record verified sent');
  assert.deepEqual(calls[1],{confirmed:true,outcome:'sent'});
  assert(find('Email state: confirmed'));
  assert(find('HR recorded that the message was sent after checking Gmail.'));
}
run().catch(error=>{console.error(error);process.exitCode=1;});
