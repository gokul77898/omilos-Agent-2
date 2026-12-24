import datetime, tempfile, unittest
from pathlib import Path
from agent import build_report, govt, iso_day, post_id
from official_match import same_date, terms, rank_candidates, verify_match
from autonomous import gate, workbook, safe_excel
class CoreTests(unittest.TestCase):
    def test_ist(self):self.assertEqual(iso_day("2026-12-23T20:00:00Z"),"2026-12-24")
    def test_naive_time(self):
        with self.assertRaises(ValueError):iso_day("2026-12-24T03:00:00")
    def test_host_validation(self):
        self.assertTrue(govt("https://www.pib.gov.in/x"))
        for url in ["https://pib.gov.in.evil.com/x","https://pib.gov.in@fake.com/x","http://pib.gov.in/x","https://pib.gov.in/"]:
            self.assertFalse(govt(url))
    def test_permalink_normalization(self):self.assertEqual(post_id("https://www.instagram.com/test/p/ABC_123/?igsh=abc"),"ig:ABC_123")
    def test_us_date_formats(self):
        for text in ["December 24, 2026","24 DEC 2026","24.12.2026","2026-12-24"]:
            self.assertTrue(same_date(text,"2026-12-24"))
        self.assertFalse(same_date("December 23, 2026","2026-12-24"))
    def test_keywords(self):self.assertIn("example",terms("#ExampleAct"))
    def test_formula_neutralized(self):self.assertEqual(safe_excel("=SUM(A1)"),"'=SUM(A1)")
    def test_missing_evidence_stays_held(self):
        p={"platform":"instagram","account":"test","url":"https://www.instagram.com/test/p/ABC/","post_date":"2026-12-24","topic":"Example court case","discovery_method":"authorized_api"}
        r=build_report([p],{},"2026-12-24",[])
        self.assertEqual(r["counts"]["verified_topics"],0);self.assertEqual(len(r["held"]),1)
    def test_empty_workbook(self):
        with tempfile.TemporaryDirectory() as d:
            r=build_report([],{},"2026-12-24",[])
            p=Path(d)/"topics.xlsx";workbook(r,p);self.assertGreater(p.stat().st_size,3000)
    def test_false_topic_not_verified(self):
        p={"topic":"Supreme Court orders major pension change","account":"test"}
        x={"issuer":"Supreme Court","title":"Court notice","url":"https://www.sci.gov.in/test/"}
        doc={"url":x["url"],"sha256":"unit-test","text":"December 24, 2026 The Supreme Court library opening schedule."}
        self.assertIsNone(verify_match(p,x,doc,"2026-12-24"))
    def test_no_model_quote(self):
        doc={"url":"https://www.pib.gov.in/x","text":"December 24, 2026. An unrelated source text.","sha256":"unit-test"}
        self.assertIsNone(gate({"decision":"confirmed"},doc,"2026-12-24","test"))
if __name__=="__main__":unittest.main()
