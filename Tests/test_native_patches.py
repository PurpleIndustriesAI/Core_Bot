"""Native source patches apply in order, also when a Windows checkout turned them into CRLF."""
import pathlib, shutil, subprocess, sys, tempfile, unittest
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'Native'))
import Apply_Security_Overrides as aso

PATCH = ('diff --git a/a.txt b/a.txt\n--- a/a.txt\n+++ b/a.txt\n@@ -1,2 +1,2 @@\n one\n-two\n+three\n')


@unittest.skipUnless(shutil.which('git'), 'git is required')
class NativePatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.source = pathlib.Path(tmp.name) / 'source'; self.source.mkdir()
        self.patches = pathlib.Path(tmp.name) / 'patches'; self.patches.mkdir()
        subprocess.run([shutil.which('git'), 'init', '-q'], cwd=self.source, check=True, timeout=30)
        (self.source / 'a.txt').write_bytes(b'one\ntwo\n')

    def test_a_crlf_patch_applies_to_an_lf_source(self):
        (self.patches / 'fix.patch').write_bytes(PATCH.replace('\n', '\r\n').encode())
        self.assertEqual(aso.apply_native_patches(self.source, self.patches, ('fix.patch',)), ['fix.patch'])
        # Git writes the result with this machine's core.autocrlf, as for any checkout.
        self.assertEqual((self.source / 'a.txt').read_bytes().replace(b'\r\n', b'\n'), b'one\nthree\n')

    def test_a_missing_patch_is_skipped_and_a_bad_one_stops_setup(self):
        self.assertEqual(aso.apply_native_patches(self.source, self.patches, ('absent.patch',)), [])
        (self.patches / 'bad.patch').write_text(PATCH.replace(' one', ' zero'), encoding='utf-8')
        with self.assertRaises(subprocess.CalledProcessError):
            aso.apply_native_patches(self.source, self.patches, ('bad.patch',))

    def test_every_listed_patch_ships_and_is_kept_lf(self):
        for name in aso.NATIVE_PATCHES:
            self.assertTrue((root / 'Native' / name).is_file(), name)
        self.assertIn('*.patch text eol=lf', (root / '.gitattributes').read_text(encoding='utf-8'))

    def test_the_basalt_icon_in_the_fleet_entry_comes_from_a_listed_patch(self):
        # The fleet entry names the basalt preset; without the patch that adds it the build and the config check refuse it.
        from Prepare import ENTRY
        self.assertIn('icon: { kind: "preset", preset: "basalt" }', ENTRY)
        self.assertIn('Engine_Listing.patch', aso.NATIVE_PATCHES)
        patch = (root / 'Native' / 'Engine_Listing.patch').read_text(encoding='utf-8')
        self.assertIn('diff --git a/shared/provider-icon.ts b/shared/provider-icon.ts', patch)
        self.assertIn('"ollama", "zai", "basalt",', patch)
        self.assertIn('data-mark="basalt"', patch)


if __name__ == '__main__':
    unittest.main()
