import { readFile } from 'node:fs/promises';

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message);
    Object.assign(this, { status, code, details });
  }
}

const fail = (message) => { throw new Error(message); };
const object = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const text = (value, max = 200) => typeof value === 'string' && value.trim().length > 0 && value.length <= max;
const count = (value) => Number.isSafeInteger(value) && value >= 0 && value <= 1_000_000;
const money = (value) => typeof value === 'string' && /^(0|[1-9]\d{0,6})\.\d{2}$/.test(value);
const keys = (value, allowed) => Object.keys(value).every((key) => allowed.includes(key));
export const identifier = (value) => typeof value === 'string' && /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/.test(value);

export const imageUriPattern = '^/images/[A-Za-z0-9][A-Za-z0-9_-]*\\.(png|jpg|jpeg)$';

// Centralized console logging covers every API route, including errors and static assets.
// Authentication and session headers are intentionally redacted.
const secretHeaders = new Set(['x-api-key', 'authorization', 'proxy-authorization', 'cookie', 'set-cookie']);
export function logApiRequest(request, requestId, url) {
  const headers = Object.fromEntries(Object.entries(request.headers).map(([name, value]) =>
    [name, secretHeaders.has(name.toLowerCase()) ? '[REDACTED]' : value]));
  console.log('[Inventory API] request', {
    requestId, method: request.method, path: url.pathname,
    queryParams: [...url.searchParams.entries()], headers
  });
}
export function logApiParams(requestId, params) {
  console.log('[Inventory API] request params', { requestId, ...params });
}
export function logApiResponse(response, status, headers, body) {
  console.log('[Inventory API] response', {
	  requestId: response.getHeader('x-request-id'), status, headers, body: JSON.stringify(body, null, 2)
  });
}

export function validateCatalog(catalog) {
  if (!object(catalog) || !keys(catalog, ['schemaVersion', 'catalogId', 'products']) || catalog.schemaVersion !== 1 || !identifier(catalog.catalogId) ||
      !Array.isArray(catalog.products) || !catalog.products.length || catalog.products.length > 10000) {
    fail('Catalog must have schemaVersion 1, catalogId, and 1–10000 products.');
  }
  const seen = new Set();
  for (const p of catalog.products) {
    if (!object(p) || !keys(p, ['sku', 'productId', 'name', 'brand', 'category', 'description', 'attributes', 'price', 'promotion', 'inventory', 'imageUris']) ||
        !identifier(p.sku) || seen.has(p.sku)) fail('Catalog contains an invalid product, unknown field, or duplicate SKU.');
    seen.add(p.sku);
    if (p.imageUris !== undefined && (!Array.isArray(p.imageUris) || p.imageUris.length > 8 ||
        new Set(p.imageUris).size !== p.imageUris.length || p.imageUris.some((uri) =>
          typeof uri !== 'string' || uri.length > 200 || !new RegExp(imageUriPattern).test(uri)))) {
      fail(`Invalid imageUris: ${p.sku}. Use up to eight unique /images/name.png, .jpg, or .jpeg paths.`);
    }
    if (!identifier(p.productId) || !text(p.name) || !text(p.brand) || !text(p.category) || !text(p.description, 2000)) {
      fail(`Invalid product identity: ${p.sku}`);
    }
    if (!object(p.attributes) || Object.entries(p.attributes).some(([k, v]) =>
      !/^[a-z][a-zA-Z0-9]{0,39}$/.test(k) || !text(v, 200))) fail(`Invalid attributes: ${p.sku}`);
    if (!object(p.price) || !keys(p.price, ['currency', 'original', 'current']) || typeof p.price.currency !== 'string' ||
        !/^[A-Z]{3}$/.test(p.price.currency) || !money(p.price.original) ||
        !money(p.price.current) || Number(p.price.current) > Number(p.price.original)) fail(`Invalid prices: ${p.sku}`);
    if (p.promotion !== null && (!object(p.promotion) || !keys(p.promotion, ['type', 'label']) || !['OVERSTOCK_MARKDOWN', 'SALE'].includes(p.promotion.type) ||
        !text(p.promotion.label) || Number(p.price.current) >= Number(p.price.original))) fail(`Invalid promotion: ${p.sku}`);
    if (!object(p.inventory) || !keys(p.inventory, ['onHand', 'safetyStock']) || !count(p.inventory.onHand) || !count(p.inventory.safetyStock) ||
        p.inventory.safetyStock > p.inventory.onHand) fail(`Invalid inventory: ${p.sku}`);
  }
  return catalog;
}

export class Inventory {
  constructor(catalog, { now = Date.now } = {}) {
    validateCatalog(catalog);
    this.catalogId = catalog.catalogId;
    this.products = new Map(catalog.products.map((p) => [p.sku, structuredClone(p)]));
    this.now = now;
  }

  static async load(catalogFile, options) {
    return new Inventory(JSON.parse(await readFile(catalogFile, 'utf8')), options);
  }

