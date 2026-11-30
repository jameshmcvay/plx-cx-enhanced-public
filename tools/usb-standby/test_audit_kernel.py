"""Host refusal/range checks. No vendor firmware is included as a fixture."""
import unittest
import audit_kernel as audit


class AuditTests(unittest.TestCase):
    def test_captured_backwards_call(self):
        self.assertEqual(audit.bl_target(audit.CALL, 0x97FFFECF), audit.VBUS)
        self.assertEqual(audit.encode_bl(audit.CALL, audit.VBUS), 0x97FFFECF)

    def test_adapter_calls_use_distinct_optimized_signatures(self):
        phy = audit.ADAPTER_CALLS["phy_power"]
        clock = audit.ADAPTER_CALLS["clock"]
        self.assertNotEqual(phy[2], clock[2])
        for address, word, name in (phy, clock):
            self.assertEqual(audit.bl_target(address, word), audit.SYMBOLS[name])

    def test_branch_limits_round_trip(self):
        for offset in (-(1 << 27), -4, 0, 4, (1 << 27) - 4):
            with self.subTest(offset=offset):
                target = audit.CALL + offset
                self.assertEqual(audit.bl_target(audit.CALL, audit.encode_bl(audit.CALL, target)), target)

    def test_out_of_range_cannot_wrap_into_another_target(self):
        for offset in (-(1 << 27) - 4, 1 << 27):
            with self.subTest(offset=offset), self.assertRaises(audit.Refused):
                audit.encode_bl(audit.CALL, audit.CALL + offset)

    def test_unaligned_source_or_destination_refused(self):
        for source, dest in ((audit.CALL + 1, audit.VBUS), (audit.CALL, audit.VBUS + 2)):
            with self.subTest(source=source, dest=dest), self.assertRaises(audit.Refused):
                audit.encode_bl(source, dest)

    def test_other_instructions_are_not_calls(self):
        for instruction in (0xD503201F, 0x17FFFECF, 0, 0xFFFFFFFF):
            with self.subTest(instruction=instruction), self.assertRaises(audit.Refused):
                audit.bl_target(audit.CALL, instruction)

    def test_unqualified_image_is_refused_before_offsets_are_used(self):
        with self.assertRaisesRegex(audit.Refused, "unqualified kernel"):
            audit.audit(b"not the qualified firmware", "")

    def test_symbols_require_all_exact_addresses(self):
        text = "\n".join("%x T %s" % (address, name) for name, address in audit.SYMBOLS.items())
        self.assertEqual(audit.parse_symbols(text), audit.SYMBOLS)
        for bad in ("", text.replace("51e720", "51e724"), text + "\n0 T pm_mutex"):
            with self.subTest(bad=bad), self.assertRaises(audit.Refused):
                audit.parse_symbols(bad)


if __name__ == "__main__":
    unittest.main()
