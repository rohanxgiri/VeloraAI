"""Render a validated ``ReportInput`` as an A4 PDF with ReportLab (no network, no paid services).

Rules this renderer keeps:
* It prints the amounts it is given and nothing else: no totals, differences or estimates.
* An unknown amount prints as "Not available".
* It writes nothing to logs, and PDF metadata carries no name, PAN or amount.
* Output is byte-for-byte reproducible for identical input (ReportLab invariant mode; the
  timestamp printed is the caller-supplied ``meta.generated_at``).
"""

from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)

from ..money import format_inr
from .contract import Line, ReportInput

INK, MUTED, RULE, SHADE = colors.HexColor("#1F2328"), colors.HexColor("#59636E"), colors.HexColor("#D0D7DE"), colors.HexColor("#F6F8FA")
REVIEW_TEXT = {
    "NOT_REVIEWED": "Not yet reviewed by the assigned CA.",
    "AWAITING_CA_REVIEW": "Awaiting review by the assigned CA.",
    "CHANGES_REQUESTED": "The assigned CA requested corrections.",
    "APPROVED": "Approved by the assigned CA.",
    "FINALIZED": "Approved and finalized by the assigned CA.",
    "STALE": "Inputs changed after this draft was prepared. The draft must be regenerated and reviewed again.",
}
EVIDENCE_STATUS = {"CA_VERIFIED": "CA verified", "SUPERSEDED": "Superseded", "PENDING": "Pending"}
LABELS = {"NEW": "New regime (Section 115BAC)", "OLD": "Old regime", "INDIVIDUAL": "Individual", "HUF": "HUF",
          "RESIDENT_NON_LLP_FIRM": "Firm (other than LLP)", "RESIDENT_ORDINARILY_RESIDENT": "Resident and ordinarily resident",
          "UNDER_60": "Below 60 years", "60_TO_79": "60 to 79 years", "80_PLUS": "80 years or more"}


class _Fonts:
    def __init__(self, font_path: str | None, bold_path: str | None):
        self.regular, self.bold, self.symbol = "Helvetica", "Helvetica-Bold", "INR "
        if font_path:
            face = TTFont("VeloraReport", font_path)
            pdfmetrics.registerFont(face)
            pdfmetrics.registerFont(TTFont("VeloraReport-Bold", bold_path or font_path))
            self.regular, self.bold = "VeloraReport", "VeloraReport-Bold"
            if 0x20B9 in face.face.charToGlyph:
                self.symbol = "\u20b9"


def _numbered_canvas(report: ReportInput, fonts: _Fonts):
    status = report.meta.status

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self._chrome(total)
                super().showPage()
            super().save()

        def _chrome(self, total: int):
            width, height = A4
            self.setFont(fonts.regular, 7.5)
            self.setFillColor(MUTED)
            self.drawString(18 * mm, height - 12 * mm, "Velora \u00b7 Income-tax return summary")
            tag = f"{report.return_form} \u00b7 AY {report.taxpayer.assessment_year} \u00b7 "
            tag += f"DRAFT v{report.meta.draft_version}" if status == "DRAFT" else f"FINAL v{report.meta.draft_version}"
            self.drawRightString(width - 18 * mm, height - 12 * mm, tag)
            self.setStrokeColor(RULE)
            self.line(18 * mm, height - 14 * mm, width - 18 * mm, height - 14 * mm)
            self.line(18 * mm, 14 * mm, width - 18 * mm, 14 * mm)
            self.drawString(18 * mm, 9.5 * mm, f"Report {report.meta.report_id} \u00b7 generated "
                            f"{report.meta.generated_at.strftime('%d %b %Y %H:%M')} \u00b7 "
                            f"ruleset {report.meta.ruleset_version}")
            self.drawRightString(width - 18 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total}")

    return NumberedCanvas


def _watermark(report: ReportInput, fonts: _Fonts):
    def draw(canvas, _doc):
        if report.meta.status != "DRAFT":
            return
        canvas.saveState()
        canvas.setFillColor(colors.Color(0.55, 0.55, 0.55, alpha=0.2))
        canvas.setFont(fonts.bold, 54)
        canvas.translate(A4[0] / 2, A4[1] / 2)
        canvas.rotate(35)
        canvas.drawCentredString(0, 0, "DRAFT \u2013 NOT FOR FILING")
        canvas.restoreState()
    return draw


