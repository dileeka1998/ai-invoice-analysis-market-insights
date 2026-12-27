"""Fictional releases only. No downloads or database needed."""

import io
import unittest
import zipfile
from xml.sax.saxutils import escape

from tools.prepare_market_data import CBSL, WORLD_BANK, prepare


def workbook(unit="($/mt)", grade="99.7%", second="2024M02", last="12.1250", heading="Aluminum"):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as book:
        book.writestr("xl/workbook.xml", """
          <workbook xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
          <sheets><sheet name="Monthly Prices" r:id="p"/><sheet name="Description" r:id="d"/></sheets>
          </workbook>""")
        book.writestr("xl/_rels/workbook.xml.rels", """
          <Relationships><Relationship Id="p" Target="worksheets/sheet9.xml"/>
          <Relationship Id="d" Target="/xl/worksheets/sheet3.xml"/></Relationships>""")
        book.writestr("xl/sharedStrings.xml", "<sst><si><t>" + heading + "</t></si></sst>")
        book.writestr("xl/worksheets/sheet3.xml", f"""
          <worksheet><sheetData><row><c r="C1" t="inlineStr"><is>
          <t>Aluminum (LME) unalloyed primary ingots {grade} settlement price beginning 2005</t>
          </is></c></row></sheetData></worksheet>""")
        rows = [("Pink Sheet", ""), ("monthly prices in nominal US dollars", ""), ("", ""),
                ("Updated on March 01, 2024", ""), ("", "0"), ("", unit), ("2024M01", "10"), (second, last)]
        parts = []
        for n, (label, value) in enumerate(rows, 1):
            kind = "s" if n == 5 else "str"
            parts.append(f'<row><c r="A{n}" t="str"><v>{label}</v></c>'
                         f'<c r="C{n}" t="{kind}"><v>{escape(value)}</v></c></row>')
        book.writestr("xl/worksheets/sheet9.xml", "<worksheet><sheetData>" + "".join(parts)
                      + "</sheetData></worksheet>")
    return data.getvalue()


class MarketDataTests(unittest.TestCase):
    def test_column_lookup_and_decimal_precision(self):
        result = prepare(workbook(), WORLD_BANK, "2024-03-02")
        self.assertEqual(result["release"], "2024-03-01")
        self.assertEqual(result["points"], [{"month": "2024-01", "value": "10"},
                                            {"month": "2024-02", "value": "12.1250"}])

    def test_rejects_changed_definition_unit_dates_and_missing_price(self):
        for item in [dict(grade="97%"), dict(unit="($/kg)"), dict(second="2024M01"),
                     dict(second="2024M03"), dict(last=""), dict(heading="Copper")]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                prepare(workbook(**item), WORLD_BANK, "2024-03-02")

    def test_manual_rates_are_monthly_and_directional(self):
        source = b"month,lkr_per_usd\n2024-01,111.1111\n2023-01,110\n"
        result = prepare(source, CBSL, "2024-03-02", "MEI_202401_e.pdf")
        self.assertEqual(result["release"], "2024-01")
        self.assertEqual(result["points"][-1], {"month": "2024-01", "value": "111.1111"})
        for bad in [source.replace(b"lkr_per_usd", b"usd_per_lkr"), source + b"2024-01,1\n",
                    source + b"2024-02,1\n", source + b"2023-02,0.00\n", source + b"2023-04,1,000\n"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prepare(bad, CBSL, "2024-03-02", "MEI_202401_e.pdf")
        with self.assertRaises(ValueError):
            prepare(source, CBSL, "2024-03-02", "MEI_202413_e.pdf")
