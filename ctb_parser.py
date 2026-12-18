#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AutoCAD Binary CTB Plot-Style Table Parser (PIA CTBVER1 / zlib).

Extracts lineweight tables and per-ACI pen assignments from Autodesk .ctb files
without requiring AutoCAD installed.

Author: Kun Li <vikenlep64@gmail.com>
License: MIT
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zlib
from pathlib import Path
from typing import Any


def decode_bytes(raw: bytes) -> str:
    """Decode text payload with graceful fallback across common encodings."""
    for enc in ("utf-8", "gb18030", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_ctb_bytes(raw: bytes) -> dict[str, Any]:
    """Parse an AutoCAD binary PIA CTBVER1 file into structured JSON."""
    zlib_idx = raw.find(b"x\x9c")
    if zlib_idx < 0:
        raise ValueError("Missing zlib stream signature (0x78 0x9C) in CTB file")

    header = decode_bytes(raw[:zlib_idx]).strip()
    text = decode_bytes(zlib.decompress(raw[zlib_idx:]))

    # Parse custom lineweight table (mm)
    lw_table: list[float] = []
    lw_section = re.search(
        r"custom_lineweight_table\{(.*?)\n\}", text, flags=re.DOTALL
    )
    if lw_section:
        for m in re.finditer(r"^\s*\d+=([0-9.]+)\s*$", lw_section.group(1), flags=re.MULTILINE):
            lw_table.append(float(m.group(1)))

    # Parse per-ACI pen settings inside aci_table
    aci_entries: list[dict[str, Any]] = []
    for block in re.finditer(r"\n\s*(\d+)\{\n(.*?)\n\s*\}", text, flags=re.DOTALL):
        idx = int(block.group(1))
        if idx > 255:
            continue
        body = block.group(2)

        def _get(key: str) -> str | None:
            m = re.search(rf"^\s*{re.escape(key)}=(.*)$", body, flags=re.MULTILINE)
            return m.group(1).strip().strip('"') if m else None

        lw_idx_s = _get("lineweight")
        lw_idx = int(lw_idx_s) if lw_idx_s and lw_idx_s.lstrip("-").isdigit() else None
        lw_mm = (
            lw_table[lw_idx]
            if lw_idx is not None and 0 <= lw_idx < len(lw_table)
            else None
        )
        color_s = _get("color")
        aci_entries.append(
            {
                "aci": idx + 1,
                "name": _get("name"),
                "plot_color": int(color_s) if color_s and color_s.lstrip("-").isdigit() else color_s,
                "lineweight_index": lw_idx,
                "lineweight_mm": lw_mm,
                "screening": int(_get("screening")) if (_get("screening") or "").isdigit() else None,
            }
        )

    key_pens = {
        f"ACI_{e['aci']}": e["lineweight_mm"]
        for e in aci_entries
        if e["aci"] in {1, 2, 3, 4, 5, 6, 7, 8, 9, 250, 251, 252, 253}
    }

    return {
        "header": header,
        "custom_lineweight_count": len(lw_table),
        "custom_lineweight_table_mm": lw_table,
        "aci_count": len(aci_entries),
        "key_aci_lineweights_mm": key_pens,
        "aci_entries": aci_entries,
    }


def parse_ctb_file(path: Path) -> dict[str, Any]:
    data = parse_ctb_bytes(path.read_bytes())
    data["file"] = str(path.name)
    return data


def format_markdown_summary(results: list[dict[str, Any]]) -> str:
    lines = [
        "| File | Header | Lineweights | Key ACI Pen Weights (mm) |",
        "| :--- | :--- | :---: | :--- |",
    ]
    for r in results:
        pens = ", ".join(
            f"{k}:{v}" for k, v in r.get("key_aci_lineweights_mm", {}).items() if v is not None
        )
        lines.append(
            f"| `{r['file']}` | `{r['header']}` | {r['custom_lineweight_count']} | {pens} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse AutoCAD binary .ctb plot style tables into JSON / Markdown."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to a .ctb file or directory containing .ctb files",
    )
    parser.add_argument(
        "--json",
        dest="json_out",
        default="",
        help="Optional output path to save full parsed JSON",
    )
    args = parser.parse_args(argv)

    target = Path(args.input)
    if not target.exists():
        print(f"Error: path not found: {target}", file=sys.stderr)
        return 1

    ctb_files = [target] if target.is_file() else sorted(target.rglob("*.ctb"))
    if not ctb_files:
        print(f"No .ctb files found under {target}", file=sys.stderr)
        return 1

    results: list[dict[str, Any]] = []
    for f in ctb_files:
        try:
            results.append(parse_ctb_file(f))
        except Exception as exc:
            print(f"Warning: skipped {f.name}: {exc}", file=sys.stderr)

    print(format_markdown_summary(results))

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nSaved full JSON report to: {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
