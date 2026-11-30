import unittest

import wifi_wake_reason as probe


class WakeReasonTests(unittest.TestCase):
    def test_supplicant_ok_is_not_a_reason(self):
        with self.assertRaises(ValueError):
            probe.parse_reply(b"OK\0")

    def test_unchanged_command_is_not_an_empty_result(self):
        with self.assertRaises(ValueError):
            probe.parse_reply(b"GET_WOW_REASON\0")

    def test_driver_empty_result(self):
        self.assertEqual(probe.parse_reply(b"\0unused"),
                         {"status": "no_recorded_reason", "reason": None})

    def test_reason_remains_numeric_without_guessed_meaning(self):
        self.assertEqual(probe.parse_reply(b"\nwakeup_reason:3\0unused"),
                         {"status": "recorded", "reason": 3})

    def test_malformed_or_unterminated_reply_refused(self):
        for value in (b"", b"\nwakeup_reason:3", b"\nwakeup_reason:255\0",
                      b"\nwakeup_reason:-1\0", b"NotSupport\0",
                      b"\nwakeup_reason:3 extra\0"):
            with self.assertRaises(ValueError):
                probe.parse_reply(value)

    def test_abi_refuses_other_hosts(self):
        for args in (("darwin", "little", 4, "armv7l"),
                     ("linux", "big", 4, "armv7l"),
                     ("linux", "little", 8, "aarch64"),
                     ("linux", "little", 4, "i686")):
            with self.assertRaises(RuntimeError):
                probe.check_abi(*args)
        probe.check_abi("linux", "little", 4, "armv7l")
        probe.check_abi("linux", "little", 4, "aarch64")
        probe.check_abi("linux2", "little", 4, "aarch64")


if __name__ == "__main__":
    unittest.main()