def _styles(fonts: _Fonts) -> dict:
    base = ParagraphStyle("base", fontName=fonts.regular, fontSize=9, leading=12, textColor=INK)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.8, leading=10, textColor=MUTED),
        "title": ParagraphStyle("title", parent=base, fontName=fonts.bold, fontSize=16, leading=20, spaceAfter=2),
        "h2": ParagraphStyle("h2", parent=base, fontName=fonts.bold, fontSize=10.5, leading=14, spaceBefore=10, spaceAfter=4),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.4, leading=10.5),
        "cellb": ParagraphStyle("cellb", parent=base, fontName=fonts.bold, fontSize=8.4, leading=10.5),
        "num": ParagraphStyle("num", parent=base, fontSize=8.4, leading=10.5, alignment=TA_RIGHT),
        "numb": ParagraphStyle("numb", parent=base, fontName=fonts.bold, fontSize=8.4, leading=10.5, alignment=TA_RIGHT),
        "banner": ParagraphStyle("banner", parent=base, fontSize=8.8, leading=11.5),
        "big": ParagraphStyle("big", parent=base, fontName=fonts.bold, fontSize=13, leading=16),
    }


def _p(text, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _grid(rows, widths, header=True) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), SHADE), ("LINEBELOW", (0, 0), (-1, 0), 0.8, MUTED)]
    table.setStyle(TableStyle(commands))
    return table


def _amount(value, fonts: _Fonts) -> str:
    return format_inr(value, symbol=fonts.symbol)


def _line_table(lines: list[Line], s: dict, fonts: _Fonts) -> Table:
    rows = [[_p("Item", s["cellb"]), _p("Amount", s["numb"]), _p("Refs", s["cellb"]), _p("Note", s["cellb"])]]
    for line in lines:
        label, num = (s["cellb"], s["numb"]) if line.emphasis else (s["cell"], s["num"])
        refs = ", ".join([*line.evidence_refs, *line.citation_ids]) or "\u2013"
        rows.append([_p(line.label, label), _p(_amount(line.amount, fonts), num), _p(refs, s["small"]),
                     _p(line.note or "", s["small"])])
    return _grid(rows, [62 * mm, 33 * mm, 28 * mm, 51 * mm])


