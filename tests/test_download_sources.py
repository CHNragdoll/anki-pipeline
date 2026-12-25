import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import download_sources as ds
from scripts.project_download_slots import readme_slots

class DownloadSourcesTests(unittest.TestCase):
    def test_actual_readme_activation_preview_is_reversible_and_preserves_catalog(self):
        original=(Path(__file__).resolve().parents[1]/"README.md").read_text()
        direct=ds.original(original)
        staged=ds.instrument(direct)
        self.assertEqual(ds.original(staged),direct)
        self.assertEqual(ds.instrument(staged),staged)
        urls=ds.assets(direct)
        self.assertGreater(len(urls),100)
        self.assertEqual(staged.count(ds.PREFIX),len(ds.LINK.findall(direct)))
        self.assertEqual(readme_slots(direct),readme_slots(staged))
        self.assertEqual(ds.manifest(direct),ds.manifest(staged))
        self.assertEqual(set(ds.assets(ds.fallback(staged))),set(urls))
        self.assertNotIn(ds.PREFIX,ds.fallback(staged))

    def test_failed_readiness_cannot_edit_readme(self):
        text=(Path(__file__).resolve().parents[1]/"README.md").read_text()
        with tempfile.TemporaryDirectory() as tmp:
            readme=Path(tmp)/"README.md";readme.write_text(text)
            with patch("sys.argv",["tool","activate","--readme",str(readme)]), patch.object(ds,"verify_live",side_effect=ValueError("not ready")):
                with self.assertRaises(ValueError):ds.main()
            self.assertEqual(readme.read_text(),text)
            self.assertFalse((readme.parent/"docs"/"DIRECT_DOWNLOADS.md").exists())
