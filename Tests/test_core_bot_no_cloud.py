import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Native'))
import Prepare
from Prepare import CLOUD_OFFERS_NEW, CLOUD_OFFERS_OLD, COMPANY_DESKTOP_NEW, COMPANY_DESKTOP_OLD, replace_count, replace_once


class NoCloudOffersTests(unittest.TestCase):
    def test_cloud_offers_switch_always_answers_no(self):
        upstream = 'let x;\n' + CLOUD_OFFERS_OLD + 'let y;\n'
        patched = replace_once(upstream, CLOUD_OFFERS_OLD, CLOUD_OFFERS_NEW)
        self.assertIn('  return false;\n}\n', patched)
        self.assertNotIn('brandedBuild === false', patched)

    def test_desktop_main_transform_uses_the_switch(self):
        source = Path(Prepare.__file__).read_text(encoding='utf-8')
        self.assertIn('text=replace_once(text,CLOUD_OFFERS_OLD,CLOUD_OFFERS_NEW)', source)


    def test_pages_get_no_company_desktop_flag(self):
        line = '  additionalArguments: [...base, ' + COMPANY_DESKTOP_OLD + ', `--omb-app-version=1`],\n'
        patched = replace_count(line * 3, COMPANY_DESKTOP_OLD, COMPANY_DESKTOP_NEW, 3)
        self.assertNotIn('--omb-company-desktop=1', patched)
        self.assertEqual(patched.count('...([]'), 3)

    def test_desktop_main_transform_drops_the_flag_everywhere(self):
        source = Path(Prepare.__file__).read_text(encoding='utf-8')
        self.assertIn('text=replace_count(text,COMPANY_DESKTOP_OLD,COMPANY_DESKTOP_NEW,3)', source)

if __name__ == '__main__':
    unittest.main()
