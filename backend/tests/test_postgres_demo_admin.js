// Run with Node: admin account controls stay separate and render user text safely.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
class Node {
  constructor() { this.children=[]; this.hidden=false; this.value=''; this.textContent=''; this.listeners={}; }
  addEventListener(name, fn) { this.listeners[name]=fn; }
  replaceChildren(...nodes) { this.children=nodes; }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(name,value) { this[name]=value; }
  reset() { this.resetCalled=true; }
}
const nodes = new Map();
const document = {getElementById(id) { if (!nodes.has(id)) nodes.set(id,new Node()); return nodes.get(id); },
  createElement() { return new Node(); }};
const response = (data,status=200) => ({status,ok:status>=200&&status<300,json:async()=>data});
const account = {id:10,username:'target',display_name:'<img src=x>',role:'employee',active:true,is_admin:false};
const calls=[];
const fetch = async (path, options={}) => {
  if (path==='/api/auth/me') return response({},401);
  if (path==='/api/admin/access') return response({is_admin:true});
  if (path==='/api/admin/users' && options.method==='POST') { calls.push(JSON.parse(options.body)); return response(account,201); }
  if (path==='/api/admin/users' && !options.method) return response([account]);
  if (path==='/api/admin/users/10' && options.method==='PATCH') { calls.push(JSON.parse(options.body)); return response({...account,active:false}); }
  if (path==='/api/admin/users/10/password') { calls.push(JSON.parse(options.body)); return response({status:'updated'}); }
  if (path==='/api/admin/audit') return response([{created_at:'2026-12-02T00:00:00Z',action:'bootstrap',target_id:8,details:{role:'employee'}}]);
  throw Error('Unexpected request '+path);
};
const context=vm.createContext({document,fetch,URLSearchParams,console,Date,Error,Promise,setTimeout,
  window:{confirm:()=>true}});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function run() {
  await tick(); await tick();
  await vm.runInContext('openWorkspace({id:8,role:"employee",display_name:"Admin"})',context);
  assert.equal(nodes.get('admin-panel').hidden,false);
  for (const id of ['admin-new-username','admin-new-display-name','admin-new-password','admin-new-role','admin-create-form']) document.getElementById(id);
  document.getElementById('admin-new-is-admin').checked=false;
  nodes.get('admin-new-username').value='target';
  nodes.get('admin-new-display-name').value='<img src=x>';
  nodes.get('admin-new-password').value='temporary-password-123';
  nodes.get('admin-new-role').value='employee';
  nodes.get('admin-create-form').listeners.submit({preventDefault(){},submitter:new Node()});
  await tick(); await tick();
  assert.deepEqual(calls[0],{username:'target',display_name:'<img src=x>',password:'temporary-password-123',role:'employee',is_admin:false});
  nodes.get('admin-load').listeners.click(); await tick(); await tick();
  const card=nodes.get('admin-users').children[0];
  assert.equal(card.children[0].textContent,'<img src=x> (target)');
  card.children[1].children[0].value='employee';
  const save=card.children[4];
  card.children[2].children[0].checked=false;
  save.listeners.click(); await tick(); await tick();
  assert.deepEqual(calls[1],{active:false});
  const passwordInput=card.children[5].children[0].children[0];
  passwordInput.value='new-password-123';
  card.children[5].listeners.submit({preventDefault(){}});
  await tick(); await tick();
  assert.equal(calls[2].password,'new-password-123');
  nodes.get('admin-audit-load').listeners.click(); await tick(); await tick();
  assert.match(nodes.get('admin-audit').children[0].textContent,/bootstrap/);
  await vm.runInContext('signedOut()',context);
  assert.equal(nodes.get('admin-panel').hidden,true);
}
run().catch(error=>{console.error(error);process.exitCode=1;});
