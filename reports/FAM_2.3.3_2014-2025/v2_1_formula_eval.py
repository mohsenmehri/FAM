"""Standalone exact-Excel-semantics OOXML formula evaluator for FAM_Audit_V2_1.xlsx.

Parses and evaluates 100% of <f> formulas directly from the saved .xlsx XML archive
using exact Decimal arithmetic and Excel's ROUND_HALF_UP (half-away-from-zero) rule.

IMPORTANT HONESTY NOTE:
This Python OOXML evaluator is an independent mathematical verifier of every saved formula
expression and its dependency graph. It is NOT Microsoft Excel or LibreOffice Calc.
When neither Excel nor LibreOffice is available to recalculate cached <v> values, the
external engine recalculation status MUST be reported as UNVERIFIED.
"""
from __future__ import annotations

import datetime as _dt
import re
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
import sys
from typing import Any

if sys.getrecursionlimit() < 25000:
    sys.setrecursionlimit(25000)

NS = {
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}

_EXCEL_EPOCH = _dt.date(1899, 12, 30)


def col_to_idx(col: str) -> int:
    n = 0
    for ch in col.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def idx_to_col(n: int) -> str:
    out = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(65 + rem))
    return "".join(reversed(out))


def _excel_round(val: Decimal, digits: int) -> Decimal:
    if digits >= 0:
        q = Decimal("1").scaleb(-digits)
        return val.quantize(q, rounding=ROUND_HALF_UP)
    factor = Decimal("10") ** (-digits)
    return (val / factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * factor


def _to_dec(v: Any) -> Decimal:
    if isinstance(v, Decimal):
        return v
    if isinstance(v, bool):
        return Decimal(1 if v else 0)
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, float):
        return Decimal(str(v))
    if v is None or v == "":
        return Decimal("0")
    if isinstance(v, str):
        try:
            return Decimal(v.strip())
        except InvalidOperation:
            raise ValueError(f"Cannot convert {v!r} to Decimal")
    raise ValueError(f"Unsupported numeric value: {v!r}")


def _is_num(v: Any) -> bool:
    return isinstance(v, (Decimal, int, float)) and not isinstance(v, bool)


def _match_criteria(cell_val: Any, crit: Any) -> bool:
    """Exact Excel criteria matching for COUNTIF/COUNTIFS/SUMIF/SUMIFS."""
    if isinstance(crit, str):
        for op in (">=", "<=", "<>", ">", "<", "="):
            if crit.startswith(op):
                rhs_s = crit[len(op):]
                try:
                    rhs_n = Decimal(rhs_s)
                    if not _is_num(cell_val):
                        if op == "<>":
                            return True
                        return False
                    lv = _to_dec(cell_val)
                    if op == ">=":
                        return lv >= rhs_n
                    if op == "<=":
                        return lv <= rhs_n
                    if op == "<>":
                        return lv != rhs_n
                    if op == ">":
                        return lv > rhs_n
                    if op == "<":
                        return lv < rhs_n
                    return lv == rhs_n
                except InvalidOperation:
                    ls = "" if cell_val is None else str(cell_val)
                    if op == "=":
                        return ls.lower() == rhs_s.lower()
                    if op == "<>":
                        return ls.lower() != rhs_s.lower()
                    return False
        if cell_val is None:
            return crit == ""
        if _is_num(cell_val):
            try:
                return _to_dec(cell_val) == Decimal(crit)
            except InvalidOperation:
                return False
        return str(cell_val).lower() == crit.lower()

    if _is_num(crit):
        if not _is_num(cell_val):
            return False
        return _to_dec(cell_val) == _to_dec(crit)

    return cell_val == crit


# ---------------------------------------------------------------------------
# Tokenizer & Recursive-Descent Parser for Excel Formulas
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(
    r"""
    (?P<WS>\s+)
    |(?P<STR>"(?:""|[^"])*")
    |(?P<QREF>'(?:''|[^'])*'!\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?)
    |(?P<REF>(?:[A-Za-z_][A-Za-z0-9_]*!)?\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?)
    |(?P<NUM>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
    |(?P<IDENT>[A-Za-z_][A-Za-z0-9_.]*)
    |(?P<OP><=|>=|<>|[+\-*/&=<>,()])
    """,
    re.VERBOSE,
)


