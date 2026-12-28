"""
Collects real values from a failing Python program.

The student's program is re-run inside the SAME runner used by "Run" (local or Docker),
wrapped in a small harness. When it crashes, the harness reports the values of the variables
and of the simple expressions on the failing line, so a hint can say "`i` was 3".
"""

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from app.runner import get_runner

MARKER = "@@SOCRA_FACTS@@"

_COMMON = r'''
import ast, io, json, sys, time
_real_out = sys.stdout
def _emit(data):
    _real_out.write("\n" + MARKER + json.dumps(data) + "\n"); _real_out.flush()
_PLAIN = (int, float, str, bool, list, tuple, dict, set, type(None))
def _show(v):
    d = {"type": type(v).__name__}
    if type(v) in _PLAIN:
        r = repr(v)
        d["value"] = r if len(r) <= 40 else r[:37] + "..."
        if type(v) in (str, list, tuple, dict, set): d["size"] = len(v)
    return d
class _Stop(BaseException): pass
'''

_CRASH = r'''
class _Sink(io.StringIO):
    def write(self, s): return len(s)
def _simple(n):
    ok = (ast.Name, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Subscript, ast.Load, ast.operator, ast.unaryop, ast.Attribute)
    for x in ast.walk(n):
        if isinstance(x, ast.Call):
            if not (isinstance(x.func, ast.Name) and x.func.id == "len"): return False
        elif not isinstance(x, ok): return False
    return True
tree = ast.parse(SRC)
sys.stdout = _Sink()
g = {"__name__": "__main__"}
try:
    exec(compile(tree, "solution.py", "exec"), g)
except BaseException as e:
    tb, frames = e.__traceback__, []
    while tb:
        if tb.tb_frame.f_code.co_filename == "solution.py": frames.append((tb.tb_frame, tb.tb_lineno))
        tb = tb.tb_next
    out = {"error": type(e).__name__, "message": str(e)[:300], "exprs": {}, "vars": {}}
    if frames:
        f, line = frames[-1]
        out["line"] = line; out["function"] = f.f_code.co_name
        out["frames"] = [x[1] for x in frames[-12:]]
        for k, v in list(f.f_locals.items())[:60]:
            if not k.startswith("__") and type(v) in _PLAIN: out["vars"][k] = _show(v)
        for n in ast.walk(tree):
            if isinstance(n, ast.expr) and n.lineno <= line <= (n.end_lineno or n.lineno) and _simple(n):
                try: out["exprs"][ast.unparse(n)] = _show(eval(compile(ast.Expression(n), "x", "eval"), f.f_globals, f.f_locals))
                except Exception: pass
    _emit(out)
else:
    _emit({"error": None})
'''

_LOOP = r'''
class _Sink(io.StringIO):
    def write(self, s): return len(s)
tree = ast.parse(SRC)
loops = {n.lineno: sorted({x.id for x in ast.walk(n.test) if isinstance(x, ast.Name)}) for n in ast.walk(tree) if isinstance(n, ast.While)}
seen, total = {}, [0]
def _trace(frame, event, arg):
    if frame.f_code.co_filename != "solution.py": return None
    if event == "line":
        total[0] += 1
        ln = frame.f_lineno
        if ln in loops:
            vals = {k: frame.f_locals[k] for k in loops[ln] if k in frame.f_locals}
            s = seen.setdefault(ln, {"first": {k: _show(v) for k, v in vals.items()}, "passes": 0})
            s["passes"] += 1; s["last"] = {k: _show(v) for k, v in vals.items()}
        if total[0] > 30000:
            raise _Stop(ln)
    return _trace
sys.stdout = _Sink()
stopped = None
sys.settrace(_trace)
try: exec(compile(tree, "solution.py", "exec"), {"__name__": "__main__"})
except _Stop as e: stopped = e.args[0]
except BaseException: pass
sys.settrace(None)
_emit({"stopped": stopped, "loops": seen})
'''

_BATCH = r'''
STDIN = sys.stdin.read() if HAS_STDIN else ""
start = time.time()
def _norm(s): return "\n".join(l.rstrip() for l in s.strip().splitlines())
def _run(src):
    count = [0]
    def tr(frame, event, arg):
        if event == "line":
            count[0] += 1
            if count[0] > 20000: raise _Stop()
        return tr
    out = io.StringIO(); sys.stdout = out; sys.stdin = io.StringIO(STDIN)
    try:
        code = compile(src, "solution.py", "exec")
        sys.settrace(tr); exec(code, {"__name__": "__main__"})
    except BaseException: return False
    finally: sys.settrace(None); sys.stdout = _real_out
    return _norm(out.getvalue()) == _norm(WANT)
hits, done = [], 0
for k, src in enumerate(SOURCES):
    if time.time() - start > 3.0: break
    if _run(src): hits.append(k)
    done += 1
_emit({"hits": hits, "done": done})
'''

