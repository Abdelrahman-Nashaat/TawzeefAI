const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Node {
  constructor(tag = 'div') {
    this.tag = tag; this.children = []; this.handlers = {}; this.hidden = false;
    this._value = ''; this.textContent = ''; this.selectionStart = 0; this.selectionEnd = 0;
  }
  get value() { return this._value; }
  set value(value) { this._value = this.tag === 'textarea' ? value.replace(/\r\n?/g, '\n') : value; }
  addEventListener(name, handler) { this.handlers[name] = handler; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this[name] = value; }
  reset() {}
}

const ids = new Map();
const document = {getElementById(id) { if (!ids.has(id)) ids.set(id, new Node()); return ids.get(id); },
  createElement(tag) { return new Node(tag); }};
const calls = [];
const response = (data, status = 200) => ({status, ok: status >= 200 && status < 300, json: async () => data});
const fetch = async (path, options = {}) => {
  calls.push([path, options]);
  if (path === '/api/auth/me') return response({}, 401);
  if (path === '/api/applications/12/resume/mask' && !options.method) {
    return response({source: '😀\r\nPython Smith', source_sha256: 'a'.repeat(64), source_revision: 0,
      revision: 0, status: 'unreviewed', spans: [], offset_unit: 'unicode_code_points', notice: 'Review all identifiers.'});
  }
  if (path === '/api/applications/12/resume/mask' && options.method === 'PUT') {
    return response({status: 'reviewed', source_revision: 0, mask_revision: 1});
  }
  if (path === '/api/applications/12/resume/mask/prior-scores') return response({entries: [], notice: 'Historical scores.'});
  throw new Error(`Unexpected request ${path}`);
};
const context = vm.createContext({document, fetch, URLSearchParams, console, Date, Error, Promise, setTimeout,
  window: {confirm: () => true}});
vm.runInContext(fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'), context);
const all = (node) => [node, ...node.children.flatMap(all)];
const tick = () => new Promise((resolve) => setImmediate(resolve));

async function run() {
  await tick();
  vm.runInContext('user = {role: "hr"}; refresh = async () => {}', context);
  const container = new Node(); context.container = container;
  await vm.runInContext('showResumeMask({id: 12}, container)', context);
  const nodes = all(container), source = nodes.find((node) => node.tag === 'textarea');
  assert.equal(source.readOnly, true);
  source.selectionStart = 3; source.selectionEnd = 15;
  nodes.find((node) => node.textContent === 'Mask selected text').handlers.click();
  await tick(); await tick();
  assert(all(container).some((node) => node.textContent === 'Python Smith'));
  const save = all(container).find((node) => node.textContent === 'Save reviewed mask');
  save.handlers.click();
  await tick(); await tick();
  const put = calls.find(([path, options]) => path.endsWith('/resume/mask') && options.method === 'PUT');
  assert.deepEqual(JSON.parse(put[1].body), {source_sha256: 'a'.repeat(64), expected_source_revision: 0,
    expected_revision: 0, spans: [{start: 3, end: 15}]});
  assert.equal(ids.get('message').textContent.includes('not anonymization'), true);
}

run().catch((error) => { console.error(error); process.exitCode = 1; });
