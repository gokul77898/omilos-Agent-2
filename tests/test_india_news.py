import unittest
from india_news import indian_host,related,https_directory,day_matches,candidates,enforcement_topic
from lxml import html
class IndiaTests(unittest.TestCase):
    def test_external_hosts_rejected(self):
        for u in ["https://court.gov.in.evil.com/x","https://court.gov.in@evil.com/x","https://example.com","http://court.gov.in"]:
            self.assertFalse(indian_host(u))
    def test_directory_https(self):
        self.assertEqual(https_directory("http://court.gov.in/"),"https://court.gov.in/")
        self.assertIsNone(https_directory("http://court.gov.in:8080/"))
    def test_private_paths_excluded(self):
        self.assertFalse(related("https://police.gov.in/login","https://police.gov.in/","state_police"))
    def test_unrelated_host_excluded(self):
        self.assertFalse(related("https://other.gov.in/news","https://police.gov.in/","state_police"))
    def test_date(self):
        self.assertTrue(day_matches("24/12/2026","2026-12-24"))
        self.assertFalse(day_matches("23/12/2026","2026-12-24"))
    def test_dated_court_row(self):
        doc=html.fromstring('<table><tr><td>1</td><td>TEST/2026</td><td>24 Dec 2026</td><td>A</td><td>B</td><td><a href="/test.pdf">Download</a></td></tr></table>')
        rows=candidates(doc,"https://www.delhihighcourt.nic.in/web/judgement/fetch-data",{"name":"Delhi High Court","kind":"court"},"2026-12-24")
        self.assertEqual(len(rows),1);self.assertIn("TEST/2026",rows[0]["topic"])
    def test_enforcement_neutral(self):
        self.assertEqual(enforcement_topic("ED","prosecution complaint under PMLA"),"ED: prosecution complaint (PMLA)")
