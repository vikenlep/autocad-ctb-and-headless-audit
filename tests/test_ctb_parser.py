#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for AutoCAD binary CTB parser (synthetic PIA CTBVER1/zlib payload)."""

import unittest
import zlib

from ctb_parser import parse_ctb_bytes


class TestCTBParser(unittest.TestCase):
    def test_parse_synthetic_ctbver1_stream(self):
        ctb_body = (
            'description="Synthetic Monochrome CTB"\n'
            "aci_table_available=TRUE\n"
            "custom_lineweight_table{\n"
            " 0=0.00\n"
            " 1=0.10\n"
            " 2=0.25\n"
            " 3=0.35\n"
            "}\n"
            "aci_table{\n"
            " 0{\n"
            '  name="Color_1"\n'
            "  color=7\n"
            "  lineweight=1\n"
            "  screening=100\n"
            " }\n"
            " 6{\n"
            '  name="Color_7"\n'
            "  color=7\n"
            "  lineweight=3\n"
            "  screening=100\n"
            " }\n"
            "}\n"
        ).encode("utf-8")
        payload = b"PIAFILEVERSION_2.0,CTBVER1,compress\r\n" + zlib.compress(ctb_body)

        parsed = parse_ctb_bytes(payload)
        self.assertEqual(parsed["custom_lineweight_count"], 4)
        self.assertEqual(parsed["aci_count"], 2)
        self.assertAlmostEqual(parsed["key_aci_lineweights_mm"]["ACI_1"], 0.10)
        self.assertAlmostEqual(parsed["key_aci_lineweights_mm"]["ACI_7"], 0.35)


if __name__ == "__main__":
    unittest.main()
