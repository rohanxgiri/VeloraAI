"""Render stored return data as an internal summary or fixed PDF report."""

from io import BytesIO
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

SECTIONS = (
    ("Income and deductions", ("gross_salary", "salary_standard_deduction", "salary_taxable", "bank_interest",
                              "business_receipts", "business_fy_cash", "business_qualifying_receipts",
                              "presumptive_income", "gross_total_income", "deductions_claimed", "deductions_allowed",
                              "taxable_income")),
    ("Tax and relief", ("slab_tax", "section_87a_rebate", "section_87a_marginal_relief", "tax_after_rebate", "surcharge",
                       "cess", "gross_tax_liability", "section_89_amount", "net_tax_liability")),
    ("Payments and balance", ("credit_tds", "credit_tcs", "credit_advance_tax", "credit_self_assessment_tax",
                             "interest_234a", "interest_234b", "interest_234c", "fee_234f", "total_tax_credits",
                             "tax_plus_interest_fees", "tax_payable", "refund")),
)


def report_identity(record: dict) -> str:
    fields = record["fields"]
    display = fields.get("self_verification_name", {}).get("value") or fields["last_name"]["value"]
    pan = fields["pan"]["value"]
    return f"{display or 'Taxpayer details pending'} | PAN ending {pan[-4:] if pan else 'unconfirmed'}"


def report_status(state: dict) -> str:
    if state.get("finalization"):
        suffix = " (superseded)" if state["stale"] else ""
        return "Finalized internal return report" + suffix
    return "Provisional internal return report"


def report_values(record: dict):
    fields = record["fields"]
    for title, keys in SECTIONS:
        if title == "Income and deductions":
            keys = (*keys, *(name for name in fields if name.startswith("allowed_")))
        rows = []
        for key in keys:
            field = fields.get(key)
            if field is None:
                continue
            value = ("INR " + field["value"] if field["value"] is not None
                     else field["state"].replace("_", " ").title())
            rows.append((field["label"], value))
        yield title, rows


def source_references(record: dict):
    seen = set()
    for item in record["statutory_sources"]:
        url = item["url"]
        if url not in seen:
            seen.add(url)
            yield item.get("id") or item.get("rule_id", "Official source"), url


def summary_text(record: dict, state: dict, version: int) -> str:
    fields, versions = record["fields"], record["versions"]
    lines = [report_status(state), report_identity(record),
             f"{record['form']} | Assessment year {record['assessment_year']} | Draft version {version}",
             f"CA review {state['status'].replace('_', ' ').lower()}",
             f"Tax regime {fields['regime']['value']} | Section {fields['filing_section']['value']}",
             f"Financial profile {versions['financial_version']} | Computation {versions['computation_version']}"]
    for name, rows in report_values(record):
        lines.extend(["", name, *(f"{label}  {value}" for label, value in rows)])
    lines += ["", "Validation", *(f"{item['severity']}  {item['message']}" for item in record["validation"]["findings"])]
    lines += ["", "Official sources", *(f"{key}  {url}" for key, url in source_references(record))]
    return "\n".join(lines) + "\n"


def render_pdf(record: dict, state: dict, version: int) -> bytes:
    """A finalized report is reproducible even after a newer draft supersedes it."""
    target = BytesIO()
    doc = SimpleDocTemplate(target, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=43, bottomMargin=40,
                            title=f"Velora AI {record['form']} internal computation report", author="Velora AI",
                            invariant=True)
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#14263a")
    styles["Heading2"].textColor = colors.HexColor("#14263a")
    flow = []

    def paragraph(text, style="BodyText"):
        flow.append(Paragraph(escape(str(text)), styles[style]))

    def table(rows, widths=(334, 164)):
        grid = Table([[Paragraph(escape(str(label)), styles["BodyText"]),
                       Paragraph(escape(str(value)), styles["BodyText"])] for label, value in rows],
                     colWidths=widths, hAlign="LEFT")
        grid.setStyle(TableStyle([("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                                  ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#f0f4f6")]),
                                  ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flow.append(grid)

    fields, versions = record["fields"], record["versions"]
    archived = bool(state.get("finalization"))
    paragraph(report_status(state), "Title")
    paragraph(report_identity(record))
    paragraph(f"{record['form']} | AY {record['assessment_year']} | Return draft {version}")
    flow.append(Spacer(1, 8))
    heading = [
        ("CA review", "Finalized | superseded" if archived and state["stale"]
         else "Finalized" if archived else state["status"].replace("_", " ").title()),
        ("Tax regime", fields["regime"]["value"]),
        ("Filing section and date used", f"{fields['filing_section']['value']} | {fields['calculation_filing_date']['value']}"),
        ("Financial profile and computation", f"v{versions['financial_version']} | v{versions['computation_version']}"),
        ("Computation reference", versions["computation_id"]),
        ("Statutory and mapping versions", f"{versions['tax_rules_version']} | {record['mapping_version']}"),
    ]
    for key in ("business_regime_history", "business_regime_action", "form_10iea_date"):
        if key in fields:
            heading.append((fields[key]["label"], fields[key]["value"]))
    for key, label in (("approval", "CA approval"), ("finalization", "CA finalization")):
        if event := state.get(key):
            heading.append((label, event["created_at"]))
    table(heading)
    for title, rows in report_values(record):
        paragraph(title, "Heading2")
        table(rows)
    paragraph("Tax bands applied", "Heading2")
    slabs = record["computation"]["tax"]["slabs"]
    if slabs:
        table([(f"INR {band['taxable_at_rate']} at {band['percent']}%", f"INR {band['tax']}") for band in slabs])
    else:
        paragraph("No taxable amount fell into a slab.")
    paragraph("Validation and review", "Heading2")
    if state["stale"]:
        paragraph("This version is superseded. Use the case workspace to obtain the current return.")
    for item in record["validation"]["findings"]:
        acknowledged = item["id"] in state["acknowledged_findings"]
        prefix = "Acknowledged review" if acknowledged else item["severity"].title()
        paragraph(f"{prefix} | {item['message']}")
    paragraph("Evidence references", "Heading2")
    evidence = state.get("report_evidence")
    if evidence is None:
        paragraph("Evidence verification was not rechecked for this report.")
    elif not evidence:
        paragraph("No document references are attached to this draft.")
    for item in evidence or []:
        locator = item["document_id"] or "unavailable document"
        page_label = f" | page {', '.join(map(str, item['pages']))}" if item["pages"] else ""
        field_label = f" | {item['field']}" if item["field"] else ""
        paragraph(f"Document {locator} | revision {item['revision']} | {item['status']}{page_label}{field_label}")
    paragraph("Statutory and form sources", "Heading2")
    for key, url in source_references(record):
        flow.append(Paragraph(f"<link href={quoteattr(url)} color='#13456a'>{escape(key)}</link>", styles["BodyText"]))

    def footer(canvas, page):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#48596a"))
        canvas.drawString(42, 24, "Velora AI | Synthetic development | Assess freshness in the case workspace")
        canvas.drawRightString(A4[0] - 42, 24, str(page.page))
        canvas.restoreState()

    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return target.getvalue()
