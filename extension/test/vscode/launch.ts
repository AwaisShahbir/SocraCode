/**
 * End-to-end test: starts a real VS Code with an empty profile and a real server with an empty
 * database, then runs suite.ts inside that VS Code. Run with `npm run test:vscode`.
 */
import { spawn, spawnSync, type ChildProcess } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import * as fs from 'node:fs';
import * as net from 'node:net';
import * as os from 'node:os';
import * as path from 'node:path';

const EXTENSION = path.resolve(__dirname, '../../..');
const BACKEND = path.resolve(EXTENSION, '../backend');
const isWindows = process.platform === 'win32';

const python = path.join(BACKEND, '.venv', isWindows ? 'Scripts/python.exe' : 'bin/python');
const vscodePath =
  process.env.VSCODE_PATH ??
  (isWindows ? path.join(process.env.LOCALAPPDATA ?? '', 'Programs/Microsoft VS Code/Code.exe') : 'code');

const freePort = (): Promise<number> =>
  new Promise((resolve) => {
    const server = net.createServer().listen(0, '127.0.0.1', () => {
      const { port } = server.address() as net.AddressInfo;
      server.close(() => resolve(port));
    });
  });

async function waitForServer(url: string): Promise<void> {
  for (let i = 0; i < 120; i += 1) {
    if (await fetch(`${url}/health`).then((r) => r.ok, () => false)) {
      return;
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error('The test server did not start.');
}

async function main(): Promise<void> {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'socracode-e2e-'));
  const url = `http://127.0.0.1:${await freePort()}`;
  const instructorCode = randomUUID();
  let server: ChildProcess | undefined;
  try {
    const log = fs.openSync(path.join(temp, 'server.log'), 'w');
    server = spawn(python, ['-m', 'uvicorn', 'app.main:app', '--port', new URL(url).port], {
      cwd: BACKEND,
      env: { ...process.env, SOCRA_DB_PATH: path.join(temp, 'test.db'), SOCRA_INSTRUCTOR_CODE: instructorCode, PYTHONDONTWRITEBYTECODE: '1' },
      stdio: ['ignore', log, log],
    });
    fs.closeSync(log); // the server has its own copy; ours would block the clean-up
    await waitForServer(url);

    const work = path.join(temp, 'work');
    fs.mkdirSync(work);
    const env: NodeJS.ProcessEnv = { ...process.env, SOCRA_TEST_URL: url, SOCRA_TEST_CODE: instructorCode, SOCRA_TEST_DIR: work };
    // Set when this runs in a terminal of VS Code. It would start Code as plain Node.
    delete env.ELECTRON_RUN_AS_NODE;
    process.exitCode = await new Promise<number>((resolve, reject) => {
      const code = spawn(
        vscodePath,
        [
          work,
          `--extensionDevelopmentPath=${EXTENSION}`,
          `--extensionTestsPath=${path.join(__dirname, 'suite.js')}`,
          `--user-data-dir=${path.join(temp, 'profile')}`,
          `--extensions-dir=${path.join(temp, 'extensions')}`,
          '--disable-workspace-trust', '--skip-welcome', '--skip-release-notes', '--disable-updates', '--disable-telemetry',
        ],
        { env, stdio: 'inherit' }
      );
      code.on('error', reject);
      code.on('exit', (exitCode) => resolve(exitCode ?? 1));
    });
    const report = path.join(work, 'report.txt');
    console.log(fs.existsSync(report) ? fs.readFileSync(report, 'utf8') : 'The tests did not run.');
  } finally {
    // The virtual environment's python.exe starts the real one as a child, so stop both.
    if (server?.pid && isWindows) {
      spawnSync('taskkill', ['/F', '/T', '/PID', String(server.pid)], { stdio: 'ignore' });
    } else {
      server?.kill();
    }
    await new Promise((r) => setTimeout(r, 1000));
    // Windows holds on to the files of a closed program for a moment.
    try {
      fs.rmSync(temp, { recursive: true, force: true, maxRetries: 20, retryDelay: 500 });
    } catch {
      console.log(`Could not remove ${temp}. You can delete it.`);
    }
  }
}

void main().catch((error: unknown) => {
  console.error(error);
  process.exitCode = 1;
});
