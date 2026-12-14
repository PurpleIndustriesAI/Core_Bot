"""Bridge/chatgpt_bridge_responder.py: the drive label comes from the environment, never from the code."""
import importlib.util
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('chatgpt_bridge_responder', ROOT / 'Bridge' / 'chatgpt_bridge_responder.py')
responder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(responder)

LABEL_VARIABLE = 'CORE_BOT_BRIDGE_DRIVE_LABEL'


class FindDriveTests(unittest.TestCase):
    def run_find(self, label=None, env_label=None):
        env = {k: v for k, v in os.environ.items() if k != LABEL_VARIABLE}
        if env_label is not None:
            env[LABEL_VARIABLE] = env_label
        done = subprocess.CompletedProcess([], 0, stdout='E\n', stderr='')
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(responder.os, 'name', 'nt'), \
                mock.patch.object(responder.subprocess, 'run', return_value=done) as run:
            result = responder.find_drive(label) if label is not None else responder.find_drive()
        return result, run

    def test_without_a_configured_label_nothing_is_searched(self):
        result, run = self.run_find()
        self.assertIsNone(result)
        run.assert_not_called()

    def test_a_label_from_the_environment_is_used(self):
        result, run = self.run_find(env_label='Bridge Disk')
        self.assertEqual(result, 'E:\\')
        self.assertIn("'Bridge Disk'", run.call_args.args[0][-1])

    def test_a_label_with_quote_or_shell_characters_is_refused(self):
        for label in ("x'; calc; '", 'a"b', 'a`b', 'a$(b)', 'a;b', '', 'x' * 40):
            result, run = self.run_find(env_label=label)
            self.assertIsNone(result, label)
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
