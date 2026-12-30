import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from velora.core import Profile, Document, classify_text, analyze
from velora.tax_preview import preview_new_regime_tax

def profile(**kw):
    return Profile(**({"case_id":"TEST","target_form":"ITR-1","salary":True,"interest":True,"tax_credits":True,"business":False}|kw))

class WorkflowTests(unittest.TestCase):
    def test_form16a_not_salary(self):
        self.assertEqual(classify_text("1","Form 16A\nAssessment Year: 2026-27").kind,"FORM_16A")
    def test_unknown_and_blank(self):
        self.assertEqual(classify_text("1","mystery").kind,"UNKNOWN")
        self.assertEqual(classify_text("2","").status,"FAILED")
    def test_missing_and_ca_review(self):
        r=analyze(profile(),[classify_text("1","Form 16\nAssessment Year: 2026-27"),classify_text("2","unknown")])
        states={x["key"]:x["status"] for x in r["checklist"]}
        self.assertEqual(states["salary"],"NEEDS_REVIEW")
        self.assertEqual(states["interest"],"MISSING")
        self.assertTrue(any(x["key"]=="2" and x["recipients"]==["CA"] for x in r["notifications"]))
        self.assertFalse(r["finalization_allowed"])
    def test_reviewed_evidence(self):
        ds=[Document(str(i),k,"CA_VERIFIED","2026-27") for i,k in enumerate(["AIS","FORM_16","INTEREST_CERTIFICATE","FORM_26AS"])]
        r=analyze(profile(), ds)
        self.assertEqual(r["readiness"],"EVIDENCE_READY_FOR_CA")
        self.assertFalse(r["finalization_allowed"])
    def test_wrong_year_does_not_satisfy(self):
        r=analyze(profile(),[Document("1","FORM_16","CA_VERIFIED","2025-26")])
        self.assertEqual(next(s for s in r["checklist"] if s["key"]=="salary")["status"],"MISSING")
    def test_notifications_stable(self):
        self.assertEqual(analyze(profile(),[])["notifications"],analyze(profile(),[])["notifications"])
    def test_itr4_turnover(self):
        r=analyze(profile(target_form="ITR-4",business=True),[])
        self.assertTrue(any(x["key"]=="business_turnover" for x in r["checklist"]))
    def test_not_assume_zero_or_eligibility(self):
        r=analyze(profile(interest=None,business=True),[])
        self.assertTrue({"ELIGIBILITY_REVIEW","MISSING_INFORMATION"} <= {n["code"] for n in r["notifications"]})

class PreviewTests(unittest.TestCase):
    def calc(self,n):
        return preview_new_regime_tax(n,resident_individual=True,ordinary_income_only=True)
    def test_rebate(self):
        self.assertEqual(self.calc(1200000)["tax_before_credits_and_interest_rupees"],0)
    def test_marginal_relief(self):
        r=self.calc(1210000)
        self.assertEqual(r["tax_before_relief"],"61500.00")
        self.assertEqual(r["rebate_marginal_relief"],"51500.00")
        self.assertEqual(r["tax_before_credits_and_interest_rupees"],10400)
    def test_ordinary_15_lakh(self):
        self.assertEqual(self.calc(1500000)["tax_before_credits_and_interest_rupees"],109200)
    def test_unsupported(self):
        with self.assertRaises(ValueError):
            preview_new_regime_tax(1500000,resident_individual=False,ordinary_income_only=True)
        with self.assertRaises(ValueError):
            self.calc(5000001)

if __name__ == "__main__":
    unittest.main()
