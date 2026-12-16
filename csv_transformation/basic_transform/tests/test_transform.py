import csv
import json
import os
import shutil
import tempfile
import unittest

from csv_transformation.basic_transform import transform as t


def makeTemplate(directory, name, fields):
    rows = [["Data Import Template"]] + [[""] for _ in range(14)] + [["Column Name:"] + fields]
    with open(os.path.join(directory, name + ".csv"), "w", newline="") as f:
        csv.writer(f).writerows(rows)


def readRows(path):
    with open(path, newline="") as f:
        return list(csv.reader(f))


class TestGetMappedData(unittest.TestCase):
    header = ["Column Name:", "item_code", "item_name", "stock_uom"]
    rules = [
        {"source": "Product #", "destination": "item_code"},
        {"source": "Description", "destination": "item_name"},
        {"source": "UOM", "destination": "stock_uom", "default": "Each"},
    ]
    src = ["Product #", "Description", "UOM"]

    def test_copies_values_and_applies_defaults(self):
        rows, errors = t.getMappedData(self.header, [self.src, ["P1", "Bolt", ""], ["P2", "Nut", "Box"]], self.rules)
        self.assertEqual(errors, [])
        self.assertEqual(rows, [[None, "P1", "Bolt", "Each"], [None, "P2", "Nut", "Box"]])

    def test_missing_source_column_uses_default(self):
        rows, _ = t.getMappedData(self.header, [["Product #", "Description"], ["P1", "Bolt"]], self.rules)
        self.assertEqual(rows[0][3], "Each")

    def test_missing_item_code_is_rejected(self):
        rows, errors = t.getMappedData(self.header, [self.src, ["", "Bolt", "Each"]], self.rules)
        self.assertEqual(rows, [])
        self.assertEqual(errors[0]["row"], 2)
        self.assertIn("item_code", errors[0]["reason"])

    def test_rule_marked_required_is_enforced(self):
        rules = self.rules[:1] + [{"source": "Description", "destination": "item_name", "required": True}]
        rows, errors = t.getMappedData(self.header, [self.src, ["P1", "", ""]], rules)
        self.assertEqual(rows, [])
        self.assertIn("item_name", errors[0]["reason"])

    def test_short_row_is_rejected(self):
        rows, errors = t.getMappedData(self.header, [self.src, ["P1"]], self.rules)
        self.assertEqual(rows, [])
        self.assertEqual(len(errors), 1)

    def test_blank_lines_are_skipped(self):
        rows, errors = t.getMappedData(self.header, [self.src, ["", "", ""]], self.rules)
        self.assertEqual((rows, errors), ([], []))

    def test_unknown_destination_raises(self):
        with self.assertRaises(t.MappingError):
            t.getMappedData(self.header, [self.src], self.rules + [{"source": "X", "destination": "nope"}])


class TestTransformFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_end_to_end(self):
        tdir = os.path.join(self.tmp, "templates")
        os.makedirs(tdir)
        makeTemplate(tdir, "item", ["item_code", "item_name"])
        makeTemplate(tdir, "item_price", ["item_code", "price_list", "price_list_rate"])

        def price(pl):
            return [
                {"source": "Product #", "destination": "item_code"},
                {"source": "Price List", "destination": "price_list", "default": pl},
                {"source": "Rep. Cost", "destination": "price_list_rate", "default": "0"},
            ]

        mapping = {
            "item": [
                {"source": "Product #", "destination": "item_code"},
                {"source": "Description", "destination": "item_name"},
            ],
            "item_price": {"Standard Selling": price("Standard Selling"), "Standard Buying": price("Standard Buying")},
        }
        mapPath = os.path.join(self.tmp, "map.json")
        with open(mapPath, "w") as f:
            json.dump(mapping, f)

        src = os.path.join(self.tmp, "source.csv")
        with open(src, "w", newline="") as f:
            csv.writer(f).writerows([["Product #", "Description", "Rep. Cost"], ["P1", "Bolt", "5"], ["", "No code", "3"]])

        out = os.path.join(self.tmp, "out", "nested")  # does not exist yet
        summary = t.transformFile(src, output_dir=out, map_path=mapPath, template_dir=tdir)

        self.assertTrue(os.path.isdir(out))
        self.assertEqual((summary["item"]["rows_written"], summary["item"]["rows_rejected"]), (1, 1))
        self.assertEqual((summary["item_price"]["rows_written"], summary["item_price"]["rows_rejected"]), (2, 2))

        priceRows = readRows(summary["item_price"]["output_file"])
        self.assertEqual(priceRows[-2:], [["", "P1", "Standard Selling", "5"], ["", "P1", "Standard Buying", "5"]])
        self.assertEqual(len(readRows(summary["item_price"]["errors_file"])), 3)  # header + 2

    def test_missing_source_file_returns_none(self):
        self.assertIsNone(t.transformFile(os.path.join(self.tmp, "nope.csv")))


if __name__ == "__main__":
    unittest.main()
