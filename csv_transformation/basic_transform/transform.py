from __future__ import unicode_literals, absolute_import, print_function
"""Map a source CSV into ERPNext (legacy) Data Import Templates.

Run with:
    bench --site <site> execute csv_transformation.basic_transform.transform.transformFile \
        --args "['/path/to/source.csv']" --kwargs "{'output_dir': '/path/to/output'}"

For every key in the JSON map (e.g. "item", "item_price") a filled template is
written to <output_dir>/<key>.csv. Rows that cannot be imported are written to
<output_dir>/<key>_errors.csv with the reason, and a summary is printed.
"""
import csv
import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
DEFAULT_MAP = BASE_DIR / "json_maps" / "item-data.json"
DEFAULT_TEMPLATE_DIR = BASE_DIR / "data"
DEFAULT_OUTPUT = BASE_DIR / "output"

# Row 16 of the legacy Data Import Template holds the field names.
HEADER_ROW_INDEX = 15

# Destinations that must have a value, or ERPNext cannot import the row.
# A rule can also be marked required with "required": true in the JSON map.
ALWAYS_REQUIRED = {"item_code"}


class MappingError(Exception):
    """The JSON map or a template is wrong; nothing sensible can be produced."""


def transformFile(masterFilePath=None, output_dir=None, map_path=None, template_dir=None):
    source = resolvePath(masterFilePath)
    if source is None:
        return None

    output_dir = ensureDir(output_dir or DEFAULT_OUTPUT)
    jsonData = getJsonMap(map_path)
    summary = {}

    for key, spec in jsonData.items():
        templateRows = getTemplate(key, template_dir)
        header = templateRows[HEADER_ROW_INDEX]
        written, errors = 0, []

        groups = list(spec.items()) if checkIfJsonArray(spec) else [(None, spec)]
        for group, rules in groups:
            rows, rowErrors = getMappedData(header, getMainData(source), rules, group)
            templateRows.extend(rows)
            written += len(rows)
            errors.extend(rowErrors)

        outFile = saveTemplateWithData(key, templateRows, output_dir)
        errFile = saveErrors(key, errors, output_dir)
        summary[key] = {
            "output_file": str(outFile),
            "rows_written": written,
            "rows_rejected": len(errors),
            "errors_file": str(errFile) if errFile else None,
        }
        print("{0}: {1} row(s) written to {2}".format(key, written, outFile))
        if errFile:
            print("{0}: {1} row(s) rejected, see {2}".format(key, len(errors), errFile))

    return summary


def resolvePath(path):
    if not path:
        print("Please give the path of the source CSV file.")
        return None
    # Older usage passed the path without its leading slash; keep accepting that.
    for candidate in (path, "/" + str(path).lstrip("/")):
        if os.path.isfile(candidate):
            return candidate
    print("The specified path", path, "doesn't exist. Please provide a valid path.")
    return None


def isValidPath(*args):
    """Kept for backward compatibility."""
    return all(os.path.exists(arg) for arg in args)


def ensureDir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def getMappedData(templateColumn, mainContent, jsonMap, group=None):
    """Return (rows, errors). rows are aligned to templateColumn."""
    for rule in jsonMap:
        if rule["destination"] not in templateColumn:
            raise MappingError("Destination '{0}' is not a column of the template".format(rule["destination"]))

    if not mainContent:
        return [], []

    dataColumn = [c.strip() for c in mainContent[0]]
    rows, errors = [], []

    for rowNo, val in enumerate(mainContent[1:], start=2):
        if not any(str(c).strip() for c in val):
            continue  # blank line
        if len(val) < len(dataColumn):
            errors.append(makeError(rowNo, group, "row has {0} column(s), header has {1}".format(len(val), len(dataColumn)), val))
            continue

        out = [None] * len(templateColumn)
        reasons = []
        for rule in jsonMap:
            dest = rule["destination"]
            value = None
            src = rule.get("source")
            if src in dataColumn:
                cell = val[dataColumn.index(src)]
                if cell and cell.strip():
                    value = cell.strip()
            if value is None:
                value = rule.get("default")
            if value is None or value == "":
                if rule.get("required") or dest in ALWAYS_REQUIRED:
                    reasons.append("missing value for '{0}' (source column '{1}')".format(dest, src))
                continue
            out[templateColumn.index(dest)] = value

        if reasons:
            errors.append(makeError(rowNo, group, "; ".join(reasons), val))
        else:
            rows.append(out)

    return rows, errors


def makeError(rowNo, group, reason, data):
    return {"row": rowNo, "group": group, "reason": reason, "data": list(data)}


def getJsonMap(map_path=None):
    with open(map_path or DEFAULT_MAP) as jsonfile:
        return json.load(jsonfile)


def readCsv(path):
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            with open(path, newline="", encoding=encoding) as f:
                return [row for row in csv.reader(f)]
        except UnicodeDecodeError:
            continue


def getTemplate(doctypeName, template_dir=None):
    templatePath = Path(template_dir or DEFAULT_TEMPLATE_DIR) / (str(doctypeName) + ".csv")
    if not templatePath.is_file():
        raise MappingError("Template not found: {0}".format(templatePath))
    rows = readCsv(templatePath)
    if len(rows) <= HEADER_ROW_INDEX:
        raise MappingError("Template {0} has no field-name row (row {1})".format(templatePath, HEADER_ROW_INDEX + 1))
    return rows


def getMainData(fileLocation):
    return readCsv(fileLocation)


def saveTemplateWithData(fileName, mappedData, output_dir=None):
    outFile = ensureDir(output_dir or DEFAULT_OUTPUT) / (str(fileName) + ".csv")
    with open(outFile, "w", newline="") as f:
        csv.writer(f).writerows(mappedData)
    return outFile


def saveErrors(fileName, errors, output_dir):
    errFile = Path(output_dir) / (str(fileName) + "_errors.csv")
    if not errors:
        if errFile.exists():
            errFile.unlink()  # remove a stale report from an earlier run
        return None
    with open(errFile, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["row_number", "group", "reason", "original_row"])
        for e in errors:
            writer.writerow([e["row"], e["group"] or "", e["reason"]] + e["data"])
    return errFile


def checkIfJsonArray(jsonData):
    """True when the map entry is a dict of groups (e.g. one rule list per price list)."""
    return isinstance(jsonData, dict)
