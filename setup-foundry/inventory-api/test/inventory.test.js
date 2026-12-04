import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { Inventory, validateCatalog } from '../src/inventory.js';
import { createApi } from '../src/http.js';

const root = new URL('../', import.meta.url);
const catalogFile = fileURLToPath(new URL('data/catalog.json', root));
const catalog = JSON.parse(await readFile(catalogFile, 'utf8'));
const spec = JSON.parse(await readFile(new URL('openapi.json', root), 'utf8'));
const catalogSchema = JSON.parse(await readFile(new URL('data/catalog.schema.json', root), 'utf8'));
const boot = 'BOOT-SUMMIT-BRN-09';
const bottle = 'BOTTLE-STEEL750';
const apiKey = 'demo-test-key-not-for-production';
const fresh = (options) => new Inventory(structuredClone(catalog), options);
const errorCode = (code) => (error) => error.code === code;

function validate(value, schema, document = spec) {
  if (schema.$ref) {
    return validate(value, schema.$ref.slice(2).split('/').reduce((o, k) => o[k], document), document);
  }
  if (value === null && schema.nullable === true && typeof schema.type === 'string') return;
  if (schema.anyOf || schema.oneOf) {
    const matches = (schema.anyOf ?? schema.oneOf).filter((alternative) => {
      try { validate(value, alternative, document); return true; } catch { return false; }
    });
    assert.ok(schema.oneOf ? matches.length === 1 : matches.length >= 1);
  }
  if (schema.const !== undefined) assert.deepEqual(value, schema.const);
  if (schema.enum) assert.ok(schema.enum.includes(value));
  const type = value === null ? 'null' : Array.isArray(value) ? 'array' : Number.isInteger(value) ? 'integer' : typeof value;
  if (schema.type) assert.ok([schema.type].flat().includes(type), `Expected ${schema.type}, got ${type}`);
  if (typeof value === 'number') {
    if (schema.minimum !== undefined) assert.ok(value >= schema.minimum);
    if (schema.maximum !== undefined) assert.ok(value <= schema.maximum);
  }
  if (typeof value === 'string') {
    if (schema.pattern) assert.match(value, new RegExp(schema.pattern));
    if (schema.minLength !== undefined) assert.ok(value.length >= schema.minLength);
    if (schema.maxLength !== undefined) assert.ok(value.length <= schema.maxLength);
    if (schema.format === 'date-time') assert.ok(Number.isFinite(Date.parse(value)));
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined) assert.ok(value.length >= schema.minItems);
    if (schema.maxItems !== undefined) assert.ok(value.length <= schema.maxItems);
    if (schema.items) value.forEach((v) => validate(v, schema.items, document));
  } else if (value && typeof value === 'object') {
    for (const key of schema.required ?? []) assert.ok(Object.hasOwn(value, key), `Missing ${key}`);
    for (const [key, v] of Object.entries(value)) {
      if (schema.propertyNames) validate(key, schema.propertyNames, document);
      if (schema.properties?.[key]) validate(v, schema.properties[key], document);
      else if (schema.additionalProperties === false) assert.fail(`Unexpected ${key}`);
      else if (schema.additionalProperties && typeof schema.additionalProperties === 'object') validate(v, schema.additionalProperties, document);
    }
  }
}

test('seed has 50 unique SKUs across nine categories and satisfies catalog schema', () => {
  validateCatalog(catalog);
  validate(catalog, catalogSchema, catalogSchema);
  assert.equal(catalog.products.length, 50);
  assert.equal(new Set(catalog.products.map((p) => p.sku)).size, 50);
  assert.equal(new Set(catalog.products.map((p) => p.category)).size, 9);
});

test('catalog rejects duplicate SKUs and invalid inventory, price, and promotion', () => {
  for (const change of [
    (c) => c.products.push(c.products[0]),
    (c) => { c.products[0].inventory.onHand = -1; },
    (c) => { c.products[0].inventory.safetyStock = 1000; },
    (c) => { c.products[0].price.current = 'NaN'; },
    (c) => { c.products[0].promotion.label = ''; }
  ]) {
    const c = structuredClone(catalog); change(c);
    assert.throws(() => freshCatalog(c));
  }
  function freshCatalog(c) { return new Inventory(c); }
});

