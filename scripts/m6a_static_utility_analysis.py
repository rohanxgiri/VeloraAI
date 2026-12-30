"""Static compatibility analysis of the official AY 2026-27 Excel utilities. Nothing is executed.

Reads the v1.2 ITR-1 and ITR-4 workbooks as files: workbook XML for formulas, and the VBA
project (MS-CFB container, MS-OVBA compression) for module source. Then compares the M6A
synthetic candidates with what the import routines read and what the workbook formulas would
derive. This is evidence for review, not a utility round trip. Macros are never run.

Usage:
  python -I scripts/m6a_static_utility_analysis.py OFFICIAL_DIR CANDIDATE_DIR OUTPUT.json [REPORT.md]
OFFICIAL_DIR holds ITR1_AY_26-27_V1.2.xlsm and ITR4_AY_26-27_V1.2.xlsm (see the source register).
"""

import hashlib
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

D = Decimal
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
WORKBOOKS = {"ITR-1": "ITR1_AY_26-27_V1.2.xlsm", "ITR-4": "ITR4_AY_26-27_V1.2.xlsm"}
CANDIDATES = {"ITR1_SALARY_INTEREST": "ITR-1", "ITR4_44AD": "ITR-4", "ITR4_44ADA": "ITR-4"}
TAX_CELLS = ("IncD.TotalIncome", "IncD.TotalTaxPayable", "IncD.Rebate87A", "IncD.TaxPayableOnRebate",
             "IncD.EducationCess", "IncD.GrossTaxLiability", "IncD.NetTaxLiability", "IncD.TotTaxPlusIntrstPay",
             "IncD.BalTaxPayable", "IncD.RefundDue", "IncD.IntrstPayUs234A", "IncD.IntrstPayUs234B",
             "IncD.IntrstPayUs234C", "IncD.IntrstPayUs234F")


# ---------------------------------------------------------------- VBA extraction (read only)
def cfb_streams(data: bytes) -> dict[str, bytes]:
    if data[:8] != bytes.fromhex("D0CF11E0A1B11AE1"):
        raise ValueError("vbaProject.bin is not a compound file")
    sector_shift, mini_shift = struct.unpack_from("<HH", data, 0x1E)
    ssz, msz = 1 << sector_shift, 1 << mini_shift
    n_fat, first_dir, _, cutoff, first_minifat, n_minifat, first_difat, n_difat = struct.unpack_from("<8I", data, 0x2C)
    difat = list(struct.unpack_from("<109I", data, 0x4C))
    sector = lambda i: data[(i + 1) * ssz:(i + 2) * ssz]
    nxt = first_difat
    for _ in range(n_difat):
        block = struct.unpack(f"<{ssz // 4}I", sector(nxt))
        difat.extend(block[:-1])
        nxt = block[-1]
    fat = [entry for s in difat[:n_fat] for entry in struct.unpack(f"<{ssz // 4}I", sector(s))]

    def chain(start, table):
        out, i, seen = [], start, set()
        while i < 0xFFFFFFFA and i not in seen:
            seen.add(i)
            out.append(i)
            i = table[i]
        return out

    read = lambda start: b"".join(sector(i) for i in chain(start, fat))
    directory = read(first_dir)
    entries = []
    for off in range(0, len(directory), 128):
        e = directory[off:off + 128]
        length = struct.unpack_from("<H", e, 64)[0]
        left, right, child = struct.unpack_from("<III", e, 68)
        start, size = struct.unpack_from("<IQ", e, 116)
        entries.append({"name": e[:max(length - 2, 0)].decode("utf-16le", "replace"), "type": e[66],
                        "left": left, "right": right, "child": child, "start": start, "size": size})
    ministream = read(entries[0]["start"])
    minifat = []
    if n_minifat:
        raw = read(first_minifat)
        minifat = list(struct.unpack(f"<{len(raw) // 4}I", raw))

    def content(e):
        if e["size"] < cutoff:
            return b"".join(ministream[i * msz:(i + 1) * msz] for i in chain(e["start"], minifat))[:e["size"]]
        return read(e["start"])[:e["size"]]

    streams = {}

    def walk(index, prefix):
        if index == 0xFFFFFFFF or index >= len(entries):
            return
        e = entries[index]
        walk(e["left"], prefix)
        walk(e["right"], prefix)
        path = f"{prefix}/{e['name']}" if prefix else e["name"]
        if e["type"] == 2:
            streams[path] = content(e)
        elif e["type"] in (1, 5):
            walk(e["child"], path if e["type"] == 1 else "")

    walk(0, "")
    return streams


