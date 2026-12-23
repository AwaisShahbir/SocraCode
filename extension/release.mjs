// Makes the package for the VS Code Marketplace:
//   npm run release -- https://socracode.example.org/api my-publisher-id
// Puts the address of the public server and the publisher into package.json, then builds the .vsix file.
import { execSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';

const [address = '', publisher = ''] = process.argv.slice(2);
const server = address.replace(/\/+$/, '');
if (!/^https:\/\/[a-z0-9.-]+(\/[a-z0-9/_-]*)?$/i.test(server) || !/^[a-z0-9][a-z0-9-]*$/i.test(publisher)) {
  console.error('Use: npm run release -- https://YOUR-SITE/api YOUR-PUBLISHER-ID');
  process.exit(1);
}

const health = await fetch(`${server}/health`, { signal: AbortSignal.timeout(15000) })
  .then((r) => r.json())
  .catch(() => null);
if (health?.status !== 'healthy' || !health.model_loaded) {
  console.error(`No working SocraCode server at ${server}. Put the server online first.`);
  process.exit(1);
}

const file = new URL('package.json', import.meta.url);
const manifest = JSON.parse(readFileSync(file, 'utf8'));
manifest.publisher = publisher;
manifest.contributes.configuration.properties['socracode.backendUrl'].default = server;
writeFileSync(file, JSON.stringify(manifest, null, 2) + '\n');
execSync('npm run package', { stdio: 'inherit', cwd: new URL('.', import.meta.url) });