_OUTPUTS = r'''
STDIN = sys.stdin.read() if HAS_STDIN else ""
start, found = time.time(), []
for src in SOURCES:
    count = [0]
    def tr(frame, event, arg):
        if event == "line":
            count[0] += 1
            if count[0] > 20000: raise _Stop()
        return tr
    out = io.StringIO(); sys.stdout = out; sys.stdin = io.StringIO(STDIN); ok = time.time() - start < 3.0
    try:
        if ok:
            code = compile(src, "solution.py", "exec")
            sys.settrace(tr); exec(code, {"__name__": "__main__"})
    except BaseException: ok = False
    finally: sys.settrace(None); sys.stdout = _real_out
    found.append(out.getvalue().strip()[:500] if ok else None)
_emit({"outputs": found})
'''

_VALUES = r'''
class _Sink(io.StringIO):
    def write(self, s): return len(s)
tree, seen, total = ast.parse(SRC), [], [0]
wanted = []
for n in ast.walk(tree):
    if isinstance(n, ast.expr) and n.lineno == LINE == n.end_lineno and not isinstance(getattr(n, "ctx", None), ast.Store):
        simple_item = isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and isinstance(n.slice, ast.Name)
        if isinstance(n, ast.Name) or simple_item: wanted.append((n.col_offset, ast.unparse(n)))
wanted = list(dict.fromkeys(name for _, name in sorted(wanted)))
def _trace(frame, event, arg):
    if frame.f_code.co_filename != "solution.py": return None
    if event == "line":
        total[0] += 1
        if total[0] > 30000: raise _Stop()
        if frame.f_lineno == LINE:
            now = {}
            for name in wanted:
                try: v = eval(name, frame.f_globals, frame.f_locals)
                except Exception: continue
                if type(v) in _PLAIN: now[name] = _show(v)
            seen.append(now); del seen[1:-1]; times[0] += 1
    return _trace
times = [0]
sys.stdout = _Sink()
sys.settrace(_trace)
try: exec(compile(tree, "solution.py", "exec"), {"__name__": "__main__"})
except BaseException: pass
sys.settrace(None)
_emit({"times": times[0], "last": seen[-1] if seen else {}})
'''


def _run_harness(body: str, constants: Dict[str, Any], stdin: Optional[str]) -> Dict[str, Any]:
    header = "".join(f"{name} = {value!r}\n" for name, value in constants.items())
    script = f"MARKER = {MARKER!r}\n{header}{_COMMON}{body}"
    result = get_runner().run_python(code=script, stdin=stdin)
    if MARKER not in result.stdout:
        return {}
    try:
        return json.loads(result.stdout.rsplit(MARKER, 1)[1].strip().splitlines()[0])
    except (ValueError, IndexError):
        return {}


def trace_crash(code: str, stdin: Optional[str] = None) -> Dict[str, Any]:
    """Values of variables and expressions at the line where the program crashed."""
    return _run_harness(_CRASH, {"SRC": code}, stdin)


def trace_loops(code: str, stdin: Optional[str] = None) -> Dict[str, Any]:
    """How the variables in each while condition change in a program that never stops."""
    return _run_harness(_LOOP, {"SRC": code}, stdin)


def outputs_of(sources: List[str], stdin: Optional[str] = None) -> List[Optional[str]]:
    """What each Python program prints, or None when it fails."""
    found = _run_harness(_OUTPUTS, {"SOURCES": sources, "HAS_STDIN": stdin is not None}, stdin)
    return found.get("outputs", [None] * len(sources))


def trace_line(code: str, line: int, stdin: Optional[str] = None) -> Dict[str, Any]:
    """How often a line of a Python program runs, and the values it reads the last time."""
    return _run_harness(_VALUES, {"SRC": code, "LINE": line}, stdin)


def matching_programs(sources: List[str], expected: str, stdin: Optional[str] = None) -> List[int]:
    """Indexes of the candidate programs whose printed output equals the expected output."""
    found = _run_harness(
        _BATCH, {"SOURCES": sources, "WANT": expected, "HAS_STDIN": stdin is not None}, stdin
    )
    return found.get("hits", [])


