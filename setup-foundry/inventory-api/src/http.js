import { createServer } from 'node:http';
import { timingSafeEqual, randomUUID } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { ApiError, identifier, imageUriPattern, logApiRequest, logApiParams, logApiResponse } from './inventory.js';

const bundledImages = fileURLToPath(new URL('../data/images/', import.meta.url));

function send(response, status, value, extra = {}) {
  const payload = JSON.stringify(value);
  const headers = { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff', ...extra, 'x-request-id': response.getHeader('x-request-id') };
  logApiResponse(response, status, headers, value);
  response.writeHead(status, headers);
  response.end(payload);
}

export async function drain(server) {
  await new Promise((resolve, reject) => {
    server.close((error) => error ? reject(error) : resolve());
    server.closeIdleConnections();
  });
}

export function createApi({ inventory, apiKey, spec, publicBaseUrl, logger = console }) {
  let publicOrigin;
  if (publicBaseUrl !== undefined) {
    try {
      const base = new URL(publicBaseUrl);
      if (!['http:', 'https:'].includes(base.protocol) || base.username || base.password ||
          base.pathname !== '/' || base.search || base.hash) throw new Error();
      publicOrigin = base.origin;
    } catch {
      throw new Error('PUBLIC_BASE_URL must be an absolute HTTP(S) origin without credentials, a path, query, or fragment.');
    }
  }
  const presentProduct = (product) => ({
    ...product,
    imageUris: product.imageUris.map((uri) => new URL(uri,
      publicOrigin ?? `http://127.0.0.1:${server.address().port}`).href)
  });
  if (typeof apiKey !== 'string' || apiKey.length < 16 || apiKey.length > 256 || !/^[\x21-\x7e]+$/.test(apiKey)) {
    throw new Error('API_KEY must contain 16–256 printable ASCII characters without spaces.');
  }
  const expected = Buffer.from(apiKey);
  const server = createServer(async (request, response) => {
    const requestId = request.headers['x-request-id'] || randomUUID();
    request.requestId = requestId;
    response.setHeader('x-request-id', requestId);
    try {
      const url = new URL(request.url, 'http://localhost');
      logApiRequest(request, requestId, url);
      if (request.method === 'GET' && url.pathname === '/openapi.json') {
        return send(response, 200, spec);
      }
      if (url.pathname.startsWith('/images/')) {
        if (request.method !== 'GET' || !new RegExp(imageUriPattern).test(url.pathname) || url.search) {
          throw new ApiError(404, 'IMAGE_NOT_FOUND', 'No image matches this path.');
        }
        let image;
        try { image = await readFile(join(bundledImages, url.pathname.slice('/images/'.length))); }
        catch (error) {
          if (['ENOENT', 'EISDIR', 'ENOTDIR'].includes(error.code)) throw new ApiError(404, 'IMAGE_NOT_FOUND', 'No image matches this path.');
          throw error;
        }
        const headers = {
          'Content-Type': url.pathname.endsWith('.png') ? 'image/png' : 'image/jpeg',
          'Content-Length': image.length, 'Cache-Control': 'public, max-age=3600',
          'X-Content-Type-Options': 'nosniff', 'x-request-id': requestId
        };
        logApiResponse(response, 200, headers, { image: url.pathname, bytes: image.length });
        response.writeHead(200, headers);
        return response.end(image);
      }
      const supplied = Buffer.from(request.headers['x-api-key'] ?? '');
      if (supplied.length !== expected.length || !timingSafeEqual(supplied, expected)) {
        throw new ApiError(401, 'UNAUTHORIZED', 'A valid X-API-Key is required.');
      }
      if (request.method === 'GET' && url.pathname === '/products') {
        const page = inventory.find(url.searchParams);
        return send(response, 200, { ...page, items: page.items.map(presentProduct) });
      }
      const productMatch = /^\/products\/([^/]+)$/.exec(url.pathname);
      if (request.method === 'GET' && productMatch) {
        let sku;
        try { sku = decodeURIComponent(productMatch[1]); }
        catch { throw new ApiError(400, 'INVALID_SKU', 'SKU encoding is invalid.'); }
        if (!identifier(sku)) throw new ApiError(400, 'INVALID_SKU', 'SKU must be a valid identifier.');
        if (url.search) throw new ApiError(400, 'INVALID_QUERY', 'This operation accepts no query parameters.');
        logApiParams(requestId, { sku });
        return send(response, 200, presentProduct(inventory.product(sku)));
      }
      throw new ApiError(404, 'NOT_FOUND', 'No operation matches this method and path.');
    } catch (error) {
      if (!response.destroyed && !response.headersSent) {
        const known = error instanceof ApiError;
        if (!known) logger.error('Request failed:', error.message);
        send(response, known ? error.status : 500, { error: { code: known ? error.code : 'INTERNAL_ERROR',
          message: known ? error.message : 'An internal error occurred.', ...(error.details ? { details: error.details } : {}) } });
      }
    }
  });
  server.requestTimeout = 15000;
  server.headersTimeout = 10000;
  server.timeout = 15000;
  return server;
}
