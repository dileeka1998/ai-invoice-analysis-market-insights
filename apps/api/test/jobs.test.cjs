require('reflect-metadata');
const assert = require('node:assert/strict');
const { randomBytes, randomUUID } = require('node:crypto');
const { createServer } = require('node:http');
const { after, before, test } = require('node:test');
const { createApplication } = require('../dist/app.js');
const { toPublicJob } = require('../dist/jobs/mappers/job.mapper.js');
const { MemoryJobsRepository } = require('../dist/jobs/repositories/memory-jobs.repository.js');

const workspace = process.env.APP01_TEST_URL && new URL(process.env.APP01_TEST_URL);
if (workspace && (workspace.protocol !== 'http:' || workspace.hostname !== '127.0.0.1')) {
  throw new Error('Run the upload tests against a local workspace.');
}
const origin = workspace?.origin ?? 'http://127.0.0.1:5173';
const pdf = Buffer.from('%PDF-1.7\n%%EOF\n');
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jF1sAAAAASUVORK5CYII=', 'base64');
const jpeg = Buffer.from([255, 216, 255, 224, 0, 16, 74, 70, 73, 70, 0, 255, 217]);
let app, base, provider, sent, layout;

before(async () => {
  if (workspace) {
    base = workspace.origin;
    return;
  }
  provider = createServer(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    sent = JSON.parse(Buffer.concat(chunks).toString());
    response.setHeader('Content-Type', 'application/json');
    response.end(JSON.stringify({ choices: [{ message: { content: layout } }] }));
  });
  await new Promise(resolve => provider.listen(0, '127.0.0.1', resolve));
  process.env.OPENUI_API_BASE_URL = `http://127.0.0.1:${provider.address().port}/v1`;
  process.env.OPENUI_MODEL = 'test-model';
  app = await createApplication({
    host: '127.0.0.1', port: 0, publicOrigin: origin,
    sessionSecret: randomBytes(32).toString('hex'), demo: true,
  }, true);
  await app.listen(0, '127.0.0.1');
  base = await app.getUrl();
});

after(async () => {
  if (app) await app.close();
  if (provider) await new Promise(resolve => provider.close(resolve));
});

async function signIn(name) {
  const response = await fetch(`${base}/api/session`, {
    method: 'POST', headers: { Origin: origin, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email: `${name.toLowerCase()}@example.test`, password: `Invoice-${name}-2026!`,
    }),
  });
  assert.equal(response.status, 200);
  return response.headers.get('set-cookie').split(';')[0];
}

function upload(cookie, data, key = randomUUID(), { filename = 'invoice.pdf', source = origin, headers = {} } = {}) {
  const body = new FormData();
  body.append('file', new Blob([data], { type: 'application/pdf' }), filename);
  return fetch(`${base}/api/upload-jobs`, {
    method: 'POST', headers: { Cookie: cookie, Origin: source, 'Idempotency-Key': key, ...headers }, body,
  });
}

function view(cookie, suffix = '') {
  return fetch(`${base}/api/upload-jobs${suffix}`, { headers: { Cookie: cookie } });
}

test('only accepts configured methods and binds comparison options to retry keys', { skip: Boolean(workspace) }, async t => {
  const prior = { ...process.env };
  t.after(() => {
    for (const key of ['EXTRACTION_PIPELINE', 'LAYOUTLMV3_CHECKPOINT']) {
      if (prior[key] === undefined) delete process.env[key];
      else process.env[key] = prior[key];
    }
  });
  const alice = await signIn('Alice');
  const key = randomUUID();
  const send = (name, compare = 'false') => upload(alice, pdf, key, {
    headers: { 'X-Extraction-Pipeline': name, 'X-Compare-Methods': compare },
  });
  process.env.EXTRACTION_PIPELINE = 'ocr-rules';
  assert.equal((await view('', '/pipelines')).status, 401);
  assert.equal((await send('ensemble')).status, 400);
  assert.equal((await send('ensemble-plus')).status, 400);
  assert.equal((await send('ocr-rules', 'true')).status, 400);
  process.env.EXTRACTION_PIPELINE = 'ensemble';
  delete process.env.LAYOUTLMV3_CHECKPOINT;
  assert.equal((await send('layoutlmv3')).status, 400);
  assert.equal((await send('ensemble-plus', 'true')).status, 400);
  const enhanced = await upload(alice, pdf, randomUUID(), { headers: { 'X-Extraction-Pipeline': 'ensemble-plus' } });
  assert.equal(enhanced.status, 201);
  assert.equal((await enhanced.json()).pipeline, 'ensemble-plus');
  process.env.LAYOUTLMV3_CHECKPOINT = 'test.safetensors';
  assert.deepEqual(await (await view(alice, '/pipelines')).json(), {
    pipelines: ['ocr-rules', 'layoutlmv3', 'ensemble', 'ensemble-plus'], defaultPipeline: 'ensemble', canCompare: true,
  });
  assert.equal((await send('unknown')).status, 400);
  assert.equal((await send('ensemble', 'yes')).status, 400);
  const created = await send('ensemble', 'true');
  assert.equal(created.status, 201);
  const job = await created.json();
  assert.equal(job.pipeline, 'ensemble');
  assert.equal(job.compareMethods, true);
  assert.equal((await send('ensemble', 'true')).status, 200);
  assert.equal((await send('ensemble-plus', 'true')).status, 409);
  assert.equal((await send('layoutlmv3', 'true')).status, 409);
  assert.equal((await send('ensemble')).status, 409);
});

