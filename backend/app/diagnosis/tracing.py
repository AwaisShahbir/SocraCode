"""
Collects real values from a failing Python program.

The student's program is re-run inside the SAME runner used by "Run Code" (local or Docker),
wrapped in a small harness. When it crashes, the harness reports the values of the variables
and of the simple expressions on the failing line, so a hint can say "`i` was 3".
"""

import json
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


def matching_programs(sources: List[str], expected: str, stdin: Optional[str] = None) -> List[int]:
    """Indexes of the candidate programs whose printed output equals the expected output."""
    found = _run_harness(
        _BATCH, {"SOURCES": sources, "WANT": expected, "HAS_STDIN": stdin is not None}, stdin
    )
    return found.get("hits", [])