def tokenize(expr: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    n = len(expr)
    while pos < n:
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            raise SyntaxError(f"Unexpected char at pos {pos} in formula {expr!r}: {expr[pos:pos+15]!r}")
        kind = m.lastgroup
        val = m.group()
        pos = m.end()
        if kind == "WS":
            continue
        tokens.append((kind, val))
    return tokens


_CELL_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")


def _parse_ref(token_val: str, default_sheet: str) -> tuple[str, tuple[int, int], tuple[int, int] | None]:
    if "!" in token_val:
        sh_part, ref_part = token_val.split("!", 1)
        if sh_part.startswith("'") and sh_part.endswith("'"):
            sheet = sh_part[1:-1].replace("''", "'")
        else:
            sheet = sh_part
    else:
        sheet = default_sheet
        ref_part = token_val
    if ":" in ref_part:
        a, b = ref_part.split(":", 1)
        ma, mb = _CELL_RE.match(a), _CELL_RE.match(b)
        if not ma or not mb:
            raise SyntaxError(f"Invalid range ref: {token_val}")
        return sheet, (int(ma.group(2)), col_to_idx(ma.group(1))), (int(mb.group(2)), col_to_idx(mb.group(1)))
    m = _CELL_RE.match(ref_part)
    if not m:
        raise SyntaxError(f"Invalid cell ref: {token_val}")
    return sheet, (int(m.group(2)), col_to_idx(m.group(1))), None


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]], sheet: str) -> None:
        self.toks = tokens
        self.pos = 0
        self.sheet = sheet

    def peek(self) -> tuple[str, str] | None:
        return self.toks[self.pos] if self.pos < len(self.toks) else None

    def eat(self, expected: str | None = None) -> tuple[str, str]:
        t = self.toks[self.pos]
        if expected is not None and t[1] != expected:
            raise SyntaxError(f"Expected {expected!r}, got {t}")
        self.pos += 1
        return t

    def parse(self) -> Any:
        node = self.parse_cmp()
        if self.pos != len(self.toks):
            raise SyntaxError(f"Trailing tokens: {self.toks[self.pos:]}")
        return node

    def parse_cmp(self) -> Any:
        left = self.parse_concat()
        while self.peek() and self.peek()[0] == "OP" and self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.eat()[1]
            right = self.parse_concat()
            left = ("binop", op, left, right)
        return left

    def parse_concat(self) -> Any:
        left = self.parse_add()
        while self.peek() and self.peek()[0] == "OP" and self.peek()[1] == "&":
            self.eat()
            right = self.parse_add()
            left = ("binop", "&", left, right)
        return left

    def parse_add(self) -> Any:
        left = self.parse_mul()
        while self.peek() and self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
            op = self.eat()[1]
            right = self.parse_mul()
            left = ("binop", op, left, right)
        return left

    def parse_mul(self) -> Any:
        left = self.parse_unary()
        while self.peek() and self.peek()[0] == "OP" and self.peek()[1] in ("*", "/"):
            op = self.eat()[1]
            right = self.parse_unary()
            left = ("binop", op, left, right)
        return left

    def parse_unary(self) -> Any:
        if self.peek() and self.peek()[0] == "OP" and self.peek()[1] in ("+", "-"):
            op = self.eat()[1]
            return ("unop", op, self.parse_unary())
        return self.parse_primary()

    def parse_primary(self) -> Any:
        t = self.peek()
        if t is None:
            raise SyntaxError("Unexpected end of formula")
        kind, val = t
        if kind == "NUM":
            self.eat()
            return ("num", Decimal(val))
        if kind == "STR":
            self.eat()
            return ("str", val[1:-1].replace('""', '"'))
        if kind in ("QREF", "REF"):
            self.eat()
            sh, p1, p2 = _parse_ref(val, self.sheet)
            if p2 is not None:
                return ("range", sh, p1, p2)
            return ("cell", sh, p1)
        if kind == "IDENT":
            self.eat()
            up = val.upper()
            if self.peek() and self.peek()[1] == "(":
                self.eat("(")
                args = []
                if self.peek() and self.peek()[1] != ")":
                    args.append(self.parse_cmp())
                    while self.peek() and self.peek()[1] == ",":
                        self.eat(",")
                        args.append(self.parse_cmp())
                self.eat(")")
                return ("call", up, args)
            if up == "TRUE":
                return ("bool", True)
            if up == "FALSE":
                return ("bool", False)
            raise SyntaxError(f"Unknown bare identifier {val!r}")
        if kind == "OP" and val == "(":
            self.eat("(")
            inner = self.parse_cmp()
            self.eat(")")
            return inner
        raise SyntaxError(f"Unexpected token {t}")


