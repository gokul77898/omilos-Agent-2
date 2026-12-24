import json, os, stat, tempfile, unittest, datetime as dt
from pathlib import Path
from operations import config, store, report_status, sha256_file, status_rows, token, yesterday

class OperationsTests(unittest.TestCase):
    def test_empty_source_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"c.json";p.write_text("{}")
            with self.assertRaises(ValueError):config(p)
    def test_facebook_requires_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"c.json";p.write_text(json.dumps({"facebook_pages":["123"]}))
            with self.assertRaises(ValueError):config(p)
            p.write_text(json.dumps({"facebook_pages":["123"],"facebook_access_approved":True}))
            self.assertEqual(config(p)["facebook_pages"],["123"])
    def test_partial_never_complete(self):
        cfg={"instagram_accounts":["pibindia"]}
        cov=[{"platform":"instagram","account":"pibindia","status":"partial_page_cap_or_cursor"}]
        self.assertEqual(report_status({"coverage":cov},cfg),"partial")
        self.assertEqual(report_status({"coverage":[]},cfg),"partial")
    def test_complete_only_configured_sources(self):
        cfg={"instagram_accounts":["pibindia"]}
        cov=[{"platform":"instagram","account":"pibindia","status":"queried"}]+[
            {"platform":"official source catalog","account":x,"status":"queried"} for x in ("PIB","Supreme Court","Allahabad High Court")]
        self.assertEqual(report_status({"coverage":cov},cfg),"complete")
        cov[1]["status"]="blocked"
        self.assertEqual(report_status({"coverage":cov},cfg),"partial")
    def test_lock_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with store(root) as db:
                db.execute("INSERT INTO runs(id,day,mode,started,status,path) VALUES(?,?,?,?,?,?)",("test","2026-12-24","live","now","running","live/test"))
                db.commit()
                with self.assertRaises(BlockingIOError):
                    with store(root):pass
            with store(root) as db:
                self.assertEqual(status_rows(db)[0]["status"],"interrupted")
    def test_secret_file_requires_private_mode(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"token";p.write_text("offline-test-only")
            previous=os.environ.get("META_TOKEN_FILE")
            os.environ["META_TOKEN_FILE"]=str(p)
            try:
                p.chmod(0o644)
                with self.assertRaises(ValueError): token()
                p.chmod(0o600);self.assertEqual(token(),"offline-test-only")
                q=Path(d)/"link";q.symlink_to(p)
                os.environ["META_TOKEN_FILE"]=str(q)
                with self.assertRaises(OSError):token()
            finally:
                if previous is None:os.environ.pop("META_TOKEN_FILE",None)
                else:os.environ["META_TOKEN_FILE"]=previous
    def test_sha256(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a";p.write_bytes(b"abc")
            self.assertEqual(sha256_file(p),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
if __name__=="__main__":unittest.main()