def decompress(buf: bytes) -> bytes:
    if buf[:1] != b"\x01":
        raise ValueError("not an MS-OVBA compressed container")
    out, pos = bytearray(), 1
    while pos < len(buf):
        header = struct.unpack_from("<H", buf, pos)[0]
        pos += 2
        end = min(pos + (header & 0x0FFF) + 1, len(buf))
        if not header & 0x8000:
            out += buf[pos:pos + 4096]
            pos += 4096
            continue
        start = len(out)
        while pos < end:
            flags = buf[pos]
            pos += 1
            for bit in range(8):
                if pos >= end:
                    break
                if not flags >> bit & 1:
                    out.append(buf[pos])
                    pos += 1
                    continue
                token = struct.unpack_from("<H", buf, pos)[0]
                pos += 2
                bits = max((len(out) - start - 1).bit_length(), 4)
                offset, length = (token >> (16 - bits)) + 1, (token & (0xFFFF >> bits)) + 3
                for _ in range(length):
                    out.append(out[-offset])
    return bytes(out)


def vba_modules(workbook: Path) -> dict[str, str]:
    with zipfile.ZipFile(workbook) as z:
        streams = cfb_streams(z.read("xl/vbaProject.bin"))
    prefix = next(p.rsplit("/", 1)[0] for p in streams if p.endswith("/dir"))
    directory = decompress(streams[f"{prefix}/dir"])
    pos, name, modules = 0, None, {}
    while pos + 6 <= len(directory):
        rid, size = struct.unpack_from("<HI", directory, pos)
        if rid == 0x0009:  # PROJECTVERSION: the size field is fixed and the body is six bytes
            pos += 12
            continue
        body = directory[pos + 6:pos + 6 + size]
        pos += 6 + size
        if rid == 0x001A:  # MODULESTREAMNAME
            name = body.decode("latin-1")
        elif rid == 0x0031 and name:  # MODULEOFFSET
            offset = struct.unpack("<I", body)[0]
            modules[name] = decompress(streams[f"{prefix}/{name}"][offset:]).decode("cp1252", "replace")
            name = None
    return modules


# ---------------------------------------------------------------- import coverage
TOKEN = re.compile(r'\(\s*("([^"]*)"|[A-Za-z_][\w.]*(?:\s*[-+]\s*\d+)?|\d+)\s*\)')
CHAIN = re.compile(r'\b([A-Za-z_]\w*)((?:\(\s*(?:"[^"]*"|[A-Za-z_][\w.]*(?:\s*[-+]\s*\d+)?|\d+)\s*\))+)')
SET = re.compile(r'^\s*Set\s+([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)((?:\(.*?\))+)\s*$', re.I)
EACH = re.compile(r'^\s*For\s+Each\s+([A-Za-z_]\w*)\s+In\s+([A-Za-z_]\w*)((?:\(.*?\))*)\s*$', re.I)
ROUTINE = re.compile(r'^\s*(?:Public\s+|Private\s+)?(?:Sub|Function)\s+(\w+)', re.I)
END = re.compile(r'^\s*End\s+(?:Sub|Function)\b', re.I)


def tokens(chain: str) -> list[str]:
    return [m.group(2) if m.group(2) is not None else "[*]" for m in TOKEN.finditer(chain)]


