#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Headless AutoCAD Core Console (accoreconsole.exe) Read-Only DWG Auditor.

Runs pure-ASCII inline AutoLISP inside a temporary .scr script (avoiding
SECURELOAD external .lsp prompts and never altering global AutoCAD settings)
to audit entity distribution, Layer-0 stray geometry, ByLayer compliance,
INSUNITS, and block definitions.

Author: Kun Li <vikenlep64@gmail.com>
License: MIT
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def lsp_str(s: str) -> str:
    """Escape a string into an ASCII-safe AutoLISP literal using \\U+XXXX."""
    out: list[str] = []
    for ch in s:
        code = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif code < 128:
            out.append(ch)
        else:
            out.append(f"\\U+{code:04X}")
    return '"' + "".join(out) + '"'


def decode_console_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16-le", errors="replace")
    for enc in ("utf-8", "gb18030", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def decode_autocad_u_escapes(s: str) -> str:
    return re.sub(
        r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s
    )


def build_inspect_scr(dump_path: Path) -> str:
    """Generate a single-line pure-ASCII AutoLISP audit script ending with _.QUIT _Y."""
    dump_fwd = dump_path.resolve().as_posix()
    expr = (
        f'(progn '
        f'(setq fp (open {lsp_str(dump_fwd)} "w")) '
        f'(write-line (strcat "INSUNITS=" (itoa (getvar "INSUNITS"))) fp) '
        f'(setq lay (tblnext "LAYER" T)) '
        f'(while lay '
        f'(write-line (strcat "LAYER|" (cdr (assoc 2 lay)) "|" (itoa (cdr (assoc 62 lay)))) fp) '
        f'(setq lay (tblnext "LAYER"))) '
        f'(setq blk (tblnext "BLOCK" T)) '
        f'(while blk '
        f'(if (/= (substr (cdr (assoc 2 blk)) 1 1) "*") '
        f'(write-line (strcat "BLOCK|" (cdr (assoc 2 blk))) fp)) '
        f'(setq blk (tblnext "BLOCK"))) '
        f'(setq ss (ssget "X" (list (cons 410 "Model")))) '
        f'(if ss (progn (setq i 0) (while (< i (sslength ss)) '
        f'(setq ed (entget (ssname ss i))) '
        f'(setq et (cdr (assoc 0 ed))) '
        f'(setq ly (cdr (assoc 8 ed))) '
        f'(setq co (if (assoc 62 ed) (itoa (cdr (assoc 62 ed))) "ByLayer")) '
        f'(setq tx (if (assoc 1 ed) (cdr (assoc 1 ed)) "")) '
        f'(write-line (strcat "ENT|" et "|" ly "|" co "|" tx) fp) '
        f'(setq i (1+ i))))) '
        f'(close fp) (princ))'
    )
    return "\n".join([expr, "_.QUIT _Y", ""])


def run_accore(
    accore_exe: Path,
    dwg_path: Path,
    scr_path: Path,
    timeout_sec: int = 45,
) -> str:
    cmd = [str(accore_exe), "/i", str(dwg_path), "/s", str(scr_path)]
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout_sec,
    )
    stdout = decode_console_bytes(proc.stdout)
    stderr = decode_console_bytes(proc.stderr)
    if proc.returncode != 0:
        raise RuntimeError(
            f"accoreconsole exited with code {proc.returncode}:\n{stdout[-800:]}\n{stderr[-400:]}"
        )
    return stdout


def parse_inspect_dump(dump_path: Path, dwg_path: Path) -> dict[str, Any]:
    lines = dump_path.read_text(encoding="utf-8", errors="replace").splitlines()
    insunits = None
    layers: dict[str, int] = {}
    blocks: list[str] = []
    entity_types: Counter[str] = Counter()
    entity_layers: Counter[str] = Counter()
    non_bylayer_entities: list[dict[str, str]] = []
    text_values: list[str] = []

    for line in lines:
        if line.startswith("INSUNITS="):
            insunits = int(line.split("=", 1)[1])
        elif line.startswith("LAYER|"):
            _, name, col = line.split("|", 2)
            layers[decode_autocad_u_escapes(name)] = int(col)
        elif line.startswith("BLOCK|"):
            _, bname = line.split("|", 1)
            blocks.append(decode_autocad_u_escapes(bname))
        elif line.startswith("ENT|"):
            _, et, ly, co, tx = line.split("|", 4)
            ly_dec = decode_autocad_u_escapes(ly)
            entity_types[et] += 1
            entity_layers[ly_dec] += 1
            if co != "ByLayer":
                non_bylayer_entities.append({"type": et, "layer": ly_dec, "color": co})
            if tx.strip():
                text_values.append(decode_autocad_u_escapes(tx.strip()))

    layer0_count = entity_layers.get("0", 0)
    status = "pass" if (layer0_count == 0 and len(non_bylayer_entities) == 0) else "warn"

    return {
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "dwg": dwg_path.name,
        "status": status,
        "insunits": insunits,
        "total_modelspace_entities": sum(entity_types.values()),
        "entity_types": dict(entity_types),
        "entity_layers": dict(entity_layers),
        "defined_layers": layers,
        "defined_blocks": blocks,
        "layer0_entity_count": layer0_count,
        "non_bylayer_count": len(non_bylayer_entities),
        "non_bylayer_samples": non_bylayer_entities[:20],
        "text_entity_count": len(text_values),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only headless AutoCAD Core Console DWG hygiene auditor."
    )
    parser.add_argument("--dwg", required=True, help="Path to target .dwg file")
    parser.add_argument(
        "--accore",
        default=os.environ.get("ACCORE_EXE", ""),
        help="Path to accoreconsole.exe (or set ACCORE_EXE env var)",
    )
    parser.add_argument(
        "--out",
        default="",
        help="Optional output JSON report path",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=45,
        help="Hard subprocess timeout in seconds (default: 45)",
    )
    args = parser.parse_args(argv)

    dwg_path = Path(args.dwg).resolve()
    accore_exe = Path(args.accore) if args.accore else None
    if not dwg_path.is_file():
        print(f"Error: DWG file not found: {dwg_path}", file=sys.stderr)
        return 1
    if not accore_exe or not accore_exe.is_file():
        print(
            "Error: accoreconsole.exe not found. Pass --accore <path> or set ACCORE_EXE.",
            file=sys.stderr,
        )
        return 1

    with tempfile.TemporaryDirectory(prefix="dwg_audit_") as td:
        tmp = Path(td)
        dump_path = tmp / "dump.txt"
        scr_path = tmp / "audit.scr"
        scr_path.write_text(build_inspect_scr(dump_path), encoding="ascii")

        run_accore(accore_exe, dwg_path, scr_path, timeout_sec=args.timeout)
        if not dump_path.is_file():
            print("Error: audit script completed without writing dump.txt", file=sys.stderr)
            return 1
        report = parse_inspect_dump(dump_path, dwg_path)

    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
