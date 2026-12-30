"""Create public synthetic test cases through the live API."""

import os
from pathlib import Path
import sys

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from test_return import ReturnReviewTests
from test_tax import declarations
from velora.return_fixtures import PAN, return_details, salary_pdf


class Seed(ReturnReviewTests):
    def __init__(self, api, token):
        super().__init__()
        self.api = api
        self.ca = self.client = {"Authorization": f"Bearer {token}"}

    def client_record(self, name):
        self.client_id = self.api.post("/workspace/clients", headers=self.ca, json={
            "display_name": name,
        }).raise_for_status().json()["id"]

    def path(self, **facts):
        return super().path(client_id=self.client_id, **facts)

    def prepared_return(self, name, finalize=False):
        self.client_record(name)
        path, doc, _ = self.itr1()
        self.record(path, return_details(), sources=[self.source(doc)])
        draft = self.draft(path)
        if finalize:
            location = f"{path}/return/drafts/{draft['id']}"
            needs_review = [finding["id"] for finding in draft["validation"]["findings"] if finding["severity"] == "REVIEW"]
            for version, finding in enumerate(needs_review):
                self.decide(location, "ACKNOWLEDGE_FINDING", version, finding_id=finding)
            self.decide(location, "APPROVE", len(needs_review))
            self.decide(location, "FINALIZE", len(needs_review) + 1)

    def populate(self):
        self.prepared_return("Mira Zadek", finalize=True)
        self.client_record("Asha Narang")
        self.path(tax_credits=False, interest=False)
        self.client_record("Neel Verma")
        self.path(salary=None, tax_credits=None, interest=None)
        self.client_record("Rhea Bhat")
        path = self.path(taxpayer_pan=PAN, tax_credits=False, interest=False)
        self.upload(path, [("synthetic-form-16.pdf", salary_pdf())])
        self.client_record("Ishan Mehta")
        conflict, _, _ = self.itr1(approved=False)
        self.signed_document(conflict, salary_pdf(gross="1325000"), "synthetic-competing-form-16.pdf")
        self.client_record("Dev Malhotra")
        path, _, _ = self.itr1(approved=False)
        self.api.put(path + "/tax/declarations", headers=self.ca, json={
            "expected_version": 0, "basis": "Synthetic evidence verified for browser testing",
            "declarations": declarations(),
        }).raise_for_status()
        self.api.post(path + "/tax/computations", headers=self.ca).raise_for_status()
        self.prepared_return("Kavya Rao")


if __name__ == "__main__":
    origin = f"http://127.0.0.1:{int(os.environ['M5A_API_PORT'])}"
    with httpx.Client(base_url=origin, timeout=20, trust_env=False) as api:
        Seed(api, os.environ["M5A_CA_TOKEN"]).populate()
