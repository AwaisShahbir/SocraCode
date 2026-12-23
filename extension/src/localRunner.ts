import { spawn } from 'node:child_process';
import * as fs from 'node:fs/promises';
import * as os from 'node:os';
import * as path from 'node:path';
import type { LocalRunResult, LocalRunnerOptions, SupportedLanguage } from './types';

const DEFAULT_TIMEOUT_MS = 5000;
const DEFAULT_MAX_OUTPUT_BYTES = 65536;
/** Compilers need seconds even for a small program, more so on their first start. */
const COMPILE_TIMEOUT_MS = 30000;

interface CommandOutcome {
  stdout: string;
  stderr: string;
  exitCode: number;
  timedOut: boolean;
  spawnError?: string;
}

function truncateText(text: string, maxBytes: number): string {
  const buf = Buffer.from(text, 'utf8');
  if (buf.byteLength <= maxBytes) {
    return text;
  }
  const truncated = buf.subarray(0, maxBytes).toString('utf8');
  return `${truncated}\n... [output truncated at ${maxBytes} bytes]`;
}

function killProcessTree(child: ReturnType<typeof spawn>): void {
  const pid = child.pid;
  try {
    child.kill('SIGKILL');
  } catch {
    // ignore direct kill failure
  }
  if (pid && process.platform === 'win32') {
    try {
      const systemRoot = process.env.SystemRoot || 'C:\\Windows';
      const taskkillPath = path.join(systemRoot, 'System32', 'taskkill.exe');
      const killer = spawn(taskkillPath, ['/F', '/T', '/PID', String(pid)], {
        windowsHide: true,
        stdio: 'ignore',
        detached: true,
      });
      killer.on('error', () => undefined);
      killer.unref();
    } catch {
      // ignore if taskkill is unavailable
    }
  }
}

async function runCommand(params: {
  executable: string;
  args: string[];
  cwd: string;
  timeoutMs: number;
  maxOutputBytes: number;
  stdin?: string;
  env?: NodeJS.ProcessEnv;
}): Promise<CommandOutcome> {
  return new Promise<CommandOutcome>((resolve) => {
    let stdout = '';
    let stderr = '';
    let finished = false;
    let timedOut = false;

    const finish = (outcome: CommandOutcome): void => {
      if (finished) {
        return;
      }
      finished = true;
      clearTimeout(timer);
      resolve(outcome);
    };

    let child: ReturnType<typeof spawn>;
    try {
      child = spawn(params.executable, params.args, {
        cwd: params.cwd,
        env: { ...process.env, ...params.env },
        windowsHide: true,
        stdio: ['pipe', 'pipe', 'pipe'],
      });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : String(err);
      resolve({
        stdout: '',
        stderr: `Could not start '${params.executable}': ${message}`,
        exitCode: -1,
        timedOut: false,
        spawnError: message,
      });
      return;
    }

    const timer = setTimeout(() => {
      timedOut = true;
      killProcessTree(child);
      child.stdin?.destroy();
      child.stdout?.destroy();
      child.stderr?.destroy();
      const timeoutNote = `Execution timed out after ${(params.timeoutMs / 1000).toFixed(1)}s and was stopped.`;
      finish({
        stdout: truncateText(stdout, params.maxOutputBytes),
        stderr: truncateText([stderr.trim(), timeoutNote].filter(Boolean).join('\n'), params.maxOutputBytes),
        exitCode: -1,
        timedOut: true,
      });
    }, params.timeoutMs);

    child.stdout?.on('data', (chunk: Buffer | string) => {
      stdout += chunk.toString();
      if (Buffer.byteLength(stdout, 'utf8') > params.maxOutputBytes * 2) {
        stdout = truncateText(stdout, params.maxOutputBytes);
      }
    });

    child.stderr?.on('data', (chunk: Buffer | string) => {
      stderr += chunk.toString();
      if (Buffer.byteLength(stderr, 'utf8') > params.maxOutputBytes * 2) {
        stderr = truncateText(stderr, params.maxOutputBytes);
      }
    });

    child.on('error', (err: NodeJS.ErrnoException) => {
      if (finished) {
        return;
      }
      finished = true;
      clearTimeout(timer);
      const hint =
        err.code === 'ENOENT'
          ? `Executable '${params.executable}' was not found on PATH. Update the path in SocraCode extension settings.`
          : err.message;
      resolve({
        stdout: truncateText(stdout, params.maxOutputBytes),
        stderr: hint,
        exitCode: -1,
        timedOut: false,
        spawnError: hint,
      });
    });

    child.on('close', (code) => {
      if (finished) {
        return;
      }
      finished = true;
      clearTimeout(timer);
      const timeoutNote = timedOut
        ? `Execution timed out after ${(params.timeoutMs / 1000).toFixed(1)}s and was stopped.`
        : '';
      const combinedStderr = [stderr.trim(), timeoutNote].filter(Boolean).join('\n');
      resolve({
        stdout: truncateText(stdout, params.maxOutputBytes),
        stderr: truncateText(combinedStderr, params.maxOutputBytes),
        exitCode: timedOut ? -1 : (code ?? -1),
        timedOut,
      });
    });

    // A program may end without reading all its input. That is not an error.
    child.stdin?.on('error', () => undefined);
    if (params.stdin !== undefined && child.stdin) {
      child.stdin.write(params.stdin);
    }
    child.stdin?.end();
  });
}

export function extractJavaClassName(code: string): string {
  const match = code.match(/public\s+class\s+([A-Za-z_][A-Za-z0-9_]*)/);
  return match?.[1] ?? 'Solution';
}

