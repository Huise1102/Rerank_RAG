import { cp, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '../../frontend/dist/mobile');
const dst = path.resolve(here, '../www');

if (!existsSync(path.join(src, 'index.html'))) {
  console.error('未找到 frontend/dist/mobile，请先执行 npm run build:mobile');
  process.exit(1);
}

await rm(dst, { recursive: true, force: true });
await cp(src, dst, { recursive: true });
console.log(`已同步移动端产物到 ${dst}`);