# Compiles and runs many versions of a Java program inside one virtual machine: far faster than one by one.
_JAVA_BATCH = r'''
import java.io.*; import java.lang.reflect.*; import java.net.*; import java.nio.file.*; import java.util.*; import javax.tools.*;
public class SocraBatch {
    static class Limited extends ByteArrayOutputStream {
        public synchronized void write(byte[] b, int o, int n) { if (count > 60000) throw new IllegalStateException(); super.write(b, o, n); }
    }
    static String text(String b) { return new String(Base64.getDecoder().decode(b), java.nio.charset.StandardCharsets.UTF_8); }
    static String norm(String s) {
        StringBuilder r = new StringBuilder();
        for (String l : s.strip().split("\\R")) r.append(l.stripTrailing()).append("\n");
        return r.toString();
    }
    static Path folder() throws IOException {
        // A plain name: createTempDirectory needs secure random numbers, which can take seconds in a bare environment.
        String name = "versions" + System.nanoTime();
        try { return Files.createDirectory(Path.of(name)); } catch (IOException e) { return Files.createDirectory(Path.of(System.getProperty("java.io.tmpdir"), name)); }
    }
    public static void main(String[] a) throws Exception {
        PrintStream real = System.out; long start = System.currentTimeMillis();
        String want = norm(text("@WANT@")); byte[] in = text("@STDIN@").getBytes("UTF-8");
        JavaCompiler javac = ToolProvider.getSystemJavaCompiler(); StringBuilder hits = new StringBuilder();
        StandardJavaFileManager files = javac.getStandardFileManager(null, null, null);
        Path dir = folder(); TreeMap<Integer, File> left = new TreeMap<>();
        for (int k = 0; k < S.length; k++) {  // every version gets its own package, so all can be compiled together
            Path file = Files.createDirectories(dir.resolve("v" + k)).resolve("@NAME@.java");
            Files.writeString(file, "package v" + k + "; " + text(S[k])); left.put(k, file.toFile());
        }
        for (int round = 0; round < 4 && !left.isEmpty(); round++) {  // leave out the versions that do not compile
            DiagnosticCollector<JavaFileObject> problems = new DiagnosticCollector<>();
            if (javac.getTask(null, files, problems, List.of("-proc:none", "-nowarn", "-Xmaxerrs", "1000", "-d", dir.toString()), null, files.getJavaFileObjectsFromFiles(left.values())).call()) break;
            for (Diagnostic<? extends JavaFileObject> p : problems.getDiagnostics())
                if (p.getKind() == Diagnostic.Kind.ERROR && p.getSource() != null) left.remove(Integer.parseInt(new File(p.getSource().getName()).getParentFile().getName().substring(1)));
        }
        URLClassLoader loader = new URLClassLoader(new URL[]{dir.toUri().toURL()});
        for (int k : left.keySet()) {
            if (System.currentTimeMillis() - start > 9000) break;
            Method m;
            try { m = loader.loadClass("v" + k + ".@NAME@").getMethod("main", String[].class); } catch (Throwable e) { continue; }
            m.setAccessible(true);
            Limited out = new Limited(); boolean[] ok = {false};
            System.setOut(new PrintStream(out, true)); System.setIn(new ByteArrayInputStream(in));
            Thread t = new Thread(() -> { try { m.invoke(null, (Object) new String[0]); ok[0] = true; } catch (Throwable e) { } });
            t.setDaemon(true); t.start(); t.join(400); System.out.flush();
            if (ok[0] && norm(out.toString("UTF-8")).equals(want)) hits.append(hits.length() > 0 ? "," : "").append(k);
        }
        real.println("\n@MARKER@{\"hits\": [" + hits + "]}"); real.flush(); Runtime.getRuntime().halt(0);
    }
    static final String[] S = {@SOURCES@};
}
'''


def matching_java(sources: List[str], expected: str, stdin: Optional[str] = None) -> List[int]:
    """Indexes of the Java programs whose printed output equals the expected output."""
    name = re.search(r"public\s+class\s+(\w+)", sources[0]) or re.search(r"class\s+(\w+)", sources[0])
    if not name:
        return []
    pack = lambda s: base64.b64encode(s.encode()).decode()
    script = _JAVA_BATCH
    for slot, value in (("@WANT@", pack(expected)), ("@STDIN@", pack(stdin or "")), ("@NAME@", name.group(1)), ("@MARKER@", MARKER),
                        ("@SOURCES@", ", ".join(f'"{pack(s)}"' for s in sources))):
        script = script.replace(slot, value)
    result = get_runner().run_java(code=script, stdin=None, timeout_seconds=12.0)
    if MARKER not in result.stdout:
        return []
    return json.loads(result.stdout.rsplit(MARKER, 1)[1].strip().splitlines()[0])["hits"]


def matching_cpp(sources: List[str], expected: str, stdin: Optional[str] = None) -> List[int]:
    """Indexes of the C++ programs whose printed output equals the expected output."""
    lines = lambda s: [row.rstrip() for row in s.strip().splitlines()]

    def works(source: str) -> bool:
        run = get_runner().run_cpp(code=source, stdin=stdin, timeout_seconds=8.0)
        return run.exit_code == 0 and not run.timed_out and lines(run.stdout) == lines(expected)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [i for i, ok in enumerate(pool.map(works, sources)) if ok]
