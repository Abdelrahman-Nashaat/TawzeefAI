// Run with Node: the candidate form sends explicit OCR choices only for PDFs.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

class Node {
  constructor() {
    this.children = [];
    this.hidden = false;
    this.value = '';
    this.textContent = '';
    this.listeners = {};
    this.files = [];
    this.checked = false;
    this.disabled = false;
    this.dataset = {};
  }
  addEventListener(name, listener) { this.listeners[name] = listener; }
  replaceChildren(...nodes) { this.children = nodes; }
  append(...nodes) { this.children.push(...nodes); }
  reset() { this.resetCalled = true; }
  get options() { return this.children; }
}

const nodes = new Map();
const document = {
  getElementById(id) {
    if (!nodes.has(id)) nodes.set(id, new Node());
    return nodes.get(id);
  },
  createElement() { return new Node(); },
  addEventListener() {},
};
const response = (data, status = 200) => ({
  status, ok: status >= 200 && status < 300, json: async () => data,
});
const calls = [];
const fetch = async (path, options = {}) => {
  calls.push({path, options});
  if (path === '/api/auth/me') return response({}, 401);
  if (path === '/api/admin/access') return response({is_admin: false});
  if (path === '/api/jobs') return response([{id: 'job-python', title: 'Synthetic Python role'}]);
  if (path === '/api/applications' && options.method !== 'POST') return response([]);
  if (path.startsWith('/api/applications?') && options.method === 'POST') {
    return response({extraction: {ocr_pages: [1]}}, 201);
  }
  if (path === '/api/interviews') return response([]);
  if (path.includes('interview-cancellations')) return response({items: [], next_before: null});
  throw Error('Unexpected request ' + path);
};
const window = {TawzeefAI18n: {translate: (value) => value}};
const context = vm.createContext({document, fetch, URLSearchParams, console, Date, Error, Promise, setTimeout, window});
vm.runInContext(
  fs.readFileSync(require('node:path').join(__dirname, '../../frontend/postgres-demo/app.js'), 'utf8'),
  context,
);
const tick = () => new Promise((resolve) => setImmediate(resolve));

async function submit(file, useOcr) {
  nodes.get('resume').files = [file];
  nodes.get('resume').listeners.change();
  nodes.get('resume-ocr').checked = useOcr;
  nodes.get('resume-ocr').listeners.change();
  nodes.get('resume-ocr-language').value = 'eng+ara';
  nodes.get('job').value = 'job-python';
  nodes.get('upload-form').listeners.submit({
    preventDefault() {},
    submitter: {disabled: false},
  });
  await tick();
  await tick();
  return calls.filter((call) => call.path.startsWith('/api/applications?')).at(-1);
}

async function run() {
  await tick();
  await vm.runInContext('openWorkspace({role:"candidate",display_name:"Synthetic Candidate"})', context);

  const pdf = {name: 'scanned-resume.pdf'};
  const pdfCall = await submit(pdf, true);
  assert.equal(nodes.get('resume-ocr').disabled, false);
  assert.equal(nodes.get('resume-ocr-language').disabled, false);
  assert.equal(pdfCall.options.method, 'POST');
  assert.equal(pdfCall.options.body, pdf);
  const pdfParams = new URLSearchParams(pdfCall.path.split('?')[1]);
  assert.equal(pdfParams.get('ocr'), 'true');
  assert.equal(pdfParams.get('ocr_language'), 'eng+ara');
  assert.match(nodes.get('message').textContent, /OCR text is approximate/);

  const docx = {name: 'resume.docx'};
  const docxCall = await submit(docx, false);
  assert.equal(nodes.get('resume-ocr').disabled, true);
  assert.equal(nodes.get('resume-ocr').checked, false);
  assert.equal(nodes.get('resume-ocr-language').disabled, true);
  const docxParams = new URLSearchParams(docxCall.path.split('?')[1]);
  assert.equal(docxParams.has('ocr'), false);
  assert.equal(docxParams.has('ocr_language'), false);
}

run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
