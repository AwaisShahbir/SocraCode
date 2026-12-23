// Makes a small .br copy of every larger text file, which Caddy sends instead. Use: node compress.mjs dist
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { brotliCompressSync } from 'node:zlib';

for (const name of readdirSync(process.argv[2], { recursive: true })) {
  const file = join(process.argv[2], name);
  // Workers for JavaScript, CSS, HTML and JSON are not used here, and other languages of the editor neither.
  if (!/\.(js|css|svg)$/.test(name) || /nls|(ts|css|html|json)\.worker-/.test(name) || statSync(file).size < 1000) continue;
  writeFileSync(`${file}.br`, brotliCompressSync(readFileSync(file)));
}