test('a non-outdoor dataset works without code changes', () => {
  const cameraCatalog = structuredClone(catalog);
  cameraCatalog.catalogId = 'cameras-v1';
  cameraCatalog.products = [{ ...cameraCatalog.products[0], sku: 'CAM-4K', productId: 'CAM', name: '4K Action Camera',
    category: 'cameras', brand: 'FrameWorks', attributes: { resolution: '4K', waterproofDepth: '10m' } }];
  const inventory = new Inventory(cameraCatalog);
  assert.equal(inventory.find(new URLSearchParams({ category: 'cameras', attributes: JSON.stringify({ resolution: '4K' }) })).items[0].sku, 'CAM-4K');
});

test('keyword, brand, price, currency and generic size filtering', () => {
  const results = fresh().find(new URLSearchParams({ query: 'waterproof hiking boot', brand: 'summitpeak', attributes: '{"size":"9"}', maxPrice: '130.00', currency: 'USD', inStock: 'true' }));
  assert.equal(results.items.length, 1);
  assert.equal(results.items[0].sku, boot);
  assert.deepEqual(results.items[0].imageUris, ['/images/footwear.png']);
});

test('markdown discovery and out-of-stock filtering', () => {
  const inventory = fresh();
  const deals = inventory.find(new URLSearchParams({ overstockMarkdown: 'true', limit: '100' }));
  assert.ok(deals.items.length > 0);
  assert.ok(deals.items.every((p) => p.promotion.type === 'OVERSTOCK_MARKDOWN' && Number(p.price.current) < Number(p.price.original)));
  assert.equal(inventory.find(new URLSearchParams({ inStock: 'false' })).items[0].sku, 'BOOT-RIDGE-GRY-11');
  assert.equal(inventory.product('TENT-TREK2').inventory.availableQuantity, 38);
});

test('pagination returns every SKU once', () => {
  const inventory = fresh();
  let cursor; const seen = [];
  do {
    const page = inventory.find(new URLSearchParams({ limit: '7', ...(cursor ? { cursor } : {}) }));
    seen.push(...page.items.map((p) => p.sku)); cursor = page.nextCursor;
  } while (cursor);
  assert.equal(seen.length, 50);
  assert.equal(new Set(seen).size, 50);
  assert.deepEqual(seen, [...seen].sort());
});

test('product and page omit nullable fields instead of returning null', () => {
  const inventory = fresh();
  const noPromotion = catalog.products.find((product) => product.promotion === null);
  assert.ok(noPromotion);
  assert.ok(!Object.hasOwn(inventory.product(noPromotion.sku), 'promotion'));

  const lastPage = inventory.find(new URLSearchParams({ query: 'BOOT-SUMMIT-BRN-09' }));
  assert.ok(!Object.hasOwn(lastPage, 'nextCursor'));
  const firstPage = inventory.find(new URLSearchParams({ limit: '1' }));
  assert.equal(firstPage.nextCursor, firstPage.items[0].sku);
});

test('malformed and repeated query parameters are rejected', () => {
  for (const query of ['inStock=yes', 'limit=0', 'limit=01', 'brand=a&brand=b', 'bogus=x', 'maxPrice=10.00',
    'attributes=null', 'attributes=%7B%22size%22:9%7D', 'attributes=oops', 'cursor=unknown', 'currency=usd']) {
    assert.throws(() => fresh().find(new URLSearchParams(query)), errorCode('INVALID_QUERY'));
  }
});

test('optional product and pagination fields are omitted when absent', () => {
  const schemas = spec.components.schemas;
  assert.ok(!schemas.Product.required.includes('promotion'));
  assert.ok(!schemas.ProductPage.required.includes('nextCursor'));
  assert.ok(!Object.hasOwn(schemas.Product.properties.promotion, 'nullable'));
  assert.ok(!Object.hasOwn(schemas.ProductPage.properties.nextCursor, 'nullable'));
  assert.throws(() => validate(null, schemas.Product.properties.promotion));
  assert.throws(() => validate(null, schemas.ProductPage.properties.nextCursor));
  validate({ type: 'OVERSTOCK_MARKDOWN', label: 'Seasonal clearance' }, schemas.Product.properties.promotion);
  assert.throws(() => validate(null, schemas.Identifier));
  assert.throws(() => validate({}, schemas.Product.properties.promotion));
  const visit = (node) => {
    if (!node || typeof node !== 'object') return;
    if (!Array.isArray(node)) {
      assert.ok(!Object.hasOwn(node, 'const'));
      assert.ok(!Object.hasOwn(node, 'propertyNames'));
      assert.ok(!Array.isArray(node.type));
      assert.notEqual(node.type, 'null');
      assert.ok(!Array.isArray(node.examples));
      if (node.$ref) assert.deepEqual(Object.keys(node), ['$ref']);
    }
    Object.values(node).forEach(visit);
  };
  visit(spec);
});

