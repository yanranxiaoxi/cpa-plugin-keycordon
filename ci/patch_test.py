import unittest
from patch import latest, next_patch, validate_release


class PatchTest(unittest.TestCase):
    def test_semver(self):
        tags = ['v0.1.9', 'v0.1.10', 'v1.0.0-beta', 'v99', 'v01.1.4']
        self.assertEqual(next_patch(latest(tags)), 'v0.1.11')
        self.assertEqual(next_patch('v0.1.1'), 'v0.1.2')

    def test_only_latest_matching_tag(self):
        refs = {'refs/tags/v0.1.8': 'a'*40, 'refs/tags/v0.1.9': 'b'*40,
                'refs/tags/v0.1.9^{}': 'c'*40}
        validate_release('v0.1.9', 'c'*40, refs)
        for tag, sha in [('v0.1.8', 'a'*40), ('v0.1.9', 'b'*40), ('main', 'c'*40)]:
            with self.assertRaises(ValueError):
                validate_release(tag, sha, refs)


if __name__ == '__main__':
    unittest.main()
