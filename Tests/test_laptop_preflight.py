"""Laptop preflight verdicts, from fixed facts: no tool, drive or port of this machine is read."""
import pathlib, sys, unittest
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'Native'))
import Laptop_Preflight as lp


def facts(**over):
    row = {'windows': True, 'os': 'win32 AMD64', 'admin': False, 'python': (3, 12, 4), 'git': (2, 47, 1), 'node': (24, 2, 0),
           'pnpm': (10, 33, 0), 'drive': 'C:\\', 'filesystem': 'NTFS', 'removable': False, 'free_gb': 80.0,
           'ports': {8799: False, 5199: False}, 'remote_basalt': None}
    row.update(over)
    return row


def statuses(**over):
    return {result.name: result.status for result in lp.evaluate(facts(**over))}


class PreflightTests(unittest.TestCase):
    def test_a_ready_pc_passes_every_check(self):
        self.assertEqual(set(statuses().values()), {'PASS'})

    def test_versions_below_the_minimum_fail(self):
        got = statuses(python=(3, 10, 11), node=(22, 9, 0), pnpm=(10, 32, 1), git=None)
        self.assertEqual([got[n] for n in ('Python', 'Node', 'pnpm', 'Git')], ['FAIL'] * 4)

    def test_a_missing_node_fails_without_error(self):
        self.assertEqual(statuses(node=None)['Node'], 'FAIL')

    def test_exfat_usb_and_elevation_warn_but_do_not_fail(self):
        got = statuses(filesystem='exFAT', removable=True, admin=True)
        self.assertEqual((got['Drive format'], got['Internal drive'], got['Normal user']), ('WARN', 'WARN', 'WARN'))
        self.assertNotIn('FAIL', got.values())

    def test_low_space_and_a_busy_port_fail(self):
        got = statuses(free_gb=4.2, ports={8799: True, 5199: False})
        self.assertEqual((got['Free space'], got['Port 8799'], got['Port 5199']), ('FAIL', 'FAIL', 'PASS'))

    def test_remote_basalt_is_checked_only_when_asked(self):
        self.assertNotIn('Remote Basalt', statuses())
        self.assertEqual(statuses(remote_basalt={'ok': False, 'detail': 'not paired'})['Remote Basalt'], 'FAIL')
        self.assertEqual(statuses(remote_basalt={'ok': True, 'detail': 'ok'})['Remote Basalt'], 'PASS')

    def test_version_text_is_read_from_tool_output(self):
        self.assertEqual(lp.version_of('git version 2.47.1.windows.2'), (2, 47, 1))
        self.assertEqual(lp.version_of('v24.2.0\n'), (24, 2, 0))
        self.assertEqual(lp.version_of('10.33'), (10, 33, 0))
        self.assertIsNone(lp.version_of(''))


if __name__ == '__main__':
    unittest.main()