/** Error text goes to the server, so it must not contain folder names, which often hold the user's name. */
export function withoutFolders(text: string, folders: (string | undefined)[]): string {
  return folders.reduce<string>((rest, folder) => (folder ? rest.split(folder + path.sep).join('') : rest), text);
}

/**
 * Run Python, Java, or C++ code locally inside a temporary working directory on the student's machine.
 * Constraint 7: Extension runs student code locally and sends only code + error text to the backend.
 */
export async function runCodeLocally(
  language: SupportedLanguage,
  code: string,
  options: LocalRunnerOptions = {}
): Promise<LocalRunResult> {
  const tempDir = await fs.mkdtemp(path.join(os.tmpdir(), 'socracode-ext-'));
  try {
    const result = await runInFolder(tempDir, language, code, options);
    return { ...result, stderr: withoutFolders(result.stderr, [tempDir, options.workingDir]) };
  } finally {
    await fs.rm(tempDir, { recursive: true, force: true }).catch(() => undefined);
  }
}

async function runInFolder(
  tempDir: string,
  language: SupportedLanguage,
  code: string,
  options: LocalRunnerOptions
): Promise<LocalRunResult> {
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const maxOutputBytes = options.maxOutputBytes ?? DEFAULT_MAX_OUTPUT_BYTES;
  const pythonPath = options.pythonPath || 'python';
  const javacPath = options.javacPath || 'javac';
  const javaPath = options.javaPath || 'java';
  const gppPath = options.gppPath || 'g++';

  const startedAt = Date.now();
  const stdin = options.stdin && !options.stdin.endsWith('\n') ? `${options.stdin}\n` : options.stdin;
  // The unsaved text is what runs, so it lives in a temporary folder, but it runs where the student's file is.
  const runDir = options.workingDir ?? tempDir;

  if (language === 'python') {
    const filePath = path.join(tempDir, 'solution.py');
    await fs.writeFile(filePath, code, 'utf8');
    const runOut = await runCommand({
      executable: pythonPath,
      args: [filePath],
      cwd: runDir,
      env: { PYTHONPATH: [options.workingDir, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter), PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1' },
      timeoutMs,
      maxOutputBytes,
      stdin,
    });
    return {
      stdout: runOut.stdout,
      stderr: runOut.stderr,
      exit_code: runOut.exitCode,
      duration_ms: Date.now() - startedAt,
      timed_out: runOut.timedOut,
      phase: runOut.spawnError ? 'spawn_error' : 'run',
    };
  }

  if (language === 'java') {
    const className = extractJavaClassName(code);
    const sourceName = `${className}.java`;
    await fs.writeFile(path.join(tempDir, sourceName), code, 'utf8');

    const compileOut = await runCommand({
      executable: javacPath,
      args: ['-encoding', 'UTF-8', '-d', '.', ...(options.workingDir ? ['-sourcepath', options.workingDir] : []), sourceName],
      cwd: tempDir,
      timeoutMs: COMPILE_TIMEOUT_MS,
      maxOutputBytes,
    });

    if (compileOut.spawnError || compileOut.timedOut || compileOut.exitCode !== 0) {
      return {
        stdout: compileOut.stdout,
        stderr: compileOut.stderr,
        exit_code: compileOut.exitCode,
        duration_ms: Date.now() - startedAt,
        timed_out: compileOut.timedOut,
        phase: compileOut.spawnError ? 'spawn_error' : 'compile',
      };
    }

    const runOut = await runCommand({
      executable: javaPath,
      args: ['-cp', tempDir, className],
      cwd: runDir,
      timeoutMs,
      maxOutputBytes,
      stdin,
    });
    return {
      stdout: runOut.stdout,
      stderr: runOut.stderr,
      exit_code: runOut.exitCode,
      duration_ms: Date.now() - startedAt,
      timed_out: runOut.timedOut,
      phase: runOut.spawnError ? 'spawn_error' : 'run',
    };
  }

  // C++ compile + execute
  const cppName = 'solution.cpp';
  const exeName = process.platform === 'win32' ? 'solution.exe' : 'solution';
  const exePath = path.join(tempDir, exeName);
  await fs.writeFile(path.join(tempDir, cppName), code, 'utf8');

  const compileOut = await runCommand({
    executable: gppPath,
    args: ['-std=c++17', ...(options.workingDir ? ['-I', options.workingDir] : []), cppName, '-o', exeName],
    cwd: tempDir,
    timeoutMs: COMPILE_TIMEOUT_MS,
    maxOutputBytes,
  });

  if (compileOut.spawnError || compileOut.timedOut || compileOut.exitCode !== 0) {
    return {
      stdout: compileOut.stdout,
      stderr: compileOut.stderr,
      exit_code: compileOut.exitCode,
      duration_ms: Date.now() - startedAt,
      timed_out: compileOut.timedOut,
      phase: compileOut.spawnError ? 'spawn_error' : 'compile',
    };
  }

  const runOut = await runCommand({
    executable: exePath,
    args: [],
    cwd: runDir,
    timeoutMs,
    maxOutputBytes,
    stdin,
  });
  return {
    stdout: runOut.stdout,
    stderr: runOut.spawnError
      ? 'Your program compiled, but this computer did not allow it to start (for example Windows Application Control). Run it on the SocraCode website instead.'
      : runOut.stderr,
    exit_code: runOut.exitCode,
    duration_ms: Date.now() - startedAt,
    timed_out: runOut.timedOut,
    phase: runOut.spawnError ? 'blocked' : 'run',
  };
}
