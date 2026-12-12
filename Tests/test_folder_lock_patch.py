"""Native/Folder_Lock.patch: Settings → Privacy and security → Lock Core Bot's folders to this Windows account."""
import hashlib, json, pathlib, re, sys, unittest
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'Native'))
import Apply_Security_Overrides as aso

NAME = 'Folder_Lock.patch'
PATCH = (root / 'Native' / NAME).read_bytes().decode('utf-8').replace('\r\n', '\n')


def added_lines(path):
    """The lines the patch adds to one file."""
    out, current = [], None
    for line in PATCH.splitlines():
        if line.startswith('+++ '):
            current = line[6:] if line.startswith('+++ b/') else None
        elif current == path and line.startswith('+'):
            out.append(line[1:])
    return '\n'.join(out)


class FolderLockPatchTests(unittest.TestCase):
    def test_listed_after_core_awareness_so_it_applies_on_top_of_it(self):
        self.assertIn(NAME, aso.NATIVE_PATCHES)
        self.assertLess(aso.NATIVE_PATCHES.index('Core_Awareness.patch'), aso.NATIVE_PATCHES.index(NAME))

    def test_adds_the_module_its_tests_and_the_settings_row(self):
        for path in ('electron/folder-lock.mjs', 'electron/folder-lock.node-test.mjs', 'src/components/FolderLockRow.tsx'):
            self.assertIn(f'+++ b/{path}', PATCH)

    def test_icacls_runs_hidden_with_a_fixed_argument_list_and_no_shell(self):
        module = added_lines('electron/folder-lock.mjs')
        self.assertIn('execFile("icacls.exe", args, { windowsHide: true', module)
        self.assertNotIn('shell: true', module)
        self.assertNotIn('child_process").exec', module)

    def test_lock_keeps_only_this_account_system_and_administrators(self):
        module = added_lines('electron/folder-lock.mjs')
        for part in ('*S-1-5-18', '*S-1-5-32-544', '"/inheritance:r", "/grant:r"', '"/reset"'):
            self.assertIn(part, module)

    def test_never_offered_for_a_drive_root_the_home_folder_or_windows(self):
        module = added_lines('electron/folder-lock.mjs')
        self.assertIn('export function lockableFolder(', module)
        self.assertIn('lower === root', module)

    def test_switch_is_guarded_to_this_computers_page_and_a_real_click(self):
        self.assertIn('installFolderLock({ ipcMain, guard: localOnly, lock: folderLock });', added_lines('electron/main.mjs'))
        self.assertIn('isLocalPage && navigator.userActivation?.isActive === true', added_lines('electron/preload.cjs'))

    def test_switch_is_on_the_privacy_and_security_page_and_in_search(self):
        self.assertIn('<FolderLockRow />', added_lines('src/components/settings/pages/AppPages.tsx'))
        index = added_lines('src/components/settings/settings-index.ts')
        self.assertIn('id: "folder-lock"', index)
        self.assertIn('labelKey: "settings.page.privacySecurity"', index)
        self.assertIn('"settings.page.privacySecurity": "Privacy and security"', added_lines('src/locales/en.json'))


    def test_english_copy_keeps_the_word_rules(self):
        """src/locales/words.test.ts: English says installation and data, never workspace."""
        english = added_lines('src/locales/en.json')
        self.assertNotRegex(english, r'(?i)\bworkspaces?\b')
        self.assertIn('"settings.folderLock.folder.data": "Data: bots, chats and keys"', english)

    def test_every_language_has_the_keys_with_hashes_of_the_english(self):
        """settings-words.test.ts: a key Settings renders exists in every language; source-hashes.json records which English was translated."""
        english = json.loads('{' + added_lines('src/locales/en.json').rstrip().rstrip(',') + '}')
        keys = [key for key in english if key == 'settings.page.privacySecurity' or key.startswith('settings.folderLock.')]
        self.assertEqual(len(keys), 11)
        packs = sorted(set(re.findall(r'^\+\+\+ b/src/locales/([a-z-]+)\.json$', PATCH, re.M)) - {'en', 'source-hashes'})
        self.assertEqual(len(packs), 18)
        for pack in packs:
            added = json.loads('{' + added_lines(f'src/locales/{pack}.json').rstrip().rstrip(',') + '}')
            self.assertEqual(sorted(added), sorted(keys), pack)
            self.assertTrue(all(value.strip() for value in added.values()), pack)
        hashes = added_lines('src/locales/source-hashes.json')
        for key in keys:
            digest = hashlib.sha256(english[key].encode('utf-8')).hexdigest()
            self.assertEqual(hashes.count(f'"{key}": "{digest}"'), 18, key)

    def test_the_places_bots_cite_are_regenerated(self):
        """settings-places.test.ts: shared/settings-places.ts is written from Settings' own index."""
        places = added_lines('shared/settings-places.ts')
        self.assertIn('"path":"Settings → Privacy and security → Lock Core Bot\'s folders to this Windows account"', places)


if __name__ == '__main__':
    unittest.main()