def _story(report: ReportInput, s: dict, fonts: _Fonts) -> list:
    meta, payer, review = report.meta, report.taxpayer, report.review
    story = [_p("Income-tax return summary", s["title"]),
             _p(f"{report.return_form} \u00b7 Assessment year {payer.assessment_year} "
                f"(financial year {payer.financial_year})", s["small"]), Spacer(1, 6)]
    if meta.status == "DRAFT":
        banner = (f"DRAFT version {meta.draft_version}. Prepared for review by the assigned CA. This is not an "
                  "official return, not an acknowledgement and not for filing.")
        if meta.supersedes_draft_version:
            banner += f" It supersedes draft version {meta.supersedes_draft_version}."
    else:
        banner = (f"FINAL version {meta.draft_version}. Approved by {review.reviewer_label} on "
                  f"{review.reviewed_at.strftime('%d %b %Y')}. This is an internal summary. The official return "
                  "is the return filed on the e-filing portal and its acknowledgement.")
    box = Table([[_p(banner, s["banner"])]], colWidths=[174 * mm])
    box.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.9, INK if meta.status == "FINAL" else MUTED),
                             ("BACKGROUND", (0, 0), (-1, -1), SHADE), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [box, Spacer(1, 4)]

    regime = LABELS[report.regime] + (f" \u2013 {report.regime_basis}" if report.regime_basis else "")
    facts = [("Taxpayer", payer.display_name), ("PAN", report.masked_pan),
             ("Taxpayer type", LABELS[payer.taxpayer_type]), ("Residential status", LABELS[payer.residential_status]),
             ("Age category", LABELS.get(payer.age_category, "Not applicable")), ("Return form", report.return_form),
             ("Tax regime", regime), ("Section 139(1) due date", report.filing_due_date.strftime("%d %b %Y")),
             ("Draft version", str(meta.draft_version)),
             ("Computation version", str(meta.computation_version) if meta.computation_version else "Not available"),
             ("Ruleset", meta.ruleset_version), ("Return mapping", meta.mapping_version or "Not available"),
             ("Official schema", meta.official_schema or "Not available")]
    story += [_p("Taxpayer and return", s["h2"]),
              _grid([[_p(k, s["cellb"]), _p(v, s["cell"])] for k, v in facts], [50 * mm, 124 * mm], header=False)]

    number = iter(range(1, 20))

    def heading(text):
        return _p(f"{next(number)}. {text}", s["h2"])

    story += [heading("Income"), _line_table(report.income, s, fonts)]
    if report.presumptive:
        story += [heading(f"Presumptive income under Section {report.presumptive.scheme}"),
                  _line_table(report.presumptive.lines, s, fonts)]
    story += [heading("Deductions and exemptions"),
              _line_table(report.deductions, s, fonts) if report.deductions else _p("None reported.", s["cell"])]
    story += [heading("Tax computation"), _line_table(report.tax, s, fonts)]
    story += [heading("Taxes paid"),
              _line_table(report.payments, s, fonts) if report.payments else _p("None reported.", s["cell"])]

    outcome = [[_p("Tax payable", s["cell"]), _p(_amount(report.outcome.tax_payable, fonts), s["big"])],
               [_p("Refund due", s["cell"]), _p(_amount(report.outcome.refund, fonts), s["big"])]]
    story += [KeepTogether([heading("Liability or refund"),
                            _grid(outcome, [50 * mm, 124 * mm], header=False)])]

    story.append(heading("Findings"))
    if report.findings:
        rows = [[_p(h, s["cellb"]) for h in ("Severity", "Code", "Finding", "Rule", "CA")]]
        for item in report.findings:
            rows.append([_p(item.severity.title(), s["cellb" if item.severity == "BLOCKING" else "cell"]),
                         _p(item.code, s["small"]), _p(item.message, s["cell"]), _p(item.rule_ref or "\u2013", s["small"]),
                         _p("Acknowledged" if item.acknowledged_by_ca else "\u2013", s["small"])])
        story.append(_grid(rows, [19 * mm, 40 * mm, 73 * mm, 20 * mm, 22 * mm]))
    else:
        story.append(_p("No findings were reported.", s["cell"]))

    story.append(heading("Evidence"))
    if report.evidence:
        rows = [[_p(h, s["cellb"]) for h in ("Ref", "Document", "Type", "Revision", "Page", "Status")]]
        for item in report.evidence:
            rows.append([_p(item.ref_id, s["small"]), _p(item.document_label, s["cell"]), _p(item.document_type, s["cell"]),
                         _p(str(item.revision), s["cell"]), _p(str(item.page) if item.page else "\u2013", s["cell"]),
                         _p(EVIDENCE_STATUS[item.status], s["cell"])])
        story.append(_grid(rows, [16 * mm, 56 * mm, 40 * mm, 18 * mm, 14 * mm, 30 * mm]))
    else:
        story.append(_p("No evidence references were supplied.", s["cell"]))

    story.append(heading("Statutory citations"))
    if report.citations:
        rows = [[_p(h, s["cellb"]) for h in ("Ref", "Source", "Provision or artifact", "Version or date")]]
        for item in report.citations:
            rows.append([_p(item.citation_id, s["small"]), _p(item.title, s["cell"]),
                         _p(item.reference + (f" ({item.url})" if item.url else ""), s["small"]),
                         _p(item.version_or_date, s["cell"])])
        story.append(_grid(rows, [16 * mm, 50 * mm, 74 * mm, 34 * mm]))
    else:
        story.append(_p("No citations were supplied.", s["cell"]))

    rows = [("Status", REVIEW_TEXT[review.status]), ("Reviewer", review.reviewer_label or "Not available"),
            ("Decision time", review.reviewed_at.strftime("%d %b %Y %H:%M") if review.reviewed_at else "Not available"),
            ("Approved computation version", str(review.approved_computation_version)
             if review.approved_computation_version else "Not available")]
    if review.decision_note:
        rows.append(("CA note", review.decision_note))
    story += [KeepTogether([heading("CA review and approval"),
                            _grid([[_p(k, s["cellb"]), _p(v, s["cell"])] for k, v in rows], [50 * mm, 124 * mm],
                                  header=False)])]
    if report.limitations:
        story.append(heading("Limitations"))
        story += [_p("\u2022 " + item, s["cell"]) for item in report.limitations]
    return story


def render_report(report: ReportInput, *, font_path: str | None = None, bold_font_path: str | None = None) -> bytes:
    """Return the PDF bytes. ``font_path`` optionally names a TTF; if it has U+20B9 the rupee sign is used."""
    if not isinstance(report, ReportInput):
        raise TypeError("render_report needs a validated ReportInput")
    fonts = _Fonts(font_path, bold_font_path)
    buffer = io.BytesIO()
    doc = BaseDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm,
                          bottomMargin=20 * mm, invariant=1, title=f"{report.return_form} AY "
                          f"{report.taxpayer.assessment_year} return summary ({report.meta.status.lower()})",
                          author="Velora", creator="Velora report generator", producer="ReportLab",
                          subject="", keywords="", lang="en-IN")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates([PageTemplate(id="page", frames=[frame], onPage=_watermark(report, fonts))])
    doc.build(_story(report, _styles(fonts), fonts), canvasmaker=_numbered_canvas(report, fonts))
    return buffer.getvalue()


def write_report(report: ReportInput, path: str | Path, **options) -> Path:
    target = Path(path)
    target.write_bytes(render_report(report, **options))
    return target
