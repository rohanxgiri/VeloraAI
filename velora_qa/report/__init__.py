"""Standalone AY 2026-27 return summary PDF: typed contract plus ReportLab renderer."""

from .contract import CONTRACT_VERSION, ReportInput
from .render import render_report, write_report

__all__ = ["CONTRACT_VERSION", "ReportInput", "render_report", "write_report"]
