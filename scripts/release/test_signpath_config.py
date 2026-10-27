import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
KEYS = ('SIGNPATH_API_TOKEN', 'SIGNPATH_ORGANIZATION_ID', 'SIGNPATH_SIGNER_SUBJECT')


class SignPathConfigurationTests(unittest.TestCase):
    def run_config(self, configured):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'output'
            env = {k: v for k, v in os.environ.items() if k not in KEYS}
            env.update(configured, GITHUB_OUTPUT=str(output))
            result = subprocess.run(['bash', str(ROOT / 'scripts/release/signpath_config.sh')],
                                    env=env, capture_output=True, text=True)
            return result.returncode, output.read_text() if output.exists() else '', result.stdout

    def test_absent_secrets_leave_signing_inactive(self):
        status, output, message = self.run_config({})
        self.assertEqual(status, 0)
        self.assertEqual(output, 'enabled=false\n')
        self.assertIn('inactive', message)

    def test_partial_configuration_never_silently_ships_unsigned(self):
        for key in KEYS:
            status, output, _ = self.run_config({key: 'fixture'})
            self.assertNotEqual(status, 0)
            self.assertEqual(output, '')

    def test_complete_configuration_activates_without_disclosing_values(self):
        status, output, message = self.run_config({key: 'private-fixture' for key in KEYS})
        self.assertEqual(status, 0)
        self.assertEqual(output, 'enabled=true\n')
        self.assertNotIn('private-fixture', message)


if __name__ == '__main__': unittest.main()
