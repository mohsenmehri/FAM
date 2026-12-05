#!/usr/bin/env python3
"""
pine_lint.py — dependency-free static checker for Pine Script v5.

Not a compiler, but it catches the classes of defect that stop a script from
compiling or that silently ruin its results:

  PINE-UNDECL      identifier read but never declared        (compile error)
  PINE-ORDER       UDF body reads a global declared BELOW it (compile error:
                   Pine resolves identifiers in textual order)
  PINE-LOCALSCOPE  strategy.*/plot*/alertcondition inside a UDF
                   ("Cannot use ... in local scope")
  PINE-ARITY       tuple declaration size != function return count
  PINE-SERIES-TERN ta.* series function reachable only through a ternary
  PINE-SERIES-COND UDF/statement containing ta.* called only conditionally
                   ("should be called on each calculation for consistency")
  PINE-DYNINDEX    history reference with a series (runtime) offset
  PINE-DEADFUNC    user function never called
  PINE-DEADVAR     declared/assigned, never read
  PINE-INDENT      indentation that cannot open a local block
  PINE-BUDGET      drawing budget estimate
  PINE-DUPINPUT    duplicate input titles
  PINE-BACKSLASH   a '\\' line continuation — Pine v5 has none (compile error)
  PINE-CONTSCOPE   wrapped line indented at a multiple of 4 → Pine reads it as a
                   new scope ("Mismatched input 'end of line ...'")
  PINE-TUPLELOCAL  tuple declaration '[a, b] = f()' inside a local block
                   (Pine v5: "Cannot use tuple declaration in a local scope")
  PINE-STYLETYPE   a *style* parameter typed 'int' (Pine wants 'string') or the
                   other way round → "const string ... series int is expected"
  PINE-EMPTYRANGE  'for i = 0 to array.size(a) - 1' over an array that can be
                   empty → RUNTIME crash "Index 0 is out of bounds, array size
                   is 0" (Pine runs one iteration even when size is 0)
  PINE-REDECL      the same identifier declared twice in the same scope →
                   "'name' is already defined" (hard compile error)
  PINE-RETTYPE     'float f(...) =>' — a user function may not declare a return
                   type → "'float' is not a valid method keyword"
  PINE-LOOKAHEAD   request.security(..., lookahead=barmerge.lookahead_on):
                   - WARN when offset by [1]  (the documented non-repainting
                     form, but TradingView still shows the look-ahead caution
                     banner on the chart)
                   - ERROR when NOT offset, i.e. a genuine future leak
                   - WARN when the call is unconditional even though the filter
                     that consumes it is switched off, because the banner then
                     shows on a strategy that never reads a future bar
  PINE-LAZYOR      'array.size(a) == 0 or array.get(a, array.size(a)-1)' →
                   RUNTIME crash "Index -1 is out of bounds, array size is 0".
                   Pine evaluates BOTH sides of or/and, so the guard never runs.

Usage:  python3 tools/pine_lint.py FILE.pine [--json]
Exit:   0 when no ERROR, 1 otherwise.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field, asdict

GLOBAL_ONLY = {
    "plot", "plotshape", "plotchar", "plotcandle", "plotbar", "plotarrow",
    "bgcolor", "barcolor", "fill", "hline", "alertcondition", "indicator",
    "strategy", "library", "input",
}
STRATEGY_CALLS = {
    "strategy.entry", "strategy.order", "strategy.exit", "strategy.close",
    "strategy.close_all", "strategy.cancel", "strategy.cancel_all",
}
SERIES_FUNCS = {
    "ta.pivothigh", "ta.pivotlow", "ta.ema", "ta.sma", "ta.rma", "ta.wma",
    "ta.atr", "ta.rsi", "ta.highest", "ta.lowest", "ta.crossover",
    "ta.crossunder", "ta.change", "ta.macd", "ta.bb", "ta.stoch",
    "ta.supertrend", "ta.dmi", "ta.barssince", "ta.valuewhen", "ta.sum",
}
TUPLE_BUILTINS = {"ta.bb": 3, "ta.macd": 4, "ta.stoch": 2, "ta.dmi": 3,
                  "ta.supertrend": 2, "ta.kc": 3, "ta.dc": 3}
NAMESPACES = {
    "ta", "math", "str", "array", "matrix", "map", "strategy", "request",
    "input", "color", "label", "line", "box", "table", "syminfo", "timeframe",
    "barstate", "xloc", "yloc", "size", "position", "alert", "currency",
    "plot", "display", "format", "scale", "barmerge", "session", "dayofweek",
    "runtime", "log", "chart", "ticker", "linefill", "polyline", "order",
    "extend", "font", "text", "location", "adjustment", "backadjustment",
    "earnings", "dividends", "splits", "settlement_as_close", "commission",
    "oca", "risk", "shape", "math_", "type", "method",
}
BUILTIN_VARS = {
    "hline", "shape", "location", "display", "plot", "barmerge", "xloc",
    "size", "position", "session", "format",
    "open", "high", "low", "close", "volume", "hl2", "hlc3", "ohlc4", "time",
    "time_close", "bar_index", "last_bar_index", "timenow", "na", "true",
    "false", "nz", "fixnan", "int", "float", "bool", "string", "year",
    "month", "day", "hour", "minute", "second", "weekofyear", "dayofmonth",
}
WORDS = {"if", "else", "for", "while", "switch", "var", "varip", "and", "or",
         "not", "true", "false", "na", "int", "float", "bool", "string",
         "color", "line", "label", "box", "table", "array", "matrix", "map",
         "series", "simple", "const", "type", "enum", "export", "method",
         "import", "to", "by", "in"}
TYPE_WORDS = {"int", "float", "bool", "string", "color", "line", "label",
              "box", "table", "linefill", "polyline"}


@dataclass
class Finding:
    line: int
    code: str
    severity: str
    message: str
    hint: str = ""

    def fmt(self) -> str:
        loc = f"{self.line:>5}" if self.line else "    -"
        s = f"{loc}  {self.severity:<5} {self.code:<17} {self.message}"
        if self.hint:
            s += f"\n{'':>6}       > {self.hint}"
        return s


@dataclass
class Report:
    path: str = ""
    n_lines: int = 0
    n_functions: int = 0
    n_global: int = 0
    findings: list = field(default_factory=list)

    def add(self, line, code, sev, msg, hint=""):
        self.findings.append(Finding(line, code, sev, msg, hint))

    def counts(self):
        c = defaultdict(int)
        for f in self.findings:
            c[f.severity] += 1
        return {k: c[k] for k in ("ERROR", "WARN", "INFO")}


# ── lexical helpers ──────────────────────────────────────────────────────

def strip_code(line: str) -> str:
    out, i, n = [], 0, len(line)
    while i < n:
        ch = line[i]
        if ch in "\"'":
            q, j = ch, i + 1
            while j < n and line[j] != q:
                j += 2 if line[j] == "\\" else 1
            out.append('""')
            i = j + 1
        elif line.startswith("//", i):
            break
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def depth_at(s: str, pos: int) -> int:
    d = 0
    for ch in s[:pos]:
        if ch in "([":
            d += 1
        elif ch in ")]":
            d -= 1
    return d


def top_level_split(s: str, sep: str = ","):
    """Split on `sep` outside brackets/strings."""
    parts, cur, d = [], [], 0
    for ch in s:
        if ch in "([":
            d += 1
        elif ch in ")]":
            d -= 1
        if ch == sep and d == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return parts


DECL_RE = re.compile(
    r"^\s*(?:var\s+|varip\s+)?(?:const\s+|simple\s+|series\s+)?"
    r"(?:(?:int|float|bool|string|color|line|label|box|table|linefill|"
    r"array<[^>]*>|matrix<[^>]*>|map<[^,>]*>|polyline|[A-Za-z_]\w*\[\])\s+)?"
    r"([A-Za-z_]\w*)\s*=(?!=)"
)
TUPLE_RE = re.compile(r"^\s*\[([^\]]+)\]\s*=\s*([\w.]+)\s*\(")
FUNC_RE = re.compile(r"^([A-Za-z_]\w*)\s*\(([^)]*)\)\s*=>")
# Pine forbids a return type on a user function: "float f(...) =>" fails with
# "'float' is not a valid method keyword". Parameter types are allowed.
RETTYPE_RE = re.compile(
    r"^(float|int|bool|string|color|void|line|label|box|table|array|matrix|map)\s+[A-Za-z_]\w*\s*\(")
FOR_RE = re.compile(r"\bfor\s+([A-Za-z_]\w*)\s*=")
# a line ending with one of these continues on the next line
CONT_ENDS = ("+", "-", "*", "/", "?", "and", "or", "==", "!=", ">=", "<=",
             ">", "<", "=>", ",")


def declarations(code: str):
    """Return list of (name) declared on this line (handles a, b = 1, 2)."""
    if not code.strip():
        return []
    m = TUPLE_RE.match(code)
    if m:
        d = depth_at(code, m.start())
        if d == 0:
            return [x.strip() for x in m.group(1).split(",")]
    names = []
    for part in top_level_split(code):
        if depth_at(code, code.find(part)) > 0:
            continue
        mm = DECL_RE.match(part)
        if mm:
            names.append(mm.group(1))
    return names


def read_identifiers(code: str, own_names=()):
    """Identifiers read on a line: named args and decl targets removed."""
    s = code
    # drop named arguments  name = ...
    s = re.sub(r"(?<![\w.])([A-Za-z_]\w*)\s*=(?!=)", " ", s)
    for nm in own_names:
        s = re.sub(rf"(?<![\w.]){re.escape(nm)}(?![\w.])", " ", s, count=1)
    out = []
    for m in re.finditer(r"(?<![\w.])([A-Za-z_]\w*)((?:\.[A-Za-z_]\w*)*)", s):
        head, tail = m.group(1), m.group(2)
        if head in WORDS or (head + tail) in WORDS:
            continue
        if head in NAMESPACES or head in BUILTIN_VARS:
            continue
        out.append(head + tail)
    return out


def indent_of(code_lines, i):
    """Indent of the next non-empty line after 1-based index i, or None."""
    for j in range(i, len(code_lines)):
        if code_lines[j].strip():
            r = code_lines[j]
            return len(r) - len(r.lstrip(" \t"))
    return None


# ── analysis ─────────────────────────────────────────────────────────────

def analyze(path: str, src: str) -> Report:
    rep = Report(path=path)
    raw = src.split("\n")
    rep.n_lines = len(raw)
    code = [strip_code(l) for l in raw]

    stack = []                     # (indent, kind, header)
    # logical statements: start line -> (joined code, continuation lines)
    stmt_start = [0] * len(code)
    depth_end = [0] * len(code)
    d = 0
    cur = 0
    for i, c in enumerate(code):
        if not c.strip() and not d:
            stmt_start[i] = i
            depth_end[i] = 0
            continue
        if not d:
            cur = i
        stmt_start[i] = cur
        d += c.count("(") - c.count(")") + c.count("[") - c.count("]")
        d = max(d, 0)
        depth_end[i] = d

    # continuation lines: inside an open bracket, or the previous line ends
    # with an operator / the line starts with one
    cont = [False] * len(code)
    for i in range(1, len(code)):
        prev = code[i - 1].rstrip()
        if not prev.strip():
            cont[i] = depth_end[i - 1] > 0     # blank/comment inside brackets
            continue
        prev_is_header = bool(FUNC_RE.match(prev.strip())) and \
            (len(code[i - 1]) - len(code[i - 1].lstrip())) == 0
        # word operators only count as continuation when they are standalone
        m_last = re.search(r"(\w+)$", prev)
        ends_word_op = bool(m_last) and m_last.group(1) in ("and", "or", "not")
        ends_sym = prev.endswith(("+", "-", "*", "/", "?", "==", "!=", ">=",
                                  "<=", ">", "<", ",", "=>"))
        ends_cont = ends_word_op or ends_sym
        cont[i] = (depth_end[i - 1] > 0) or (ends_cont and not prev_is_header)

    declared = {}                  # name -> (line, kind)
    funcs = []                     # [name, line, [ (line, code) ]]
    occ = defaultdict(list)        # name -> [lines read]
    calls = defaultdict(list)      # func name -> [lines called]

    for i, (r, c) in enumerate(zip(raw, code), start=1):
        if not c.strip():
            continue
        ind = len(r) - len(r.lstrip(" \t"))
        st = c.strip()

        if ind == 0:
            stack = []                      # a dedent to column 0 closes all blocks
            m = FUNC_RE.match(st)
            if m:
                rep.n_functions += 1
                declared[m.group(1)] = (i, "func")
                for p in m.group(2).split(","):
                    p = p.strip()
                    if not p:
                        continue
                    pn = p.split("=")[0].strip().split()[-1]
                    if pn and pn != "_":
                        declared.setdefault(pn, (i, "param"))
                funcs.append([m.group(1), i, []])
                # the function body frame must be on the stack before we skip
                # the generic block-opening logic below
                stack.append((0, "func", m.group(1)))
                if depth_end[i - 1] == 0:
                    continue
            rep.n_global += 1
        else:
            # innermost open block, tracked with an indent stack
            while stack and ind <= stack[-1][0]:
                stack.pop()
            owner = next((e[2] for e in reversed(stack) if e[1] == "func"), None)
            if owner:
                for f in funcs:
                    if f[0] == owner:
                        f[2].append((i, st))
                        break
            inside_parens = depth_end[i - 2] > 0 if i >= 2 else False
            if not inside_parens:
                if cont[i - 1]:
                    if ind % 4 == 0:
                        rep.add(i, "PINE-INDENT", "WARN",
                                f"wrapped line indented by {ind} (a multiple of 4)",
                                "outside () or [] a continuation line must NOT be "
                                "indented by a multiple of 4 — Pine reads that as "
                                "a new local block and the statement breaks.")


        # does this line open a block? (next non-empty line is more indented)
        nxt = indent_of(code, i)
        if nxt is not None and nxt > ind:
            kind = "func" if FUNC_RE.match(st) and ind == 0 else "block"
            stack.append((ind, kind, st.split("(")[0]))
        # a line inside a function that ENDS with an operator (`?`, `and`, `+`…)
        # opens a wrapped local block for the following, deeper-indented lines
        elif st.endswith(CONT_ENDS) and nxt is not None and nxt > ind:
            stack.append((ind, "block", "wrapped"))

        fm = FOR_RE.search(st)
        if fm:
            declared.setdefault(fm.group(1), (i, "loopvar"))

        names = declarations(c)
        for nm in names:
            if nm and nm not in WORDS:
                declared.setdefault(nm, (i, "single"))

        c_nocol = re.sub(r"#[0-9a-fA-F]{6,8}\b", " ", c)   # hexagonal colour literal
        for tok in read_identifiers(c_nocol, names):
            occ[tok].append(i)
            if tok in declared and declared[tok][1] == "func":
                calls[tok].append(i)

    # 1. undeclared
    for tok, lines in occ.items():
        if tok in declared or tok in TYPE_WORDS or tok in BUILTIN_VARS:
            continue
        if tok in GLOBAL_ONLY:
            continue
        if tok.startswith("_"):
            continue
        m = re.search(rf"(?<![\w.]){re.escape(tok)}\s*\(", src)
        if m and tok.split(".")[0] not in {"ta", "math", "str"} and \
                not re.match(r"^[a-z]+\.", tok):
            rep.add(lines[0], "PINE-UNKNOWNFN", "WARN",
                    f"'{tok}()' is called but not declared in this script",
                    "either a misspelled built-in or a helper that was never "
                    "written.")
            continue
        rep.add(lines[0], "PINE-UNDECL", "ERROR",
                f"'{tok}' read on line {lines[0]}, never declared "
                f"({len(lines)} read(s))",
                "TradingView: 'Undeclared identifier'.")

    # 2. textual order: nothing may read a name declared further down the file
    #    (Pine resolves identifiers in source order — UDF bodies AND global code).
    reported = set()
    for fname, fline, body in funcs:
        for ln, st in body:
            for tok in read_identifiers(st):
                if tok in declared and declared[tok][0] > ln:
                    reported.add((ln, tok))
                    rep.add(ln, "PINE-ORDER", "ERROR",
                            f"'{fname}()' reads '{tok}' declared later "
                            f"(line {declared[tok][0]})",
                            "Pine resolves names in textual order → "
                            "'Undeclared identifier'. Move the global above "
                            "the function.")
    for i, c in enumerate(code, start=1):
        st = c.strip()
        if not st or (len(raw[i - 1]) - len(raw[i - 1].lstrip())) != 0:
            continue                    # global scope only; locals are inside UDFs
        if FUNC_RE.match(st):
            continue
        lm = re.match(r"^(?:var\s+)?(?:float|int|bool|string|color|line|label|table|"
                      r"box|array<[^>]+>)?\s*\[?([A-Za-z_][\w, ]*)\]?\s*=(?!=)", st)
        own = set()
        if lm:
            own = {t.strip() for t in lm.group(1).split(",")}
        for tok in read_identifiers(c):
            if tok in own or (i, tok) in reported:
                continue
            if tok in declared and declared[tok][0] > i:
                rep.add(i, "PINE-ORDER", "ERROR",
                        f"global code reads '{tok}' declared later "
                        f"(line {declared[tok][0]})",
                        "Pine resolves names in textual order → "
                        "'Undeclared identifier'. Move the declaration above.")

    # 3. global-only calls inside a UDF
    for fname, fline, body in funcs:
        if not body:
            rep.add(fline, "PINE-TRIVIALFN", "INFO",
                    f"function '{fname}()' has an empty body")
        for ln, st in body:
            for call in GLOBAL_ONLY | STRATEGY_CALLS:
                if re.search(rf"(?<![\w.]){re.escape(call)}\s*\(", st):
                    rep.add(ln, "PINE-LOCALSCOPE", "ERROR",
                            f"{call}() inside UDF '{fname}()'",
                            "Pine forbids calls that must run in global scope "
                            "from a function body ('Cannot use ... in local "
                            "scope'). Compute the condition in the function, "
                            "call the order function at global scope.")

    # 4. series functions reachable only through a ternary / conditional
    for i, c in enumerate(code, start=1):
        if "?" in c and not c.lstrip().startswith("=>"):
            # A ta.* call INSIDE request.security() is evaluated in the other
            # timeframe's context and runs on every bar anyway, so the ternary
            # around the request does not starve its history. Not a finding.
            probe = c
            if "request.security" in c:
                m = probe.find("request.security")
                # drop the request(...) argument list before scanning
                depth, j = 0, probe.find("(", m)
                while j < len(probe):
                    if probe[j] == "(":
                        depth += 1
                    elif probe[j] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                probe = probe[:m] + probe[j + 1:]
            for fn in SERIES_FUNCS:
                if re.search(rf"(?<![\w.]){re.escape(fn)}\s*\(", probe):
                    rep.add(i, "PINE-SERIES-TERN", "WARN",
                            f"{fn}() inside a ternary",
                            "TV warns 'The function ... should be called on each "
                            "calculation for consistency'; the series history is "
                            "then incomplete. Compute unconditionally, gate later.")
    ta_funcs = {f[0] for f in funcs
                if any(re.search(rf"(?<![\w.]){re.escape(fn)}\s*\(", st)
                       for _, st in f[2] for fn in SERIES_FUNCS)}
    # find every call site of a ta.*-containing function and report the ones
    # that sit inside a local block (if/for/while/switch or a UDF body)
    call_lines = {i for i, c in enumerate(code, start=1)
                  if any(re.search(rf"(?<![\w.]){re.escape(fn)}\s*\(", c)
                         for fn in ta_funcs)}
    for ln in sorted(call_lines):
        ind = len(raw[ln - 1]) - len(raw[ln - 1].lstrip())
        if ind > 0:
            rep.add(ln, "PINE-SERIES-COND", "WARN",
                    f"ta.* helper called from a local block "
                    f"(indent {ind})",
                    "a ta.* series inside a conditional/UDF block only advances "
                    "on the bars where the block runs → inconsistent history.")

    # 5. dynamic history offsets
    dyn = re.compile(r"[A-Za-z_]\w*\s*\[\s*(?:bar_index\s*-|barsSince\w*|[a-zA-Z_]\w*(?:ix|Ix|Idx)\b)")
    for i, c in enumerate(code, start=1):
        for m in dyn.finditer(c):
            rep.add(i, "PINE-DYNINDEX", "WARN",
                    f"history reference with a runtime offset: {m.group(0).strip()}",
                    "may exceed max_bars_back → 'memory limits' runtime error. "
                    "Store the price when the event happens instead.")

    # 6. tuple arity
    for i, c in enumerate(code, start=1):
        m = TUPLE_RE.match(c)
        if m and m.group(2) in TUPLE_BUILTINS:
            n = len([x for x in m.group(1).split(",") if x.strip()])
            if n != TUPLE_BUILTINS[m.group(2)]:
                rep.add(i, "PINE-ARITY", "ERROR",
                        f"{m.group(2)}() returns {TUPLE_BUILTINS[m.group(2)]}, "
                        f"tuple has {n}")

    # 7. unused user functions / dead variables
    for nm, (ln, kind) in declared.items():
        if kind != "func":
            continue
        if not calls.get(nm):
            rep.add(ln, "PINE-DEADFUNC", "INFO",
                    f"function '{nm}()' is never called")
    for nm, (ln, kind) in declared.items():
        if kind in ("func", "param", "loopvar") or nm.startswith("_"):
            continue
        if not [x for x in occ.get(nm, []) if x != ln]:
            rep.add(ln, "PINE-DEADVAR", "INFO",
                    f"'{nm}' is declared but never read")

    # 8. drawing budget
    nl = sum(1 for c in code if re.search(r"(?<![\w.])line\.new\s*\(", c))
    nb = sum(1 for c in code if re.search(r"(?<![\w.])label\.new\s*\(", c))
    if nl or nb:
        rep.add(0, "PINE-BUDGET", "INFO",
                f"{nl} line.new() + {nb} label.new() call sites")

    # 9a. bracket balance per logical statement (start line + continuations)
    for st0 in sorted({stmt_start[i] + 1 for i, c in enumerate(code)
                       if c.strip()}):
        j = st0
        bal = 0
        while j <= len(code) and (j == st0 or depth_end[j - 2] > 0):
            bal += (code[j - 1].count("(") - code[j - 1].count(")")
                    + code[j - 1].count("[") - code[j - 1].count("]"))
            j += 1
        if bal != 0:
            rep.add(st0, "PINE-BRACKET", "ERROR",
                    f"statement starting here leaves brackets unbalanced ({bal:+d})",
                    "counted over its wrapped continuation lines; one missing "
                    "')' or ']' can swallow the rest of the block.")

    # 9a2. backslash line continuation — Pine v5 has no such feature
    for i, r in enumerate(raw, start=1):
        if r.rstrip().endswith("\\"):
            rep.add(i, "PINE-BACKSLASH", "ERROR",
                    "backslash at end of line",
                    "Pine v5 does not support '\\' line continuation; wrap the "
                    "expression in parentheses instead (TradingView: "
                    "\"no viable alternative at character '\\\\'\").")

    # 9a3. a wrapped (continuation) line must not sit at a 4-space boundary
    dd = 0
    for i, r in enumerate(raw, start=1):
        c = code[i - 1]
        if c.strip() and dd > 0:
            ind = len(r) - len(r.lstrip(" \t"))
            if ind % 4 == 0:
                rep.add(i, "PINE-CONTSCOPE", "ERROR",
                        f"wrapped line indented {ind} spaces (multiple of 4)",
                        "Pine reads a 4-space-aligned line as a new scope; "
                        "indent the wrapped part by 1-3 spaces (e.g. 5 or 9) "
                        "or move the trailing operator to the end of the line.")
        dd += (c.count("(") - c.count(")") + c.count("[") - c.count("]"))
        dd = max(dd, 0)

    # 9a4. tuple declaration in a local (indented, non-positional) scope
    for i, (r, c) in enumerate(zip(raw, code), start=1):
        if not c.strip():
            continue
        ind = len(r) - len(r.lstrip(" \t"))
        if ind > 0 and re.match(r"^\s*\[[^\]]+\]\s*=(?!=)", c):
            rep.add(i, "PINE-TUPLELOCAL", "ERROR",
                    "tuple declaration inside a local block",
                    "Pine v5 only allows '[a, b] = f(...)' in the global scope; "
                    "move the call to column 0 and use the results inside the block.")

    # 9a2b. a return type on a user function (hard compile error)
    for i, c in enumerate(code, start=1):
        if c.strip().startswith("//"):
            continue
        m = RETTYPE_RE.match(c.strip())
        if m and c.rstrip().endswith("=>"):
            rep.add(i, "PINE-RETTYPE", "ERROR",
                    f"user function declares a return type ('{m.group(1)}')",
                    "Pine only accepts types on the PARAMETERS. Write "
                    "'f_x(float a) =>' without the leading type.")

    # 9a3. re-declaration in the same block ("'x' is already defined")
    #   Pine refuses two declarations of one name inside the SAME block. A
    #   function body starts a fresh scope, and a block ends when a line comes
    #   back with a smaller indent. To keep false positives at zero this only
    #   fires when the two declarations share BOTH the indent and the parent
    #   block's indent — i.e. they are unambiguously siblings.
    #  The scope is GLOBAL here: in Pine a name declared at column 0 clashes with
    #  any later declaration of the same name at column 0, however many blank
    #  lines or statements sit between them. Keying the set by indent alone
    #  (the first version did) threw the record away every time the indent came
    #  back to 0, which is why the duplicate `drewMajL` shipped.
    globals_seen = set()
    BUILTIN_CONSTS = {"true", "false", "na", "var", "varip", "int", "float", "bool",
                      "string", "color", "line", "label", "box", "table", "array", "matrix", "map"}
    stack = []            # [(indent, name_set)]
    fn_depth = 0
    for i, c in enumerate(code, start=1):
        st = c.strip()
        if not st or st.startswith("//"):
            continue
        ind = len(c) - len(c.lstrip())
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)\s*=>", st) or st.endswith("=>"):
            fn_depth += 1
            stack = [(0, set())]
            continue
        # a global declaration is visible to every block below it
        if ind == 0 or not stack:
            while stack:
                stack.pop()
            stack.append((0, set()))
        else:
            while len(stack) > 1 and stack[-1][0] > ind:
                stack.pop()
            if stack[-1][0] < ind:
                stack.append((ind, set()))
        seen = globals_seen if ind == 0 else stack[-1][1]
        # A tuple declaration `[a, b] = f()` DECLARES a and b. Missing this is
        # how a real "already defined" slipped through once: the eight
        # `bool drewMajL = false` lines were flagged as normal declarations, the
        # `[drewMajL] = ...` lines looked like bare expressions, and the clash
        # between the two was invisible.
        mt = re.match(r"^\[([^\]]+)\]\s*=(?!=)", st)
        if mt:
            for nm in [x.strip() for x in mt.group(1).split(",")]:
                if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", nm):
                    continue
                if nm in seen:
                    rep.add(i, "PINE-REDECL", "ERROR",
                            f"'{nm}' is already defined in this scope (tuple declaration)",
                            "A tuple declaration declares its names; do not "
                            "pre-declare them above.")
                seen.add(nm)
            continue
        m = re.match(
            r"^(?:(?:var|varip)\s+)?(?:float|int|bool|string|color|line|label|box|table|"
            r"array<[^>]+>|matrix<[^>]+>|map<[^,>]+,[^>]+>|array|matrix|map)\s+"
            r"([A-Za-z_][A-Za-z0-9_]*)\s*(?::?=|$)", st)
        if not m:
            # an untyped `name = ...` also declares; `name := ...` does not
            m2 = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)", st)
            if not m2 or m2.group(1) in ("for", "if", "while"):
                continue
            name = m2.group(1)
            if name in seen:
                rep.add(i, "PINE-REDECL", "ERROR",
                        f"'{name}' is already defined in this scope",
                        "use ':=' to assign to an existing variable.")
            seen.add(name)
            continue
        name = m.group(1)
        if name in BUILTIN_CONSTS:
            continue
        if name in seen:
            rep.add(i, "PINE-REDECL", "ERROR",
                    f"'{name}' is already defined in this scope",
                    "rename it (v3.9f: the triple detector's p1/p2 variables "
                    "collided with the signal buffer's) or drop the type keyword "
                    "to assign instead of re-declare.")
        seen.add(name)

    # 9a3c. a BOX-DRAWING comment line whose leading `//` was left off.
    #   `───...` or `═══...` alone on a line is not valid Pine, but it also looks
    #   like a comment to a human skimming the file, so it survives review. This
    #   rule exists because it happened: a divider lost its `//` and the whole
    #   script failed to compile with a message that pointed at the next line.
    for i, c in enumerate(code, start=1):
        st = c.strip()
        if st.startswith("//"):
            continue
        if re.match(r"^[\u2500-\u257F\u2550-\u256C\u2501\u2500]{2,}$", st):
            rep.add(i, "PINE-BOXCHAR", "ERROR",
                    "a box-drawing line without a leading '//'",
                    "this is a comment divider that lost its slashes; Pine will "
                    "reject the whole script.")

    # 9a3b. `or` / `and` do NOT short-circuit in Pine, so a "guarded" last-element
    #   read still calls array.get() with index -1 and crashes at runtime.
    for i, c in enumerate(code, start=1):
        if c.strip().startswith("//"):
            continue
        for m in re.finditer(
                r"array\.get\(\s*(\w+)\s*,\s*array\.size\(\s*\1\s*\)\s*-\s*1\s*\)", c):
            # only the BRACE form ( `or array.get(...)` / `and array.get(...)` )
            # is unsafe; a ternary guards correctly and `if array.size(a) > 0`
            # outside the expression is a real fence.
            unsafe = re.search(r"(\bor\b|\band\b)[^()]*array\.get\(\s*" + m.group(1), c)
            if unsafe:
                rep.add(i, "PINE-LAZYOR", "ERROR",
                        f"guarded read of the last element of '{m.group(1)}' still evaluates",
                        "Pine does not short-circuit or/and, so array.get(a, size-1) runs "
                        "even when the array is empty and the index is -1. Move the size "
                        "test into a helper: f_lastI(a, -1).")

    # 9a4. empty-array loop ranges (runtime crash, not compile time)
    #   `for i = 0 to array.size(a) - 1` executes once with i = 0 even when the
    #   array is empty, and then array.get(a, 0) throws
    #   "Index 0 is out of bounds, array size is 0".
    def _guarded(idx, arr):
        """True when the loop at line idx sits inside `if array.size(arr) > 0`."""
        ind = len(code[idx - 1]) - len(code[idx - 1].lstrip())
        for j in range(idx - 2, -1, -1):
            ln = code[j]
            if not ln.strip() or ln.strip().startswith("//"):
                continue
            jind = len(ln) - len(ln.lstrip())
            if jind < ind:
                return bool(re.search(
                    rf"if\s+array\.size\(\s*{arr}\s*\)\s*(>\s*0|>=\s*1|!=\s*0)\b", ln))
        return False

    for i, c in enumerate(code, start=1):
        for m in re.finditer(r"\bfor\s+(\w+)\s*=\s*0\s+to\s+array\.size\(\s*(\w+)\s*\)\s*-\s*1\b", c):
            if _guarded(i, m.group(2)):
                continue
            rep.add(i, "PINE-EMPTYRANGE", "ERROR",
                    f"loop over '{m.group(2)}' can run on an empty array",
                    "guard it: for i = 0 to (array.size(" + m.group(2) +
                    ") > 0 ? array.size(" + m.group(2) + ") - 1 : -1)")

    # 9a5. style parameters are strings (line.style_*, label.style_*, hline.style_*)
    STY_BUILTIN = {
        "line.new": "style",
        "label.new": "style",
        "box.new": "style",
    }
    for i, c in enumerate(code, start=1):
        for fn, par in STY_BUILTIN.items():
            if not re.search(rf"(?<![\w.]){re.escape(fn)}\s*\(", c):
                continue
            m = re.search(rf"\b{par}\s*=\s*([A-Za-z_][\w.]*)\s*[,)]", c)
            if not m:
                continue
            val = m.group(1)
            # a literal such as line.style_solid is fine; a variable is only fine
            # if it was declared as a string
            if "." in val or val in ("na",):
                continue
            # the most recent declaration wins (a parameter can be re-declared
            # further down, e.g. inside a function signature)
            decls = list(re.finditer(
                rf"(?<![\w])(?:var\s+)?(int|string|float|bool)\s+{re.escape(val)}\b", src))
            decl = decls[0] if decls else None
            if decls:
                # prefer a declaration that comes before this line
                before = [d for d in decls if src.count("\n", 0, d.start()) < i]
                if before:
                    decl = before[-1]
            if decl and decl.group(1) != "string":
                rep.add(i, "PINE-STYLETYPE", "ERROR",
                        f"{fn}({par}=...) receives '{val}' declared as {decl.group(1)}",
                        "style arguments are strings in Pine v5 "
                        "(line.style_solid / label.style_label_up / hline.style_dashed).")

    # 8b. request.security look-ahead
    # TradingView's caution banner reacts to the PRESENCE of a lookahead
    # request. The classic mistake is to keep the call alive for a feature the
    # user has switched off, which shows a warning on a strategy that never
    # reads a future bar. The dangerous form is lookahead WITHOUT a [1] offset.
    for i, r in enumerate(raw, start=1):
        if r.lstrip().startswith("//"):
            continue
        if "request.security" not in r or "lookahead_on" not in r:
            continue
        # the requested expression: everything after the timeframe argument
        inner = r[r.find("request.security"):]
        parts = inner.split(",")
        expr = ",".join(parts[2:]) if len(parts) >= 3 else ""
        offset = bool(re.search(r"\[\s*\d+\s*\]", expr))
        gated = ("?" in r and (": na" in r or ":na" in r)) or r.lstrip().startswith(
            ("if ", "float ")) and "? " in r
        if not offset:
            rep.add(i, "PINE-LOOKAHEAD", "ERROR",
                    "request.security(lookahead_on) WITHOUT a [1] offset",
                    "This is a genuine future leak: historical bars see the "
                    "future price. Offset the expression by [1].")
        elif "?" not in r:
            rep.add(i, "PINE-LOOKAHEAD", "WARN",
                    "unconditional lookahead request",
                    "lookahead_on + [1] is the documented non-repainting form, "
                    "but TradingView raises the look-ahead caution banner "
                    "whenever the request exists. Gate it behind the switch "
                    "that consumes it:  x ? request.security(...) : na")
        else:
            rep.add(i, "PINE-LOOKAHEAD", "INFO",
                    "lookahead request, gated by a switch",
                    "offset by [1] and skipped when the feature is off.")

    # 9. duplicate input titles
    titles = defaultdict(list)
    for i, r in enumerate(raw, start=1):
        m = re.search(r'input\.\w+\([^,]+,\s*"([^"]+)"', r)
        if m:
            titles[m.group(1)].append(i)
    for t, ls in titles.items():
        if len(ls) > 1:
            rep.add(ls[0], "PINE-DUPINPUT", "INFO", f"input '{t}' × {len(ls)}")

    return rep


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    p = argv[1]
    rep = analyze(p, open(p, encoding="utf-8").read())
    if "--json" in argv:
        print(json.dumps({"path": rep.path, "lines": rep.n_lines,
                          "functions": rep.n_functions, "globals": rep.n_global,
                          "counts": rep.counts(),
                          "findings": [asdict(f) for f in rep.findings]},
                         ensure_ascii=False, indent=2))
    else:
        rank = {"ERROR": 0, "WARN": 1, "INFO": 2}
        for f in sorted(rep.findings, key=lambda x: (rank[x.severity], x.line)):
            print(f.fmt())
        c = rep.counts()
        print(f"\n{p}: {rep.n_lines} lines · {rep.n_functions} functions · "
              f"{rep.n_global} top-level statements")
        print(f"ERROR={c['ERROR']}  WARN={c['WARN']}  INFO={c['INFO']}")
    return 0 if rep.counts()["ERROR"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
