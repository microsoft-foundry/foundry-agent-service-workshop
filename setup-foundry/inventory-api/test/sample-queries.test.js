import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { Inventory } from '../src/inventory.js';
import { createApi } from '../src/http.js';

const root = new URL('../', import.meta.url);
const script = fileURLToPath(new URL('sample-queries.sh', root));
const bash = process.env.BASH_EXE ?? (process.platform === 'win32' ? 'C:\\Program Files\\Git\\bin\\bash.exe' : 'bash');
const shell = (args) => spawnSync(bash, ['--noprofile', '--norc', ...args], { encoding: 'utf8', timeout: 10000 });
const available = shell(['-c', 'shopt -s inherit_errexit']).status === 0;
const dependencies = available && shell(['-c', 'command -v curl && command -v jq']).status === 0;
const catalog = JSON.parse(await readFile(new URL('data/catalog.json', root), 'utf8'));
const spec = JSON.parse(await readFile(new URL('openapi.json', root), 'utf8'));
const key = 'synthetic-curl-samples-test-key';

test('curl sample script syntax, help and invalid arguments', { skip: !available }, () => {
  assert.equal(shell(['-n', script]).status, 0);
  const help = shell([script, '--help']);
  assert.equal(help.status, 0);
  assert.match(help.stdout, /read-only/);
  for (const args of [['--commit'], ['--unknown'], ['--base-url'], ['--base-url', 'file:catalog.json']]) {
    const result = shell([script, ...args]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /Error:/);
  }
});

test('live curl samples exercise only read operations without changing inventory', { skip: !dependencies }, async () => {
  const inventory = new Inventory(structuredClone(catalog));
  const server = createApi({ inventory, apiKey: key, spec });
  const requests = [];
  server.on('request', (request) => requests.push({ method: request.method, url: request.url }));
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  try {
    const base = `http://127.0.0.1:${server.address().port}`;
    const result = await new Promise((resolve, reject) => {
      const child = spawn(bash, ['--noprofile', '--norc', script, '--base-url', base], {
        env: { ...process.env, NO_PROXY: '127.0.0.1', no_proxy: '127.0.0.1' }, timeout: 60000
      });
      let stdout = ''; let stderr = '';
      child.stdout.on('data', (chunk) => { stdout += chunk; });
      child.stderr.on('data', (chunk) => { stderr += chunk; });
      child.on('error', reject);
      child.on('close', (code) => resolve({ code, stdout, stderr }));
      child.stdin.on('error', reject);
      child.stdin.end(`${key}\n`);
    });
    assert.equal(result.code, 0, result.stderr);
    assert.match(result.stdout, /Demo complete/);
    assert.ok(!result.stdout.includes(key));
    assert.ok(!result.stderr.includes(key));
    assert.ok(requests.some((r) => r.method === 'GET' && r.url === '/openapi.json'));
    assert.ok(requests.some((r) => r.method === 'GET' && r.url.startsWith('/products?')));
    assert.ok(requests.some((r) => r.method === 'GET' && r.url === '/products/BOOT-SUMMIT-BRN-09'));
    assert.ok(requests.every((r) => r.method === 'GET'));
    const query = requests.filter((r) => r.url.includes('attributes='));
    assert.ok(query.some((r) => new URL(r.url, base).searchParams.get('attributes') === '{"size":"9"}'));
    assert.ok(query.some((r) => new URL(r.url, base).searchParams.get('attributes') === '{"capacity":"2"}'));
    assert.deepEqual([...inventory.products.values()], catalog.products);
    assert.equal(inventory.available('BOOT-SUMMIT-BRN-09'), 12);
    assert.equal(inventory.available('TENT-TREK2'), 38);
    assert.equal(inventory.available('BOTTLE-STEEL750'), 1);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    server.closeAllConnections();
  }
});
