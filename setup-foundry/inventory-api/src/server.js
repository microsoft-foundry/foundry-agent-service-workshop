import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Inventory } from './inventory.js';
import { createApi, drain } from './http.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const catalogFile = resolve(process.env.CATALOG_FILE ?? resolve(root, 'data', 'catalog.json'));
const portText = process.env.PORT ?? '3000';
if (!/^\d+$/.test(portText) || Number(portText) > 65535) throw new Error('Invalid PORT.');
const inventory = await Inventory.load(catalogFile);
const spec = JSON.parse(await readFile(resolve(root, 'openapi.json'), 'utf8'));
const publicBaseUrl = process.env.PUBLIC_BASE_URL ?? (process.env.CONTAINER_APP_HOSTNAME
  ? `https://${process.env.CONTAINER_APP_HOSTNAME}` : undefined);
const server = createApi({ inventory, apiKey: process.env.API_KEY, spec, publicBaseUrl });
server.listen(Number(portText), process.env.HOST ?? '127.0.0.1', () => {
  console.log(`Inventory API listening on port ${server.address().port}; catalog=${inventory.catalogId}; SKUs=${inventory.products.size}`);
});

let stopping = false;
function shutdown(signal) {
  if (stopping) return;
  stopping = true;
  console.log(`${signal}: draining requests.`);
  const timeout = setTimeout(() => {
    console.error('Graceful shutdown timed out.');
    process.exit(1);
  }, 25000);
  drain(server).then(() => {
    clearTimeout(timeout);
    console.log('Server stopped.');
  }).catch((error) => {
    clearTimeout(timeout);
    console.error('Shutdown failed:', error.message);
    process.exitCode = 1;
  });
}
process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
