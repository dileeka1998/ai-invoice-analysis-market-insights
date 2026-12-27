"""Prepare one offline market release for the operator-only MySQL importer."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

WORLD_BANK = "wb-aluminium"
CBSL = "cbsl-lkr-per-usd"
MAX_SOURCE = 12_000_000
MONTHS = "January February March April May June July August September October November December".split()


def read_xml(book, name):
    entry = book.getinfo(name)
    if entry.file_size > MAX_SOURCE:
        raise ValueError(f"Oversized workbook part: {name}")
    return ET.fromstring(book.read(entry))


def workbook_rows(book, sheet, strings):
    root = read_xml(book, sheet)
    for row in root.findall("./{*}sheetData/{*}row"):
        values = {}
        for cell in row.findall("{*}c"):
            column = re.fullmatch(r"([A-Z]+)[0-9]+", cell.attrib["r"])[1]
            if column in values:
                raise ValueError(f"Duplicate cell {cell.attrib['r']}")
            value = cell.findtext("{*}v", "")
            if cell.get("t") == "s":
                if not value.isdigit():
                    raise ValueError("Invalid shared string")
                value = strings[int(value)]
            elif cell.get("t") == "inlineStr":
                value = "".join(cell.find("{*}is").itertext())
            values[column] = value.strip()
        yield values


def pink_sheet(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as book:
        rels = {rel.get("Id"): rel.get("Target") for rel in read_xml(book, "xl/_rels/workbook.xml.rels")}
        sheets = {}
        for sheet in read_xml(book, "xl/workbook.xml").findall("./{*}sheets/{*}sheet"):
            rid = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = rels[rid]
            sheets[sheet.get("name")] = target[1:] if target.startswith("/") else "xl/" + target
        strings = ["".join(si.itertext()) for si in read_xml(book, "xl/sharedStrings.xml").findall("{*}si")]
        definitions = workbook_rows(book, sheets["Description"], strings)
        if not any(value.startswith("Aluminum (LME)") and "unalloyed primary ingots" in value
                   and "99.7%" in value and "settlement price beginning 2005" in value
                   for row in definitions for value in row.values()):
            raise ValueError("Aluminium definition changed. Review grade and historical pricing basis.")
        rows = list(workbook_rows(book, sheets["Monthly Prices"], strings))
    if len(rows) < 7 or "Pink Sheet" not in rows[0].get("A", "") or "nominal US dollars" not in rows[1].get("A", ""):
        raise ValueError("Expected World Bank nominal USD monthly prices")
    updated = re.fullmatch(r"Updated on ([A-Za-z]+) (\d{1,2}), (\d{4})", rows[3].get("A", ""))
    if not updated:
        raise ValueError("Missing workbook release date")
    release = date(int(updated[3]), MONTHS.index(updated[1]) + 1, int(updated[2])).isoformat()
    columns = [key for key, value in rows[4].items() if value == "Aluminum"]
    if len(columns) != 1 or rows[5].get(columns[0]) != "($/mt)":
        raise ValueError("Expected one Aluminum column in USD per metric tonne")
    points = []
    for row in rows[6:]:
        period, value = row.get("A", ""), row.get(columns[0], "")
        if not period and not value:
            continue
        if not re.fullmatch(r"\d{4}M\d{2}", period):
            raise ValueError(f"Invalid Pink Sheet period: {period}")
        points.append((period.replace("M", "-"), value))
    return release, points


def cbsl_csv(raw):
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, None) != ["month", "lkr_per_usd"]:
        raise ValueError("Expected CSV header month,lkr_per_usd")
    return list(rows)


def prepare(raw, series, retrieved, bulletin=None):
    if not 0 < len(raw) <= MAX_SOURCE:
        raise ValueError("Source is empty or exceeds 12 MB")
    if series == WORLD_BANK and bulletin is None:
        release, rows = pink_sheet(raw)
    elif series == CBSL and bulletin and re.fullmatch(r"MEI_(19|20)\d{2}(0[1-9]|1[0-2])_e[r]?\.pdf", bulletin):
        release, rows = bulletin[4:8] + "-" + bulletin[8:10], cbsl_csv(raw)
    else:
        raise ValueError("Supply --bulletin MEI_YYYYMM_e.pdf only for a CBSL Monthly Economic Indicators bulletin")
    if release > retrieved or not rows or len(rows) > 2400:
        raise ValueError("Invalid release date or row count")
    points, seen = [], set()
    for month, value in rows:
        if not re.fullmatch(r"(19|20)[0-9]{2}-(0[1-9]|1[0-2])", month) or month in seen:
            raise ValueError(f"Duplicate or invalid month: {month}")
        seen.add(month)
        if month > release[:7] or (series == WORLD_BANK and month == release[:7]):
            raise ValueError(f"Month outside the release: {month}")
        if not re.fullmatch(r"(0|[1-9][0-9]{0,13})(\.[0-9]{1,10})?", value) or not value.strip("0."):
            raise ValueError(f"Expected a positive decimal at {month}")
        points.append({"month": month, "value": value})
    points.sort(key=lambda item: item["month"])
    return {"format": 1, "series": series, "release": release, "retrieved": retrieved, "bulletin": bulletin,
            "sha256": hashlib.sha256(raw).hexdigest(), "points": points}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", choices=(WORLD_BANK, CBSL))
    parser.add_argument("source", type=Path)
    parser.add_argument("--bulletin", help="CBSL English publication filename, e.g. MEI_202601_e.pdf")
    parser.add_argument("--retrieved", required=True, type=date.fromisoformat, help="Actual source retrieval date, YYYY-MM-DD")
    args = parser.parse_args()
    try:
        if args.retrieved > datetime.now(timezone.utc).date():
            raise ValueError("Retrieval date must not be in the future (UTC)")
        with args.source.open("rb") as source:
            data = prepare(source.read(MAX_SOURCE + 1), args.series, args.retrieved.isoformat(), args.bulletin)
    except (OSError, ValueError, KeyError, IndexError, TypeError, ET.ParseError, csv.Error, zipfile.BadZipFile) as error:
        parser.error(str(error))
    print(json.dumps(data, separators=(",", ":")))
    print(f"Prepared {len(data['points'])} observations from {data['release']}.", file=sys.stderr)


if __name__ == "__main__":
    main()
