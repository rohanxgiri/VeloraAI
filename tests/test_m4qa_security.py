"""Static and unit-level security guards for M4 (read-only inspection of velora).

These complement, and do not replace, the behavioural API tests in the main suite.
"""

import inspect
import re
import unittest


def route_handlers():
    from velora.api import app
    for route in app.routes:
        path = getattr(route, "path", "")
        if path.startswith("/cases/{case_id}"):
            yield path, sorted(getattr(route, "methods", []) or []), route.endpoint


class RouteAuthorization(unittest.TestCase):
    CLIENT_RETURN_ROUTES = {  # routes a client may use, gated inside the handler
        "/cases/{case_id}/return/readiness",
        "/cases/{case_id}/return/drafts/{draft_id}/summary",
        "/cases/{case_id}/return/drafts/{draft_id}/report",
        "/cases/{case_id}/return/drafts/{draft_id}/export",
        # M6A: the assigned taxpayer reads and records the confirmation of a finalized draft.
        # The handler requires finalization for clients and the CLIENT role to record it.
        "/cases/{case_id}/return/drafts/{draft_id}/official/taxpayer-confirmation",
    }

    def test_every_case_route_resolves_the_case_through_the_actor(self):
        from velora import api
        authorizers = {"case_for"} | {name for name, fn in inspect.getmembers(api, inspect.isfunction)
                                      if fn.__module__ == api.__name__ and "case_for(" in inspect.getsource(fn)}
        pattern = re.compile(r"\b(" + "|".join(sorted(authorizers)) + r")\b")
        missing = []
        for path, methods, handler in route_handlers():
            source = inspect.getsource(handler)
            body = source.split(":", 1)[1] if source.lstrip().startswith("@") else source
            calls = {m.group(1) for m in pattern.finditer(body)} - {handler.__name__}
            if not calls:
                missing.append((path, methods))
        self.assertEqual(missing, [], "case-scoped routes must authorize via case_for")

    def test_return_routes_are_ca_only_unless_explicitly_shared(self):
        exposed = []
        for path, methods, handler in route_handlers():
            if "/return/" not in path or path in self.CLIENT_RETURN_ROUTES:
                continue
            source = inspect.getsource(handler)
            if "require_ca(" not in source:
                exposed.append((path, methods))
        self.assertEqual(exposed, [])

    def test_client_artifacts_require_internal_finalization(self):
        from velora import api
        source = inspect.getsource(api.return_artifact)
        self.assertRegex(source, r'actor\.role != "CA" and state\["finalization"\] is None')
        export = inspect.getsource(api.export_return)
        self.assertLess(export.index('format == "summary"'), export.index("require_ca(actor)"))
        self.assertIn('format == "official"', export)

    def test_drafts_are_looked_up_within_the_authorized_case(self):
        from velora import api
        self.assertIn("ReturnDraftRow.case_id == case.id", inspect.getsource(api.return_draft_for))


class DataMinimisation(unittest.TestCase):
    def test_report_identity_shows_only_the_last_four_pan_characters(self):
        from velora.return_report import report_identity
        record = {"fields": {"self_verification_name": {"value": "Synthetic Person"},
                             "last_name": {"value": "Person"}, "pan": {"value": "ZZZPZ1234Z"}}}
        text = report_identity(record)
        self.assertNotIn("ZZZPZ1234Z", text)
        self.assertIn("234Z", text)

    def test_client_report_sections_exclude_contact_and_bank_fields(self):
        from velora.return_report import SECTIONS
        keys = {key for _, names in SECTIONS for key in names}
        self.assertFalse(keys & {"bank_accounts", "email", "mobile", "pin_code", "date_of_birth", "father_name"})

    def test_return_modules_do_not_log(self):
        import velora.return_case as case
        import velora.return_explain as explain
        import velora.return_mapping as mapping
        import velora.return_report as report
        for module in (case, explain, mapping, report):
            with self.subTest(module=module.__name__):
                source = inspect.getsource(module)
                self.assertNotRegex(source, r"\blogging\b|\blogger\.|LOGGER\.|\bprint\(")

    def test_api_logs_only_the_storage_warning(self):
        from velora import api
        calls = re.findall(r"LOGGER\.\w+\((.*)\)", inspect.getsource(api))
        self.assertEqual(calls, ['"Using development-only SQLite storage."'])


if __name__ == "__main__":
    unittest.main()
