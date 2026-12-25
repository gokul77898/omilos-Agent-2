import json,tempfile,unittest
from pathlib import Path
from agent import write_json
from india_news import excel
from india_daily import inspect_report,verified,existing,day_check,usable

class IndiaOperationsTests(unittest.TestCase):
    # Synthetic offline control only; live data is never sourced from these fixtures.
    def make_report(self,folder,registry_ok=True):
        folder.mkdir()
        row={"kind":"court","name":"test","status":"partial_index_only","url":"https://court.gov.in/","index_candidates":0,"verified_items":0,"detail":"fixture"}
        checks=[{"source":"eCourts directory","status":"retrieved" if registry_ok else "blocked","count":25 if registry_ok else 0},
                {"source":"NCRB police directory","status":"retrieved","count":36}]
        rows=[{**row,"kind":kind,"name":f"{kind}-{i}"} for kind,n in [("court",25),("state_police",37),("central_enforcement",5)] for i in range(n)]
        r={"date_ist":"2026-12-24","directory_checks":checks,"coverage":rows,"topics":[],
           "counts":{"verified_publications":0,"public_index_retrieved":len(rows),"blocked_or_unsuitable":0}}
        write_json(folder/"source_registry.json",{"sources":rows,"directory_checks":checks})
        write_json(folder/"report.json",r);excel(r,folder/"official-news.xlsx")
        m=inspect_report(folder,"2026-12-24");write_json(folder/"integrity.json",m)
        return m
    def test_recover_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_report(root/"run.pending")
            self.assertEqual(day_check(root,"2026-12-24"),2)
            final=root/"run";self.assertTrue(final.exists())
            (final/"official-news.xlsx").write_bytes(b"broken")
            self.assertEqual(day_check(root,"2026-12-24"),1)
    def test_directory_failure_alert(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);m=self.make_report(root/"run",False)
            self.assertFalse(usable(m));self.assertEqual(day_check(root,"2026-12-24"),1)
    def test_missing_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_report(root/"run")
            (root/"run"/"integrity.json").unlink()
            self.assertIsNone(verified(root/"run","2026-12-24"))
    def test_wrong_date_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_report(root/"run")
            self.assertIsNone(verified(root/"run","2026-12-23"))