def import_reads(modules: dict[str, str]) -> dict[tuple, list]:
    """JSON paths read inside Import* routines, with module, line and whether the line is active."""
    reads = {}
    for module, source in sorted(modules.items()):
        routine, aliases = None, {}
        for number, raw in enumerate(source.splitlines(), 1):
            stripped = raw.strip()
            commented = stripped.startswith("'") or stripped.lower().startswith("rem ")
            line = stripped.lstrip("'").strip() if commented else raw
            if not commented and (m := ROUTINE.match(line)):
                routine, aliases = m.group(1), {}
                continue
            if not commented and END.match(line):
                routine = None
                continue
            if not routine or not routine.lower().startswith("import"):
                continue
            for pattern, element in ((SET, False), (EACH, True)):
                m = pattern.match(line)
                if m and not commented:
                    base = aliases.get(m.group(2), [] if m.group(2).lower() == "jsonobject" else None)
                    if base is not None:
                        aliases[m.group(1)] = base + tokens(m.group(3) or "") + (["[*]"] if element else [])
            for m in CHAIN.finditer(line):
                name = m.group(1)
                base = [] if name.lower() == "jsonobject" else aliases.get(name)
                if base is None:
                    continue
                path = base + tokens(m.group(2))
                if path[:1] == ["ITR"]:
                    reads.setdefault(tuple(path), []).append((module, number, not commented))
    return reads


