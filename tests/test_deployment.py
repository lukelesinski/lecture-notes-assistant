"""Offline release checks: an old healthy site must not count as a new deployment."""

import unittest
from scripts.verify_deployment import check_release


class DeploymentVerificationTests(unittest.TestCase):
    def setUp(self):
        self.revision = 'a' * 40
        self.health = {
            'status': 'ok', 'ffmpeg_available': True, 'azure_export_enabled': True,
            'configuration_present': {name: True for name in (
                'AZURE_SPEECH_KEY', 'AZURE_SPEECH_REGION', 'AZURE_LANGUAGE_KEY',
                'AZURE_LANGUAGE_ENDPOINT', 'APPLICATIONINSIGHTS_CONNECTION_STRING')},
        }

    def fetch(self, revision):
        return lambda url: self.health if '/health?' in url else {'revision': revision}

    def test_old_healthy_deployment_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'expected commit'):
            check_release('https://example.test', self.revision, self.fetch('b' * 40))

    def test_missing_runtime_configuration_is_rejected(self):
        self.health['configuration_present']['AZURE_LANGUAGE_KEY'] = False
        with self.assertRaisesRegex(ValueError, 'configuration'):
            check_release('https://example.test', self.revision, self.fetch(self.revision))

    def test_expected_healthy_commit_passes(self):
        _, release = check_release('https://example.test', self.revision, self.fetch(self.revision))
        self.assertEqual(release['revision'], self.revision)


if __name__ == '__main__':
    unittest.main()
