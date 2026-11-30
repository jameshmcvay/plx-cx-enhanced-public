import os
import tempfile
import unittest
from unittest.mock import patch

import config_trial as trial


class RuleTests(unittest.TestCase):
    def identity(self):
        return dict(idVendor='0b95', idProduct='1790', bcdDevice='0200',
                    bConfigurationValue='1', serial='TEST_SERIAL')

    def test_rule_is_bound_to_port_and_hardware_without_shell(self):
        rule = trial.make_rule('4-1', self.identity())
        for match in ('KERNEL=="4-1"', 'ATTR{serial}=="TEST_SERIAL"',
                      'ATTR{bcdDevice}=="0200"', 'ENV{DEVTYPE}=="usb_device"',
                      'ACTION=="add"', 'ATTR{bConfigurationValue}!="1"'):
            self.assertIn(match, rule)
        self.assertNotIn('RUN', rule)
        self.assertNotIn('PROGRAM', rule)
        self.assertEqual(rule.count('\n'), 1)

    def test_refuses_unexpected_adapter_and_nonbaseline_configuration(self):
        for key, value in [('idVendor', '1234'), ('idProduct', '178a'),
                           ('bcdDevice', '0100'), ('bConfigurationValue', '2')]:
            identity = self.identity(); identity[key] = value
            with self.assertRaises(ValueError):
                trial.make_rule('4-1', identity)

    def test_rule_metacharacters_and_path_traversal_cannot_widen_scope(self):
        for port in ('*', '../4-1', '4-1\n', '4-1"', '/4-1', '4-0'):
            with self.assertRaises(ValueError):
                trial.make_rule(port, self.identity())
        for serial in (None, '', '*', 'a?b', 'a"b', 'a\nb', 'a%b', 'a$b', 'x' * 65):
            identity = self.identity(); identity['serial'] = serial
            with self.assertRaises(ValueError):
                trial.make_rule('4-1', identity)

    def test_cleanup_does_not_delete_replaced_rule_or_symlink(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, 'rule')
            with open(path, 'wb') as target:
                target.write(b'unrelated')
            info = os.lstat(path)
            with patch.object(trial.os, 'lstat', return_value=type('Info', (), {
                    'st_mode': info.st_mode & ~0o022, 'st_uid': 0})()):
                with self.assertRaises(ValueError):
                    trial.remove_owned_rule(path, b'expected')
            self.assertTrue(os.path.exists(path))
            link = os.path.join(root, 'link'); os.symlink(path, link)
            with self.assertRaises(ValueError):
                trial.remove_owned_rule(link, b'unrelated')
            self.assertTrue(os.path.islink(link))

    def test_matching_root_owned_rule_is_removed(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, 'rule')
            with open(path, 'wb') as target:
                target.write(b'expected')
            info = os.lstat(path)
            with patch.object(trial.os, 'lstat', return_value=type('Info', (), {
                    'st_mode': info.st_mode & ~0o022, 'st_uid': 0})()):
                trial.remove_owned_rule(path, b'expected')
            self.assertFalse(os.path.lexists(path))


if __name__ == '__main__':
    unittest.main()