def leaves(node, prefix=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from leaves(value, prefix + (key,))
    elif isinstance(node, list):
        for value in node:
            yield from leaves(value, prefix + ("[*]",))
    else:
        yield prefix, node


def coverage(reads: dict, document: dict) -> dict:
    rows, counts = [], {}
    for path, value in leaves(document):
        hits = reads.get(path, [])
        status = ("IMPORTED" if any(active for *_, active in hits) else "COMMENTED_OUT" if hits else "NOT_REFERENCED")
        counts[status] = counts.get(status, 0) + 1
        rows.append({"path": "/" + "/".join(path), "value": value, "import_status": status,
                     "references": sorted({f"{m}:{n}" for m, n, active in hits if active or status == "COMMENTED_OUT"})[:3]})
    return {"counts": counts, "fields": rows}


# ---------------------------------------------------------------- workbook formulas
def named_cells(workbook: Path, names) -> dict:
    with zipfile.ZipFile(workbook) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        sheets = {s.get("name"): "xl/" + rels[s.get(f"{{{NS['r']}}}id")].removeprefix("/xl/")
                  for s in wb.find("m:sheets", NS)}
        defined = {d.get("name"): d.text for d in wb.find("m:definedNames", NS)}
        unlocked = {i for i, xf in enumerate(ET.fromstring(z.read("xl/styles.xml")).find("m:cellXfs", NS))
                    if (p := xf.find("m:protection", NS)) is not None and p.get("locked") == "0"}
        parsed, out = {}, {}
        for name in names:
            m = re.match(r"'?(.+?)'?!\$?([A-Z]+)\$?(\d+)$", defined.get(name) or "")
            if not m:
                out[name] = None
                continue
            part = sheets[m.group(1)]
            parsed.setdefault(part, ET.fromstring(z.read(part)))
            cell = parsed[part].find(f".//m:c[@r='{m.group(2)}{m.group(3)}']", NS)
            formula = cell.find("m:f", NS) if cell is not None else None
            out[name] = {"cell": defined[name], "formula": formula.text if formula is not None else None,
                         "locked": cell is None or int(cell.get("s", "0")) not in unlocked}
    return out


def excel_round(value: Decimal, digits: int = 0) -> Decimal:
    sign = -1 if value < 0 else 1
    return sign * abs(value).quantize(D(1).scaleb(-digits), rounding=ROUND_HALF_UP)


def vba_round(value: float) -> int:
    """VBA Round(x, 0) on a Double: round half to even on the binary value (as Python's round)."""
    return round(value)


def itr1_macro_slab(total_income: int) -> int:
    """New-regime slab tax as the ITR-1 v1.2 macro computes it (Double arithmetic, VBA Round)."""
    bands = ((400_000, 800_000, 0.05, 0), (800_000, 1_200_000, 0.1, 20_000), (1_200_000, 1_600_000, 0.15, 60_000),
             (1_600_000, 2_000_000, 0.2, 120_000), (2_000_000, 2_400_000, 0.25, 200_000), (2_400_000, None, 0.3, 300_000))
    if total_income <= 400_000:
        return 0
    for floor, ceiling, rate, base in bands:
        if ceiling is None or total_income <= ceiling:
            return vba_round((total_income - floor) * rate + base)
    raise AssertionError


def itr4_formula_slab(total_income: int) -> int:
    """New-regime slab tax as ITR-4 TaxCalc!E10:E15 computes it: six 5% layers, each ROUND(x, 0)."""
    return int(sum(excel_round(max(D(0), D(total_income) - floor) * D("0.05"))
                   for floor in (400_000, 800_000, 1_200_000, 1_600_000, 2_000_000, 2_400_000)))


def statutory_slab(total_income: int) -> Decimal:
    tax, previous = D(0), D(400_000)
    for ceiling, rate in ((800_000, "0.05"), (1_200_000, "0.10"), (1_600_000, "0.15"), (2_000_000, "0.20"),
                          (2_400_000, "0.25"), (None, "0.30")):
        top = D(total_income) if ceiling is None else min(D(total_income), D(ceiling))
        if top > previous:
            tax += (top - previous) * D(rate)
        if ceiling is None or total_income <= ceiling:
            break
        previous = D(ceiling)
    return tax


def replay(form: str, document: dict) -> dict:
    """Derive the tax chain from GrossTotIncome with the v1.2 formulas as read (new regime, individual)."""
    body = document["ITR"][form.replace("-", "")]
    income = body["ITR1_IncomeDeductions" if form == "ITR-1" else "IncomeDeductions"]
    tax = body["ITR1_TaxComputation" if form == "ITR-1" else "TaxComputation"]
    paid = D(body["TaxPaid"]["TaxesPaid"]["TotalTaxesPaid"])
    via = D(income.get("UsrDeductUndChapVIA", {}).get("TotalChapVIADeductions", 0))
    total = excel_round(max(D(0), D(income["GrossTotIncome"]) - via), -1)
    slab = D(itr1_macro_slab(int(total)) if form == "ITR-1" else itr4_formula_slab(int(total)))
    if total <= 1_200_000:
        rebate = min(slab, D(60_000))
    else:
        rebate = slab - (total - 1_200_000) if slab > total - 1_200_000 else D(0)
    after = excel_round(slab - rebate)
    cess = excel_round(after * D("0.04"))
    gross = excel_round(after + cess)
    s89 = D(tax.get("Section89", 0))
    net = excel_round(max(gross - s89, D(0)))
    interest = tax["IntrstPay"]
    charges = sum(D(interest.get(key, 0)) for key in ("IntrstPayUs234A", "IntrstPayUs234B", "IntrstPayUs234C",
                                                      "LateFilingFee234F"))
    due = (gross + charges - s89) if form == "ITR-1" else (net + charges)
    predicted = {"TotalIncome": total, "TotalTaxPayable": slab, "Rebate87A": rebate, "TaxPayableOnRebate": after,
                 "EducationCess": cess, "GrossTaxLiability": gross, "NetTaxLiability": net, "TotTaxPlusIntrstPay": due,
                 "BalTaxPayable": excel_round(max(D(0), due - paid), -1),
                 "RefundDue": excel_round(max(D(0), paid - due), -1)}
    actual = {"TotalIncome": income["TotalIncome"], **{k: tax[k] for k in tax if k in predicted},
              "BalTaxPayable": body["TaxPaid"]["BalTaxPayable"], "RefundDue": body["Refund"]["RefundDue"]}
    rows = [{"field": key, "velora": actual.get(key), "workbook_formula_prediction": int(value),
             "agrees": actual.get(key) == int(value)} for key, value in predicted.items()]
    return {"scope": "tax chain from GrossTotIncome, new regime, interest taken from the candidate", "fields": rows,
            "all_agree": all(row["agrees"] for row in rows)}


# ---------------------------------------------------------------- identity, digest, metadata
ACTIVE_ID = re.compile(r'^\s*(?:get)?(SWCreatedBy|JSONCreatedBy|SWVersionNo|IntermediaryCity)\s*=\s*"([^"]*)"', re.I)


def identity(modules: dict[str, str]) -> dict:
    active, historical = {}, set()
    for module, source in modules.items():
        for line in source.splitlines():
            stripped = line.strip()
            historical.update(re.findall(r"SW9\d{7}", stripped))
            if not stripped.startswith("'") and (m := ACTIVE_ID.match(stripped)):
                active.setdefault(m.group(1), set()).add(m.group(2))
    text = "\n".join(line for source in modules.values() for line in source.splitlines() if not line.strip().startswith("'"))
    return {
        "active_values": {key: sorted(values) for key, values in sorted(active.items())},
        "software_ids_seen_including_comments": sorted(historical),
        "digest_placeholder_written_before_hashing": bool(re.search(r'Digest\s*=\s*"-"', text)),
        "digest_computed_with_embedded_key_hmac_sha256": bool(re.search(r"HMACSHA256A?\s*\(", text)),
        "import_reads_creation_info": any(p[2:3] == ("CreationInfo",) for p in import_reads(modules)),
    }


def sensitivity() -> list[dict]:
    rows = []
    for total in (812_350, 812_360, 1_212_350, 1_250_000, 1_652_370, 2_412_390, 412_350, 412_370):
        statute = statutory_slab(total)
        rows.append({"total_income": total, "statutory_slab_tax": format(statute, ".2f"),
                     "itr1_macro": itr1_macro_slab(total), "itr4_formula": itr4_formula_slab(total)})
    return rows


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


DERIVED = {
    "TotalChapVIADeductions": "Total derived by the workbook.",
    "TotalIncome": "Derived: ROUND(MAX(0, GrossTotIncome - TotalChapVIADeductions), -1).",
    "GrossTotIncome": "Derived by the workbook from the income heads.",
    "GrossTotIncomeIncLTCG112A": "Derived by the workbook from the income heads.",
    "NetSalary": "Derived by the workbook from gross salary and exempt allowances.",
    "IncomeFromSal": "Derived by the workbook after Section 16 deductions.",
    "IncomeFromBusinessProf": "Derived from Schedule BP.",
    "TotalIncomeChargeableUnHP": "Derived by the workbook (no house property declared).",
    "TotPersumptiveInc44AD": "Derived from the 6% and 8% components.",
    "TotalTDSonSalaries": "Derived as the sum of TDSonSalary rows.",
    "Rebate87A": "Workbook formula.", "TaxPayableOnRebate": "Workbook formula.", "EducationCess": "Workbook formula.",
    "GrossTaxLiability": "Workbook formula.", "NetTaxLiability": "Workbook formula.", "TotalIntrstPay": "Workbook total.",
    "TotTaxPlusIntrstPay": "Workbook formula.", "TotalTaxesPaid": "Workbook total.", "BalTaxPayable": "Workbook formula.",
    "RefundDue": "Workbook formula.",
}


def note(path: str) -> str:
    segments = path.strip("/").split("/")
    last, parent = segments[-1], segments[-2] if len(segments) > 1 else ""
    if parent.startswith("Form_ITR"):
        return "Form header. Written by the utility's own JSON generator, not imported."
    if parent == "DeductUndChapVIA" and last != "TotalChapVIADeductions":
        return "System-allowed deduction. The import reads the claimed amount (UsrDeductUndChapVIA) and the workbook derives this."
    if parent == "UsrDeductUndChapVIA" and last != "TotalChapVIADeductions":
        return "Claimed amount read only in commented-out code. The workbook takes it from its own schedule. Confirm manually."
    return DERIVED.get(last, "Not traced statically. Check this field manually in the utility.")


def markdown(result: dict) -> str:
    lines = ["# M6A utility field-level discrepancy report (static)", "",
             "Generated by `scripts/m6a_static_utility_analysis.py` from the official v1.2 workbooks and the M6A synthetic "
             "candidates. **Static analysis, not a round trip.** No official code was executed. A field that the import "
             "does not read is not a defect in itself: the workbook derives it. The formula replay predicts the value "
             "the workbook would derive.", ""]
    for scenario, item in result["scenarios"].items():
        counts = item["import_coverage"]["counts"]
        lines += [f"## {scenario} ({item['form']})", "",
                  f"Candidate `{item['candidate']}`, SHA-256 `{item['candidate_sha256']}`.", "",
                  f"- Imported by an active line: {counts.get('IMPORTED', 0)}",
                  f"- Read only by commented-out import code: {counts.get('COMMENTED_OUT', 0)}",
                  f"- Not read by the import: {counts.get('NOT_REFERENCED', 0)}", "",
                  "### Formula replay of the tax chain", "",
                  "| Field | Velora | Workbook formula prediction | Agrees |", "| --- | ---: | ---: | --- |"]
        lines += [f"| `{r['field']}` | {r['velora']} | {r['workbook_formula_prediction']} | {'Yes' if r['agrees'] else '**No**'} |"
                  for r in item["formula_replay"]["fields"]]
        lines += ["", "### Fields the import does not take from the candidate", "",
                  "| Path | Velora value | Import status | Expected handling |", "| --- | --- | --- | --- |"]
        for row in item["import_coverage"]["fields"]:
            if row["import_status"] == "IMPORTED":
                continue
            value = str(row["value"]).replace("|", "\\|")
            lines.append(f"| `{row['path']}` | {value} | {row['import_status']} | {note(row['path'])} |")
        lines.append("")
    lines += ["## Slab tax rounding sensitivity", "",
              "New regime. Incomes are multiples of ten as Section 288A requires.", "",
              "| Total income | Statutory slab tax | ITR-1 macro (VBA Round) | ITR-4 formula (layered ROUND) |",
              "| ---: | ---: | ---: | ---: |"]
    lines += [f"| {r['total_income']} | {r['statutory_slab_tax']} | {r['itr1_macro']} | {r['itr4_formula']} |"
              for r in result["slab_rounding_sensitivity"]]
    return "\n".join(lines) + "\n"


def main(official: str, candidates: str, output: str, report: str | None = None) -> None:
    official_dir, candidate_dir = Path(official), Path(candidates)
    result = {"analysis": "STATIC_ONLY_NOT_A_ROUND_TRIP", "executed_official_code": False, "workbooks": {}, "scenarios": {}}
    modules = {}
    for form, name in WORKBOOKS.items():
        path = official_dir / name
        modules[form] = vba_modules(path)
        with zipfile.ZipFile(path) as z:
            signed = any("vbaProjectSignature" in item for item in z.namelist())
        result["workbooks"][form] = {"file": name, "sha256": sha256(path), "vba_modules": len(modules[form]),
                                     "vba_project_signed": signed, "identity": identity(modules[form]),
                                     "tax_cells": named_cells(path, TAX_CELLS)}
    reads = {form: import_reads(mods) for form, mods in modules.items()}
    for scenario, form in CANDIDATES.items():
        path = candidate_dir / f"{scenario}.candidate.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        result["scenarios"][scenario] = {"form": form, "candidate": path.name, "candidate_sha256": sha256(path),
                                         "import_coverage": coverage(reads[form], document),
                                         "formula_replay": replay(form, document)}
    result["slab_rounding_sensitivity"] = sensitivity()
    Path(output).write_bytes((json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    if report:
        Path(report).write_bytes(markdown(result).encode("utf-8"))
    for scenario, item in result["scenarios"].items():
        print(scenario, item["import_coverage"]["counts"], "formula replay agrees:", item["formula_replay"]["all_agree"])


if __name__ == "__main__":
    main(*sys.argv[1:5])