  available(sku) {
    const p = this.products.get(sku);
    return Math.max(0, p.inventory.onHand - p.inventory.safetyStock);
  }

  product(sku) {
    const p = this.products.get(sku);
    if (!p) throw new ApiError(404, 'PRODUCT_NOT_FOUND', 'No product has this SKU.');
    const availableQuantity = this.available(sku);
    return {
      sku: p.sku, productId: p.productId, name: p.name, brand: p.brand, category: p.category,
      description: p.description, attributes: structuredClone(p.attributes), price: { ...p.price },
      ...(p.promotion ? { promotion: { ...p.promotion } } : {}),
      imageUris: [...(p.imageUris ?? [])],
      inventory: { availableQuantity, status: availableQuantity === 0 ? 'OUT_OF_STOCK' : availableQuantity <= 3 ? 'LOW_STOCK' : 'IN_STOCK', asOf: new Date(this.now()).toISOString() }
    };
  }

  find(params) {
    const allowed = ['query', 'brand', 'category', 'attributes', 'inStock', 'overstockMarkdown', 'maxPrice', 'currency', 'limit', 'cursor'];
    for (const [key, value] of params) {
      if (!allowed.includes(key) || !text(value, key === 'attributes' ? 2000 : 200) || params.getAll(key).length !== 1) {
        throw new ApiError(400, 'INVALID_QUERY', `Invalid or repeated query parameter: ${key}`);
      }
    }
    let attributes = {};
    if (params.has('attributes')) {
      try { attributes = JSON.parse(params.get('attributes')); } catch {
        throw new ApiError(400, 'INVALID_QUERY', 'attributes must be a JSON object of string values.');
      }
      if (!object(attributes) || Object.entries(attributes).some(([key, value]) =>
        !/^[a-z][a-zA-Z0-9]{0,39}$/.test(key) || !text(value, 200))) {
        throw new ApiError(400, 'INVALID_QUERY', 'attributes must be a JSON object of named string values.');
      }
    }
    for (const key of ['inStock', 'overstockMarkdown']) {
      if (params.has(key) && !['true', 'false'].includes(params.get(key))) throw new ApiError(400, 'INVALID_QUERY', `${key} must be true or false.`);
    }
    if (params.has('maxPrice') && !money(params.get('maxPrice'))) throw new ApiError(400, 'INVALID_QUERY', 'maxPrice must be a decimal string with two fractional digits.');
    if (params.has('maxPrice') && !params.has('currency')) throw new ApiError(400, 'INVALID_QUERY', 'Specify currency with maxPrice.');
    if (params.has('currency') && !/^[A-Z]{3}$/.test(params.get('currency'))) throw new ApiError(400, 'INVALID_QUERY', 'currency must be three uppercase letters.');
    const limitString = params.get('limit') ?? '20';
    if (!/^([1-9]|[1-9]\d|100)$/.test(limitString)) throw new ApiError(400, 'INVALID_QUERY', 'limit must be 1–100.');
    const limit = Number(limitString);
    const cursor = params.get('cursor');
    if (cursor && !this.products.has(cursor)) throw new ApiError(400, 'INVALID_QUERY', 'cursor must be a known SKU.');
    const equal = (a, b) => a.toLowerCase() === b.toLowerCase();
    const terms = (params.get('query') ?? '').toLowerCase().split(/\s+/).filter(Boolean);
    const matches = [...this.products.values()].sort((a, b) => a.sku < b.sku ? -1 : a.sku > b.sku ? 1 : 0).filter((p) => {
      if (cursor && p.sku <= cursor) return false;
      const haystack = [p.sku, p.name, p.brand, p.category, p.description, ...Object.values(p.attributes)].join(' ').toLowerCase();
      if (!terms.every((term) => haystack.includes(term))) return false;
      if (params.has('brand') && !equal(p.brand, params.get('brand'))) return false;
      if (params.has('category') && !equal(p.category, params.get('category'))) return false;
      if (params.has('currency') && p.price.currency !== params.get('currency')) return false;
      if (params.has('maxPrice') && Number(p.price.current) > Number(params.get('maxPrice'))) return false;
      for (const [key, value] of Object.entries(attributes)) {
        if (!Object.hasOwn(p.attributes, key) || !equal(p.attributes[key], value)) return false;
      }
      if (params.has('inStock') && (this.available(p.sku) > 0) !== (params.get('inStock') === 'true')) return false;
      if (params.has('overstockMarkdown') && (p.promotion?.type === 'OVERSTOCK_MARKDOWN') !== (params.get('overstockMarkdown') === 'true')) return false;
      return true;
    });
    const page = matches.slice(0, limit);
    const nextCursor = matches.length > limit ? page.at(-1).sku : undefined;
    return {
      items: page.map((p) => this.product(p.sku)),
      ...(nextCursor ? { nextCursor } : {})
    };
  }

}