test('OpenAPI exposes only product reads and specification discovery', () => {
  assert.equal(spec.openapi, '3.0.3');
  const operations = Object.values(spec.paths).flatMap((path) => Object.values(path));
  assert.deepEqual(Object.keys(spec.paths).sort(), ['/openapi.json', '/products', '/products/{sku}']);
  for (const path of Object.values(spec.paths)) assert.deepEqual(Object.keys(path), ['get']);
  assert.equal(new Set(operations.map((op) => op.operationId)).size, 3);
  for (const op of operations) {
    for (const response of Object.values(op.responses)) assert.ok(response.content['application/json'].schema);
    if (op.requestBody) assert.ok(op.requestBody.content['application/json'].schema);
  }
  const example = spec.paths['/products/{sku}'].get.responses[200].content['application/json'].example;
  validate(example, spec.components.schemas.Product);
  validate(spec, spec.components.schemas.OpenApiDocument);
});

test('HTTP integration preserves reads and rejects inventory writes even with a valid key', async () => {
  const inventory = fresh();
  const server = createApi({ inventory, apiKey, spec });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  const call = async (path, method = 'GET', body, extra = {}) => {
    const response = await fetch(`${base}${path}`, { method, headers: { 'X-API-Key': apiKey, 'X-Cart-Id': 'cart1', 'Idempotency-Key': 'key1', ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...extra }, ...(body !== undefined ? { body: JSON.stringify(body) } : {}) });
    return { status: response.status, body: await response.json() };
  };
  try {
    assert.equal((await call('/openapi.json', 'GET', undefined, { 'X-API-Key': '' })).body.openapi, '3.0.3');
    const unauthorized = await call('/products', 'GET', undefined, { 'X-API-Key': 'wrong' });
    assert.equal(unauthorized.status, 401); validate(unauthorized.body, spec.components.schemas.Error);
    const noPromotion = catalog.products.find((product) => product.promotion === null);
    const search = await call(`/products?query=${noPromotion.sku}`);
    assert.equal(search.status, 200); validate(search.body, spec.components.schemas.ProductPage);
    assert.ok(!Object.hasOwn(search.body, 'nextCursor'));
    assert.ok(!Object.hasOwn(search.body.items[0], 'promotion'));
    const detail = await call(`/products/${bottle}`);
    assert.equal(detail.status, 200); validate(detail.body, spec.components.schemas.Product);
    const before = [...inventory.products.values()].map((p) => structuredClone(p));
    for (const [path, method, body] of [
      ['/holds', 'POST', { sku: bottle, quantity: 1 }],
      ['/holds/example', 'PATCH', { action: 'release' }],
      ['/holds/example', 'PATCH', { action: 'commit', orderReference: 'ORDER1' }],
      ['/products', 'POST', { sku: boot, quantity: 1 }],
      [`/products/${boot}`, 'PUT', { inventory: { onHand: 0 } }],
      [`/products/${boot}`, 'PATCH', { inventory: { onHand: 0 } }],
      [`/products/${boot}`, 'DELETE', undefined]
    ]) {
      const result = await call(path, method, body);
      assert.equal(result.status, 404);
      assert.equal(result.body.error.code, 'NOT_FOUND');
      validate(result.body, spec.components.schemas.Error);
    }
    assert.deepEqual([...inventory.products.values()], before);
    assert.equal((await call(`/products/${bottle}`)).body.inventory.availableQuantity, 1);
    assert.equal((await call('/products/missing')).status, 404);
    assert.equal((await call('/unknown')).status, 404);
    assert.equal((await call('/products?limit=0')).status, 400);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    server.closeAllConnections();
  }
});
