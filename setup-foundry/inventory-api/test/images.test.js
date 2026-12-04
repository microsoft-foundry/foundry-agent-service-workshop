import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { Inventory, imageUriPattern } from '../src/inventory.js';
import { createApi } from '../src/http.js';

const root = new URL('../', import.meta.url);
const catalog = JSON.parse(await readFile(new URL('data/catalog.json', root), 'utf8'));
const spec = JSON.parse(await readFile(new URL('openapi.json', root), 'utf8'));
const apiKey = 'synthetic-image-test-key';

test('all 50 seeded SKUs reference existing PNG illustrations', async () => {
  assert.equal(catalog.products.length, 50);
  const uris = new Set(catalog.products.flatMap((p) => p.imageUris));
  assert.equal(uris.size, 9);
  for (const p of catalog.products) assert.equal(p.imageUris.length, 1);
  for (const uri of uris) {
    assert.match(uri, new RegExp(imageUriPattern));
    const image = await readFile(new URL(`data${uri}`, root));
    assert.deepEqual([...image.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10]);
    assert.equal(image.readUInt32BE(16), 640);
    assert.equal(image.readUInt32BE(20), 480);
  }
});

test('optional images preserve old catalogs; list/detail arrays are defensive copies', () => {
  const legacy = structuredClone(catalog);
  delete legacy.products[0].imageUris;
  const inventory = new Inventory(legacy);
  assert.deepEqual(inventory.product(legacy.products[0].sku).imageUris, []);
  const sku = catalog.products[1].sku;
  const detail = inventory.product(sku);
  assert.deepEqual(detail.imageUris, ['/images/footwear.png']);
  detail.imageUris.push('/images/changed.png');
  const page = inventory.find(new URLSearchParams({ query: sku }));
  assert.deepEqual(page.items[0].imageUris, ['/images/footwear.png']);
  page.items[0].imageUris.length = 0;
  assert.equal(inventory.product(sku).imageUris.length, 1);
});

test('catalog rejects malformed, unsafe, duplicate, or excessive image paths', () => {
  for (const value of [null, 'image.png', ['/images/../src/server.js'], ['/images/%2e%2e.png'],
    ['https://example.com/image.png'], ['/images/a.svg'], ['/images/a.png?x=1'],
    ['/images/a.png', '/images/a.png'], [12], Array.from({ length: 9 }, (_, i) => `/images/image${i}.png`)]) {
    const c = structuredClone(catalog);
    c.products[0].imageUris = value;
    assert.throws(() => new Inventory(c), /Invalid imageUris/);
  }
  for (const value of [[], ['/images/a.jpg', '/images/b.jpeg', '/images/c.png']]) {
    const c = structuredClone(catalog); c.products[0].imageUris = value;
    assert.doesNotThrow(() => new Inventory(c));
  }
});

test('configured public origin applies to list/detail, ignores untrusted headers, and preserves catalog', async () => {
  const inventory = new Inventory(catalog);
  const server = createApi({ inventory, apiKey, spec, publicBaseUrl: 'https://store.example.com/' });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const headers = { 'X-API-Key': apiKey, Host: 'attacker.example', 'X-Forwarded-Host': 'attacker.example', 'X-Forwarded-Proto': 'http' };
    const detail = await (await fetch(`${base}/products/BOOT-SUMMIT-BRN-09`, { headers })).json();
    assert.deepEqual(detail.imageUris, ['https://store.example.com/images/footwear.png']);
    const page = await (await fetch(`${base}/products?query=BOOT-SUMMIT-BRN-09`, { headers })).json();
    assert.deepEqual(page.items[0].imageUris, detail.imageUris);
    assert.deepEqual(inventory.product('BOOT-SUMMIT-BRN-09').imageUris, ['/images/footwear.png']);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    server.closeAllConnections();
  }
});

test('invalid public origins fail before serving requests', () => {
  const inventory = new Inventory(catalog);
  for (const publicBaseUrl of ['', '/relative', 'ftp://example.com', 'https://user:pass@example.com',
    'https://example.com/path', 'https://example.com?x=1', 'https://example.com/#fragment']) {
    assert.throws(() => createApi({ inventory, apiKey, spec, publicBaseUrl }), /PUBLIC_BASE_URL/);
  }
});

test('public static images return correct bytes and cache headers; API remains protected', async () => {
  const inventory = new Inventory(catalog);
  const server = createApi({ inventory, apiKey, spec });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const productResponse = await fetch(`${base}/products/BOOT-SUMMIT-BRN-09`, { headers: { 'X-API-Key': apiKey } });
    assert.equal(productResponse.status, 200);
    const product = await productResponse.json();
    assert.equal(product.imageUris[0], `${base}/images/footwear.png`);
    const directImage = await fetch(product.imageUris[0]);
    assert.equal(directImage.status, 200);
    await directImage.arrayBuffer();
    for (const uri of new Set(catalog.products.flatMap((p) => p.imageUris))) {
      const response = await fetch(new URL(uri, base));
      assert.equal(response.status, 200);
      assert.equal(response.headers.get('content-type'), 'image/png');
      assert.equal(response.headers.get('cache-control'), 'public, max-age=3600');
      assert.equal(response.headers.get('x-content-type-options'), 'nosniff');
      const bytes = Buffer.from(await response.arrayBuffer());
      assert.deepEqual(bytes, await readFile(new URL(`data${uri}`, root)));
      assert.equal(Number(response.headers.get('content-length')), bytes.length);
    }
    for (const uri of ['/images/missing.png', '/images/missing.jpg', '/images/no.svg', '/images/',
      '/images/%2e%2e%2fsrc%2fserver.js', '/images/sub/footwear.png', '/images/footwear.png?x=1']) {
      const response = await fetch(`${base}${uri}`);
      assert.equal(response.status, 404, uri);
      assert.equal((await response.json()).error.code, 'IMAGE_NOT_FOUND');
    }
    const denied = await fetch(`${base}/images/footwear.png`, { method: 'POST' });
    assert.equal(denied.status, 404);
    await denied.json();
    const protectedResponse = await fetch(`${base}/products`);
    assert.equal(protectedResponse.status, 401);
    await protectedResponse.json();
    assert.equal(spec.openapi, '3.0.3');
    assert.equal(Object.keys(spec.paths).length, 3);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    server.closeAllConnections();
  }
});