class WorkbookFormulaEvaluator:
    """Loads an .xlsx file directly from XML and evaluates 100% of formulas with exact Decimal semantics."""

    def __init__(self, xlsx_path: Path) -> None:
        self.xlsx_path = xlsx_path
        self.sheet_names: list[str] = []
        self.raw_values: dict[str, dict[tuple[int, int], Any]] = {}
        self.formulas: dict[str, dict[tuple[int, int], str]] = {}
        self._cache: dict[tuple[str, int, int], Any] = {}
        self._visiting: set[tuple[str, int, int]] = set()
        self._range_vals_cache: dict[tuple[str, int, int, int, int], list[Any]] = {}
        self._match_index_cache: dict[tuple[str, int, int, int, int], dict[Any, int]] = {}
        self._load_xlsx()

    def _load_xlsx(self) -> None:
        with zipfile.ZipFile(self.xlsx_path, "r") as zf:
            all_files = set(zf.namelist())
            wb_xml = ET.fromstring(zf.read("xl/workbook.xml"))
            rels_xml = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rel_map = {el.attrib["Id"]: el.attrib["Target"].lstrip("/") for el in rels_xml}

            sst: list[str] = []
            if "xl/sharedStrings.xml" in all_files:
                sst_xml = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in sst_xml.findall("s:si", NS):
                    sst.append("".join(t.text or "" for t in si.iter(f"{{{NS['s']}}}t")))

            for sh in wb_xml.findall(".//s:sheets/s:sheet", NS):
                sname = sh.attrib["name"]
                rid = sh.attrib[f"{{{NS['r']}}}id"]
                tgt = rel_map[rid]
                spath = tgt if tgt.startswith("xl/") else f"xl/{tgt}"
                self.sheet_names.append(sname)
                vals: dict[tuple[int, int], Any] = {}
                forms: dict[tuple[int, int], str] = {}

                root_s = ET.fromstring(zf.read(spath))
                for r_el in root_s.findall(".//s:sheetData/s:row", NS):
                    for c_el in r_el.findall("s:c", NS):
                        ref = c_el.attrib["r"]
                        col_s = "".join(ch for ch in ref if ch.isalpha())
                        row_n = int(ref[len(col_s):])
                        key = (row_n, col_to_idx(col_s))
                        f_el = c_el.find("s:f", NS)
                        v_el = c_el.find("s:v", NS)
                        is_el = c_el.find("s:is", NS)
                        ct = c_el.attrib.get("t", "n")
                        if f_el is not None:
                            forms[key] = (f_el.text or "").lstrip("=")
                        elif ct == "s" and v_el is not None:
                            vals[key] = sst[int(v_el.text)]
                        elif ct == "inlineStr" and is_el is not None:
                            vals[key] = "".join(x.text or "" for x in is_el.iter(f"{{{NS['s']}}}t"))
                        elif ct == "b" and v_el is not None:
                            vals[key] = v_el.text == "1"
                        elif ct == "e" and v_el is not None:
                            vals[key] = f"ERROR:{v_el.text}"
                        elif v_el is not None and v_el.text is not None:
                            # Clean IEEE-754 %.16g representation back to exact significant Decimal
                            # Excel stores 15 significant digits; str(float(txt)) strips 16th-digit IEEE noise!
                            raw_t = v_el.text
                            if "." in raw_t or "e" in raw_t.lower():
                                vals[key] = Decimal(str(float(raw_t)))
                            else:
                                vals[key] = Decimal(raw_t)
                self.raw_values[sname] = vals
                self.formulas[sname] = forms

    def get_cell(self, sheet: str, row: int, col: int) -> Any:
        ck = (sheet, row, col)
        if ck in self._cache:
            return self._cache[ck]
        if (row, col) in self.formulas[sheet]:
            if ck in self._visiting:
                raise RecursionError(f"Circular formula reference at {sheet}!{idx_to_col(col)}{row}")
            self._visiting.add(ck)
            try:
                expr = self.formulas[sheet][(row, col)]
                ast = _Parser(tokenize(expr), sheet).parse()
                res = self._eval_node(ast, array_mode=False)
                self._cache[ck] = res
                return res
            finally:
                self._visiting.remove(ck)
        return self.raw_values[sheet].get((row, col), None)

    def get_cell_ref(self, sheet: str, ref: str) -> Any:
        col_s = "".join(ch for ch in ref if ch.isalpha())
        row_n = int(ref[len(col_s):])
        return self.get_cell(sheet, row_n, col_to_idx(col_s))

    def _get_range_1d(self, sheet: str, p1: tuple[int, int], p2: tuple[int, int]) -> list[Any]:
        r1, c1 = min(p1[0], p2[0]), min(p1[1], p2[1])
        r2, c2 = max(p1[0], p2[0]), max(p1[1], p2[1])
        rk = (sheet, r1, c1, r2, c2)
        if rk in self._range_vals_cache:
            return self._range_vals_cache[rk]
        out: list[Any] = []
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                out.append(self.get_cell(sheet, r, c))
        self._range_vals_cache[rk] = out
        return out

    def _get_exact_match_map(self, sheet: str, p1: tuple[int, int], p2: tuple[int, int]) -> dict[Any, int]:
        r1, c1 = min(p1[0], p2[0]), min(p1[1], p2[1])
        r2, c2 = max(p1[0], p2[0]), max(p1[1], p2[1])
        rk = (sheet, r1, c1, r2, c2)
        if rk in self._match_index_cache:
            return self._match_index_cache[rk]
        vals = self._get_range_1d(sheet, p1, p2)
        mp: dict[Any, int] = {}
        for idx, v in enumerate(vals, 1):
            key = v.lower() if isinstance(v, str) else v
            if key not in mp:
                mp[key] = idx
        self._match_index_cache[rk] = mp
        return mp

    def _apply_binop(self, op: str, lv: Any, rv: Any) -> Any:
        if op == "&":
            ls = "" if lv is None else str(lv)
            rs = "" if rv is None else str(rv)
            return ls + rs
        if op in ("+", "-", "*", "/"):
            a, b = _to_dec(lv), _to_dec(rv)
            if op == "+":
                return a + b
            if op == "-":
                return a - b
            if op == "*":
                return a * b
            if b == 0:
                raise ZeroDivisionError("#DIV/0!")
            return a / b
        # Comparisons
        if _is_num(lv) and _is_num(rv):
            a, b = _to_dec(lv), _to_dec(rv)
        elif isinstance(lv, str) and isinstance(rv, str):
            a, b = lv.lower(), rv.lower()
        else:
            a, b = ("" if lv is None else lv), ("" if rv is None else rv)
        if op == "=":
            return a == b
        if op == "<>":
            return a != b
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
        raise ValueError(f"Unknown op {op}")

    def _eval_node(self, node: Any, array_mode: bool = False) -> Any:
        kind = node[0]
        if kind in ("num", "str", "bool"):
            return node[1]
        if kind == "cell":
            return self.get_cell(node[1], node[2][0], node[2][1])
        if kind == "range":
            return self._get_range_1d(node[1], node[2], node[3])
        if kind == "unop":
            v = self._eval_node(node[2], array_mode)
            if isinstance(v, list):
                return [-_to_dec(x) if node[1] == "-" else _to_dec(x) for x in v]
            return -_to_dec(v) if node[1] == "-" else _to_dec(v)
        if kind == "binop":
            _, op, ln, rn = node
            lv = self._eval_node(ln, array_mode)
            rv = self._eval_node(rn, array_mode)
            if isinstance(lv, list) or isinstance(rv, list):
                n = len(lv) if isinstance(lv, list) else len(rv)
                la = lv if isinstance(lv, list) else [lv] * n
                ra = rv if isinstance(rv, list) else [rv] * n
                return [self._apply_binop(op, x, y) for x, y in zip(la, ra)]
            return self._apply_binop(op, lv, rv)
        if kind == "call":
            return self._eval_call(node[1], node[2])
        raise ValueError(f"Unknown AST node: {node}")

    def _eval_call(self, fn: str, args: list[Any]) -> Any:
        if fn == "IF":
            cond = self._eval_node(args[0])
            if bool(cond):
                return self._eval_node(args[1])
            return self._eval_node(args[2]) if len(args) > 2 else False

        if fn == "ROUND":
            val = _to_dec(self._eval_node(args[0]))
            dig = int(_to_dec(self._eval_node(args[1])))
            return _excel_round(val, dig)

        if fn == "SUM":
            total = Decimal("0")
            for a in args:
                v = self._eval_node(a)
                if isinstance(v, list):
                    for x in v:
                        if _is_num(x):
                            total += _to_dec(x)
                elif _is_num(v):
                    total += _to_dec(v)
            return total

        if fn == "AVERAGE":
            nums: list[Decimal] = []
            for a in args:
                v = self._eval_node(a)
                if isinstance(v, list):
                    nums.extend(_to_dec(x) for x in v if _is_num(x))
                elif _is_num(v):
                    nums.append(_to_dec(v))
            if not nums:
                raise ZeroDivisionError("#DIV/0! in AVERAGE")
            return sum(nums, Decimal("0")) / Decimal(len(nums))

        if fn == "MIN":
            nums = []
            for a in args:
                v = self._eval_node(a)
                if isinstance(v, list):
                    nums.extend(_to_dec(x) for x in v if _is_num(x))
                elif _is_num(v):
                    nums.append(_to_dec(v))
            return min(nums) if nums else Decimal("0")

        if fn == "MAX":
            nums = []
            for a in args:
                v = self._eval_node(a)
                if isinstance(v, list):
                    nums.extend(_to_dec(x) for x in v if _is_num(x))
                elif _is_num(v):
                    nums.append(_to_dec(v))
            return max(nums) if nums else Decimal("0")

        if fn == "COUNTA":
            cnt = 0
            for a in args:
                v = self._eval_node(a)
                if isinstance(v, list):
                    cnt += sum(1 for x in v if x is not None and x != "")
                elif v is not None and v != "":
                    cnt += 1
            return Decimal(cnt)

        if fn == "COUNTIF":
            rng = self._eval_node(args[0])
            crit = self._eval_node(args[1])
            return Decimal(sum(1 for x in rng if _match_criteria(x, crit)))

        if fn == "COUNTIFS":
            pairs = [(self._eval_node(args[i]), self._eval_node(args[i + 1])) for i in range(0, len(args), 2)]
            n = len(pairs[0][0])
            cnt = 0
            for idx in range(n):
                if all(_match_criteria(rng[idx], crit) for rng, crit in pairs):
                    cnt += 1
            return Decimal(cnt)

        if fn == "SUMIF":
            crit_rng = self._eval_node(args[0])
            crit = self._eval_node(args[1])
            sum_rng = self._eval_node(args[2]) if len(args) > 2 else crit_rng
            total = Decimal("0")
            for cv, sv in zip(crit_rng, sum_rng):
                if _match_criteria(cv, crit) and _is_num(sv):
                    total += _to_dec(sv)
            return total

        if fn == "SUMIFS":
            sum_rng = self._eval_node(args[0])
            pairs = [(self._eval_node(args[i]), self._eval_node(args[i + 1])) for i in range(1, len(args), 2)]
            total = Decimal("0")
            for idx, sv in enumerate(sum_rng):
                if _is_num(sv) and all(_match_criteria(rng[idx], crit) for rng, crit in pairs):
                    total += _to_dec(sv)
            return total

        if fn == "SUMPRODUCT":
            arrays = [self._eval_node(a, array_mode=True) for a in args]
            n = len(arrays[0])
            total = Decimal("0")
            for idx in range(n):
                prod = Decimal("1")
                for arr in arrays:
                    v = arr[idx]
                    prod *= _to_dec(v) if (_is_num(v) or isinstance(v, bool)) else Decimal("0")
                total += prod
            return total

        if fn == "INDEX":
            rng = self._eval_node(args[0])
            pos = int(_to_dec(self._eval_node(args[1])))
            if pos < 1 or pos > len(rng):
                raise IndexError(f"INDEX out of bounds: {pos} (len={len(rng)})")
            return rng[pos - 1]

        if fn == "MATCH":
            val = self._eval_node(args[0])
            mtype = int(_to_dec(self._eval_node(args[2]))) if len(args) > 2 else 1
            if mtype != 0:
                raise NotImplementedError(f"MATCH type {mtype} not needed")
            rn = args[1]
            if rn[0] != "range":
                raise SyntaxError("MATCH expects range as 2nd argument")
            mp = self._get_exact_match_map(rn[1], rn[2], rn[3])
            key = val.lower() if isinstance(val, str) else val
            if key not in mp:
                raise KeyError(f"#N/A in MATCH({val!r})")
            return Decimal(mp[key])

        if fn == "DATE":
            y = int(_to_dec(self._eval_node(args[0])))
            m = int(_to_dec(self._eval_node(args[1])))
            d = int(_to_dec(self._eval_node(args[2])))
            return Decimal((_dt.date(y, m, d) - _EXCEL_EPOCH).days)

        if fn == "VALUE":
            s = str(self._eval_node(args[0])).strip()
            return Decimal(s)

        if fn == "LEFT":
            s = str(self._eval_node(args[0]))
            n = int(_to_dec(self._eval_node(args[1]))) if len(args) > 1 else 1
            return s[:n]

        if fn == "MID":
            s = str(self._eval_node(args[0]))
            start = int(_to_dec(self._eval_node(args[1])))
            n = int(_to_dec(self._eval_node(args[2])))
            return s[start - 1:start - 1 + n]

        raise NotImplementedError(f"Unsupported Excel function in evaluator: {fn}")

    def evaluate_all_formulas(self) -> dict[str, Any]:
        """Evaluate 100% of formulas in every sheet; returns exact counts & error list."""
        evaluated = 0
        per_sheet: dict[str, int] = {}
        eval_errors: list[str] = []
        # Evaluate data/dependency sheets bottom-up before summary/dashboard sheets
        ordered_sheets = [s for s in self.sheet_names if s != "داشبورد"]
        if "داشبورد" in self.sheet_names:
            ordered_sheets.append("داشبورد")
        for sname in ordered_sheets:
            fmap = self.formulas[sname]
            per_sheet[sname] = len(fmap)
            for (r, c), expr in sorted(fmap.items()):
                try:
                    self.get_cell(sname, r, c)
                    evaluated += 1
                except Exception as exc:  # noqa: BLE001
                    eval_errors.append(f"{sname}!{idx_to_col(c)}{r} (={expr}): {exc}")
        return {
            "total_formulas_evaluated": evaluated,
            "per_sheet_counts": {k: per_sheet[k] for k in self.sheet_names if per_sheet.get(k, 0) > 0},
            "error_count": len(eval_errors),
            "errors": eval_errors[:25],
        }