test('deletes an owner upload and rejects foreign users and origins', { skip: Boolean(workspace) }, async () => {
  const alice = await signIn('Alice');
  const bob = await signIn('Bob');
  const { id } = await (await upload(alice, pdf)).json();
  const remove = (cookie, source = origin) => fetch(`${base}/api/upload-jobs/${id}`,
    { method: 'DELETE', headers: { Cookie: cookie, Origin: source } });
  assert.equal((await remove(bob)).status, 404);
  assert.equal((await remove(alice, 'http://127.0.0.1:5550')).status, 403);
  assert.equal((await remove(alice)).status, 204);
  assert.equal((await view(alice, `/${id}`)).status, 404);
  assert.equal((await remove(alice)).status, 404);
});

function brief(cookie, id) {
  return fetch(`${base}/api/upload-jobs/${id}/brief`, { method: 'POST', headers: { Cookie: cookie, Origin: origin } });
}

test('validates bytes, rejects unsupported or oversize files, and isolates owners', async () => {
  const alice = await signIn('Alice');
  const bob = await signIn('Bob');
  assert.equal((await view('')).status, 401);
  assert.equal((await upload('', pdf)).status, 401);
  for (const [bytes, filename, media] of [
    [pdf, 'invoice.pdf', 'application/pdf'], [png, 'බිල්පත.png', 'image/png'], [jpeg, 'photo.jpg', 'image/jpeg'],
  ]) {
    const created = await upload(alice, bytes, randomUUID(), { filename });
    assert.equal(created.status, 201);
    const job = await created.json();
    assert.equal(job.mediaType, media);
    assert.equal(job.status, 'queued');
    assert.equal(job.filename, filename);
    assert.equal(job.byteLength, bytes.length);
    for (const key of ['ownerId', 'content', 'idempotencyKey', 'sha256']) assert.equal(key in job, false);
    assert.equal((await view(alice, `/${job.id}`)).status, 200);
    assert.equal((await view(bob, `/${job.id}`)).status, 404);
    assert.equal((await view('', `/${job.id}/extraction`)).status, 401);
    assert.equal((await view(bob, `/${job.id}/extraction`)).status, 404);
    if (!workspace) assert.equal((await view(alice, `/${job.id}/extraction`)).status, 404);
    assert.equal((await brief(bob, job.id)).status, 404);
    assert.equal((await (await view(bob)).json()).some(item => item.id === job.id), false);
  }
  assert.equal((await upload(alice, Buffer.from('fake invoice'))).status, 415);
  assert.equal((await upload(alice, png)).status, 415);
  assert.equal((await upload(alice, Buffer.alloc(0))).status, 400);
  assert.equal((await upload(alice, Buffer.alloc(10 * 1024 * 1024 + 2))).status, 413);
  assert.equal((await upload(alice, pdf, 'invalid')).status, 400);
  assert.equal((await upload(alice, pdf, randomUUID(), { source: 'http://127.0.0.1:5999' })).status, 403);
});

test('concurrent upload retries are idempotent for the same owner and payload', async () => {
  const alice = await signIn('Alice');
  const bob = await signIn('Bob');
  const key = randomUUID();
  const results = await Promise.all([upload(alice, pdf, key), upload(alice, pdf, key)]);
  assert.deepEqual(results.map(response => response.status).sort(), [200, 201]);
  const [first, second] = await Promise.all(results.map(response => response.json()));
  assert.deepEqual(first, second);
  assert.equal((await upload(alice, png, key, { filename: 'scan.png' })).status, 409);
  assert.equal((await upload(alice, pdf, key, { filename: 'other.pdf' })).status, 409);
  const otherOwner = await upload(bob, pdf, key);
  assert.equal(otherOwner.status, 201);
  assert.notEqual((await otherOwner.json()).id, first.id);
});

test('OpenUI brief generation accepts only supported layouts and sends only status', { skip: Boolean(workspace) }, async () => {
  const alice = await signIn('Alice');
  const uploadResult = await upload(alice, pdf, randomUUID(), { filename: 'private-name.pdf' });
  const job = await uploadResult.json();
  layout = 'root = JobBrief([JobState(), JobFile(), JobNext()])';
  const generated = await brief(alice, job.id);
  assert.equal(generated.status, 200);
  assert.deepEqual(await generated.json(), { response: layout, source: 'model' });
  assert.equal(sent.messages[1].content, 'Job status: queued');
  assert.equal(JSON.stringify(sent).includes('private-name.pdf'), false);
  layout = 'root = UnknownComponent()';
  const fallback = await brief(alice, job.id);
  assert.deepEqual(await fallback.json(), {
    response: 'root = JobBrief([JobState(), JobNext(), JobFile()])', source: 'local',
  });
});

