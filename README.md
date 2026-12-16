## Csv Transformation

Maps a product CSV from another system into ERPNext Data Import Template files
(Item and Item Price), ready to upload with Data Import.

> Note: the bundled templates are the legacy (v11/v12-era) Data Import Template
> format, where row 16 holds the field names.

#### Usage

Install the app, then:

```
bench --site <site_name> execute csv_transformation.basic_transform.transform.transformFile \
    --args "['/path/to/source.csv']"
```

Optional keyword arguments (pass with `--kwargs`):

| Argument | Default | Purpose |
|---|---|---|
| `output_dir` | `basic_transform/output` | Where files are written. Created if missing |
| `map_path` | `json_maps/item-data.json` | Column mapping rules |
| `template_dir` | `basic_transform/data` | Folder with `<key>.csv` templates |

Example: `--kwargs "{'output_dir': '/tmp/erpnext-import'}"`

#### Output

For each key in the mapping (`item`, `item_price`):

- `<key>.csv` is the filled template to upload.
- `<key>_errors.csv` lists rejected rows (row number, price list, reason, original data).
  It is only written when there are rejected rows.

A row is rejected when it has fewer columns than the header, or when a required
value is missing: `item_code` is always required, and any rule can add
`"required": true` in the mapping.

#### Mapping rules

Each rule is `{"source": <CSV column>, "destination": <ERPNext field>, "default": <optional>, "required": <optional>}`.
If the cell is empty or the column is missing, the default is used. A key whose value
is an object of rule lists (like `item_price`) writes one row per group for every source row.

#### Sample

`basic_transform/data/sample-item-master.csv` is a small sample; its last row is
rejected on purpose.

#### Tests

```
bench --site <site_name> run-tests --app csv_transformation
# or, without a bench:
python -m unittest discover -s csv_transformation/basic_transform/tests -t .
```

#### License

MIT
