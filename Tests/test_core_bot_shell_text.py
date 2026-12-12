import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Native'))
from Prepare import transform, EXPECTED, FEATURE_FLAGS, SERVER_INDEX, LENDING_TRAY, WINDOW_TITLE, SCREEN_LEASE, STARTUP_SCREEN


class CoreBotShellTextTests(unittest.TestCase):
    def test_new_patches_are_pinned(self):
        for rel in (FEATURE_FLAGS, SERVER_INDEX, LENDING_TRAY, WINDOW_TITLE, SCREEN_LEASE):
            self.assertRegex(EXPECTED[rel], r'^[0-9a-f]{40}$')

    def test_promotions_need_an_explicit_yes(self):
        original = 'export function promotionsEnabled(config) {\n  return config?.features?.promotions !== false;\n}\n'
        patched = transform(FEATURE_FLAGS, original)
        self.assertIn('return config?.features?.promotions === true;', patched)
        self.assertNotIn('!== false', patched)

    def test_server_reports_promotions_off_unless_chosen(self):
        original = '      promotions: cfg.features?.promotions !== false,\n'
        self.assertEqual(transform(SERVER_INDEX, original), '      promotions: cfg.features?.promotions === true,\n')

    def test_tray_tooltip_names_core_bot(self):
        patched = transform(LENDING_TRAY, '    tray.setToolTip(`OpenMausBot: ${said}`);\n')
        self.assertEqual(patched, '    tray.setToolTip(`Core Bot: ${said}`);\n')

    def test_window_title_names_core_bot(self):
        original = ('  if (a) return `OpenMausBot — ${active.name}`;\n'
                    '  if (b) return `OpenMausBot — ${active.name}`;\n'
                    '  return "OpenMausBot";\n')
        patched = transform(WINDOW_TITLE, original)
        self.assertNotIn('OpenMausBot', patched)
        self.assertEqual(patched.count('`Core Bot — ${active.name}`'), 2)

    def test_screen_lease_message_names_core_bot(self):
        original = ('  return `OpenMausBot on this computer could not check (${detail}). ` +\n'
                    '    "tell the person to quit and reopen OpenMausBot on that computer.";\n')
        self.assertNotIn('OpenMausBot', transform(SCREEN_LEASE, original))

    def test_startup_screen_names_core_bot(self):
        original = ('title: "OpenMausBot", autoHideMenuBar:\n<title>OpenMausBot</title><h1>OpenMausBot</h1>\n'
                    '  onHide, isHidden = () => false, onShow, onFinished, onReveal, t, lang,\n'
                    '    width: 440, height: 300, resizable: false, maximizable: false,\n')
        self.assertNotIn('OpenMausBot', transform(STARTUP_SCREEN, original))

    def test_drift_is_refused(self):
        for rel in (FEATURE_FLAGS, SERVER_INDEX, LENDING_TRAY, WINDOW_TITLE, SCREEN_LEASE):
            with self.assertRaises(ValueError):
                transform(rel, 'unrelated text\n')


if __name__ == '__main__':
    unittest.main()