test('filters before paging past 50 uploads and keeps literal searches private', { skip: Boolean(workspace) }, async () => {
  const alice = await signIn('Alice');
  const bob = await signIn('Bob');
  const search = encodeURIComponent('batch_%');
  const filename = 'BATCH_% test.pdf';
  for (let i = 0; i < 52; i++) {
    assert.equal((await upload(alice, pdf, randomUUID(), { filename })).status, 201);
  }
  await upload(alice, pdf, randomUUID(), { filename: 'batchOther.pdf' });
  const path = `/page?search=${search}&pageSize=25&status=queued`;
  const pages = await Promise.all([1, 2, 3].map(async page => (await view(alice, path + '&page=' + page)).json()));
  assert.deepEqual(pages.map(page => page.items.length), [25, 25, 2]);
  assert.equal(new Set(pages.flatMap(page => page.items.map(job => job.id))).size, 52);
  assert.ok(pages.every(page => page.total === 52 && page.hasActive));
  assert.equal((await (await view(alice)).json()).length, 50);
  assert.deepEqual(await (await view(bob, path)).json(), { items: [], total: 0, hasActive: false });
  assert.equal((await view('', path)).status, 401);
  assert.deepEqual(await (await view(alice, `/page?search=${search}&status=completed`)).json(),
    { items: [], total: 0, hasActive: true });
  assert.deepEqual(await (await view(alice, `/page?search=${search}&reviewStatus=extracted`)).json(),
    { items: [], total: 0, hasActive: true });
  for (const bad of ['page=0', 'page=-2', 'page=abc', 'pageSize=500', 'status=unknown', 'pipeline=invalid', 'reviewStatus=completed',
    'search=' + 'x'.repeat(201)]) {
    assert.equal((await view(alice, '/page?' + bad)).status, 400, bad);
  }
});

test('review filters apply to completed jobs before paging and preserve owner and pipeline scope', async () => {
  const repo = new MemoryJobsRepository();
  const now = new Date();
  for (let id = 0; id < 12; id++) {
    await repo.saveOnce({ id: String(id), ownerId: id === 11 ? 'other' : 'user', idempotencyKey: String(id),
      createdAt: new Date(now.getTime() + id), status: id === 10 ? 'queued' : 'completed',
      pipeline: id === 9 ? 'ensemble' : 'ocr-rules',
      reviewStatus: id === 7 ? 'corrected' : id === 8 || id === 10 ? undefined : 'verified' });
  }
  const list = (reviewStatus, options = {}) => repo.listForOwner('user',
    { page: 1, pageSize: 5, pipeline: 'ocr-rules', reviewStatus, ...options }, now);
  const second = await list('verified', { page: 2 });
  assert.equal(second.total, 7);
  assert.deepEqual(second.items.map(job => job.id), ['1', '0']);
  assert.equal((await list('corrected')).items[0].id, '7');
  const awaiting = await list('extracted');
  assert.deepEqual(awaiting.items.map(job => job.id), ['8']);
  assert.equal(awaiting.items[0].reviewStatus, 'extracted');
  assert.equal((await list(undefined)).items[0].reviewStatus, null);
  assert.equal((await list('verified', { status: 'queued' })).total, 0);
  assert.equal(awaiting.hasActive, true);
});

test('processing and timed out pages use the same boundary as public status', async () => {
  const now = new Date('2026-12-16T00:00:00Z');
  const repo = new MemoryJobsRepository();
  for (const [id, ms, pipeline] of [['a', -1, 'ensemble'], ['b', 0, 'ensemble-plus'], ['c', 1, 'ensemble-plus']]) {
    await repo.saveOnce({ id, ownerId: 'user', idempotencyKey: id, status: 'processing', pipeline,
      createdAt: now, processingDeadlineAt: new Date(now.getTime() + ms) });
  }
  const ids = async (status, pipeline) => (await repo.listForOwner('user', { page: 1, pageSize: 5, status, pipeline }, now))
    .items.map(job => job.id);
  assert.deepEqual(await ids('processing'), ['c']);
  assert.deepEqual(await ids('timed_out'), ['b', 'a']);
  assert.deepEqual(await ids('timed_out', 'ensemble-plus'), ['b']);
});

test('only processing jobs with an elapsed deadline display a timeout', () => {
  const time = new Date('2026-12-12T00:00:00Z');
  const job = { status: 'processing', createdAt: time, processingDeadlineAt: time, failureReason: null };
  assert.equal(toPublicJob(job, time).status, 'timed_out');
  assert.equal(toPublicJob({ ...job, status: 'queued' }, time).status, 'queued');
  assert.equal(toPublicJob({ ...job, status: 'completed' }, time).status, 'completed');
  assert.equal(toPublicJob({ ...job, processingDeadlineAt: new Date(time.getTime() + 1) }, time).status, 'processing');
});
