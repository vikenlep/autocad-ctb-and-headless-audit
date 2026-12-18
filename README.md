# AutoCAD Binary CTB Parser & Headless DWG Auditor

Zero-dependency Python tooling for **CAD standards QA**, **plot-style auditing**, and **automated DWG hygiene inspection** without manual GUI clicks.

Built from real-world commercial interior & architectural CAD auditing workflows (indexed across 11,981 DWGs and 78 binary `.ctb` plot-style files).

---

## Included Tools

### 1. `ctb_parser.py` — Binary PIA `CTBVER1` Plot-Style Parser
Autodesk `.ctb` plot-style tables store pen weights inside a proprietary `PIAFILEVERSION_2.0,CTBVER1` header followed by a `zlib`-compressed text stream. `ctb_parser.py` decodes `.ctb` files natively in pure Python (no AutoCAD installation required):
- Extracts `custom_lineweight_table` (mm)
- Maps all 256 ACI colors (`aci_table`) to physical plot widths & screening
- Outputs clean Markdown tables and full structured JSON

```bash
python ctb_parser.py --input path/to/plot_styles/ --json ctb_report.json
```

### 2. `dwg_headless_audit.py` — Headless `accoreconsole.exe` DWG Hygiene Auditor
Runs a read-only, pure-ASCII inline AutoLISP inspection script inside AutoCAD Core Console (`accoreconsole.exe`) with hard subprocess timeouts and `stdin=DEVNULL` protection:
- Audits `INSUNITS`, defined layers, and block definitions
- Counts ModelSpace entities by type and layer
- Flags **stray Layer `0` geometry** (`layer0_entity_count`)
- Flags **non-ByLayer entity overrides** (`non_bylayer_count`)
- Never triggers `SECURELOAD` prompts (inline ASCII `.scr`) and always exits cleanly via `_.QUIT _Y`

```bash
python dwg_headless_audit.py --dwg sample_plan.dwg --accore "C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe" --out audit.json
```

---

## Running Unit Tests

```bash
python -m unittest discover -s tests -v
```

---

## Author & Freelance Services

**Kun Li** — AutoCAD Drafting Specialist & CAD Automation Engineer  
- Portfolio: [https://vikenlep.github.io](https://vikenlep.github.io)  
- Email: `vikenlep64@gmail.com`  
- License: [MIT](LICENSE)
