---
date: 2026-12-11 13:45:00+01:00
title: A JSON contract for validating CSV files
---

# A JSON contract for validating CSV files

CSV is still the most common way data arrives at a data platform: exports from source systems, partner drops in object storage, files attached to emails. It is also the least predictable. The separator changes, someone saves the file as Windows-1252, a date comes in as `30/02/2026`, and a load job fails at 3 a.m. halfway through a file.

A pattern I like is to describe every incoming CSV feed with a small **JSON contract**, and to validate each file against it before anything is loaded. Rows that pass go on to the next step. Rows that fail are written to a separate **error file**, with the line number and the reason, so nothing is silently dropped and the good data isn't blocked by a few bad rows.

> **Try it live:** [open the demo](https://titash.github.io/csv-contract-pipeline/) to edit a CSV and its contract, run the pipeline, and see the error records it separates out. The code is on GitHub at [titash/csv-contract-pipeline](https://github.com/titash/csv-contract-pipeline).
>
> The demo needs no server. Your browser downloads [Pyodide](https://pyodide.org/), a build of Python compiled to WebAssembly, and runs the same Python validator locally, so your CSV never leaves your machine.

## The contract

The contract has two parts: how to *read* the file, and what each *column* must contain.

```json
{
  "contract": "customers",
  "version": "1.0.0",
  "file": {
    "encoding": "utf-8",
    "delimiter": ";",
    "text_qualifier": "\"",
    "escape_char": null,
    "has_header": true,
    "line_terminator": "\n",
    "null_values": [
      "",
      "NULL"
    ],
    "decimal_separator": ".",
    "skip_rows": 0
  },
  "columns": [
    {
      "name": "customer_id",
      "type": "bigint",
      "nullable": false,
      "unique": true
    },
    {
      "name": "first_name",
      "type": "nvarchar",
      "length": 50,
      "nullable": false
    },
    {
      "name": "email",
      "type": "varchar",
      "length": 254,
      "nullable": true,
      "pattern": "^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$"
    },
    {
      "name": "age",
      "type": "int",
      "nullable": true,
      "min": 0,
      "max": 150
    },
    {
      "name": "balance",
      "type": "decimal",
      "precision": 12,
      "scale": 2,
      "nullable": false
    },
    {
      "name": "is_active",
      "type": "bit",
      "nullable": false
    },
    {
      "name": "created_at",
      "type": "datetime2",
      "format": "%Y-%m-%d %H:%M:%S",
      "nullable": false
    }
  ]
}
```

### File-level settings

| Key | What it controls |
|---|---|
| `encoding` | How bytes are decoded, for example `utf-8`, `utf-16` or `cp1252`. |
| `delimiter` | The field separator: `,`, `;`, `\t`, `|`. |
| `text_qualifier` | The quote character that wraps values containing the separator, usually `"`. |
| `escape_char` | The escape character, if the source escapes quotes instead of doubling them (`""`). |
| `has_header` | Whether the first row is a header. If it is, it must match the contract's column names. |
| `line_terminator` | `\n` or `\r\n`, for writing output files the same way. |
| `null_values` | Which raw strings mean "no value", for example an empty string or `NULL`. |
| `decimal_separator` | `.` or `,` for decimal numbers. |
| `skip_rows` | Rows to skip before the header, such as banners added by some exports. |

### Column-level types

The types follow SQL Server names, because that's where many of these files end up. You can just as easily map them to PostgreSQL or BigQuery types.

| Contract type | Rule | Example |
|---|---|---|
| `bit` | `0` or `1` | `1` |
| `int` | whole number from -2,147,483,648 to 2,147,483,647 | `42` |
| `bigint` | whole number within the 64-bit range | `9007199254740993` |
| `decimal` | fits `precision` and `scale`, for example `decimal(12,2)` | `1200.50` |
| `varchar` | ASCII text no longer than `length` | `anna@example.com` |
| `nvarchar` | Unicode text no longer than `length` | `Björn` |
| `datetime2` | parses with the column's `format` | `2026-01-05 09:15:00` |

Each column can also set `nullable`, `unique`, `min`, `max` and a regex `pattern`.

## The validator

This is a complete, dependency-free Python validator. It reads the file with the contract's dialect, checks every value, and writes two files: `<name>.valid.csv` and `<name>.errors.csv`.

```python
"""Validate a CSV file against a JSON contract.

Valid rows go to <name>.valid.csv. Invalid rows go to
<name>.errors.csv with the line number and the reasons
the row was rejected.

Usage: python validate_csv.py contract.json input.csv
"""

import csv
import json
import re
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

INT_RANGES = {
    "tinyint": (0, 255),
    "smallint": (-(2**15), 2**15 - 1),
    "int": (-(2**31), 2**31 - 1),
    "bigint": (-(2**63), 2**63 - 1),
}


def check_value(raw, col, file_cfg):
    """Return an error message, or None if valid."""
    name, kind = col["name"], col["type"]
    if raw in file_cfg.get("null_values", [""]):
        return (
            None
            if col.get("nullable", True)
            else f"{name}: required"
        )

    if kind in INT_RANGES:
        if not re.fullmatch(r"[+-]?\d+", raw):
            return f"{name}: '{raw}' is not an {kind}"
        lo, hi = INT_RANGES[kind]
        value = int(raw)
        if not lo <= value <= hi:
            return (
                f"{name}: {value} out of {kind} range"
            )
    elif kind == "decimal":
        try:
            value = Decimal(
                raw.replace(
                    file_cfg.get(
                        "decimal_separator", "."
                    ),
                    ".",
                )
            )
        except InvalidOperation:
            return f"{name}: '{raw}' is not a decimal"
        if not value.is_finite():
            return f"{name}: '{raw}' is not a decimal"
        p, s = col.get("precision", 18), col.get(
            "scale", 0
        )
        _, digits, exp = value.as_tuple()
        scale = max(-exp, 0)
        if scale > s or len(digits) - scale > p - s:
            return f"{name}: {raw} > decimal({p},{s})"
    elif kind == "bit":
        if raw not in ("0", "1"):
            return (
                f"{name}: '{raw}' is not a bit (0 or 1)"
            )
        value = int(raw)
    elif kind in ("date", "datetime2"):
        fmt = col.get(
            "format",
            (
                "%Y-%m-%d"
                if kind == "date"
                else "%Y-%m-%d %H:%M:%S"
            ),
        )
        try:
            value = datetime.strptime(raw, fmt)
        except ValueError:
            return (
                f"{name}: '{raw}' does not match {fmt}"
            )
    elif kind in (
        "varchar",
        "nvarchar",
        "char",
        "nchar",
    ):
        value = raw
        if (
            kind in ("varchar", "char")
            and not raw.isascii()
        ):
            return f"{name}: non-ASCII text in {kind}"
        if "length" in col and len(raw) > col["length"]:
            return f"{name}: over {col['length']} chars"
        if "pattern" in col and not re.fullmatch(
            col["pattern"], raw
        ):
            return f"{name}: '{raw}' fails the pattern"
    else:
        return (
            f"{name}: unknown type '{kind}' in contract"
        )

    if "min" in col and value < col["min"]:
        return f"{name}: {value} < min {col['min']}"
    if "max" in col and value > col["max"]:
        return f"{name}: {value} > max {col['max']}"
    return None


def check_unique(row, columns, seen):
    """Track unique columns; report repeated values."""
    errors = []
    for col, raw in zip(columns, row):
        if col["name"] not in seen:
            continue
        if raw in seen[col["name"]]:
            errors.append(
                f"{col['name']}: duplicate '{raw}'"
            )
        seen[col["name"]].add(raw)
    return errors


def validate(contract_path, csv_path):
    contract = json.loads(
        Path(contract_path).read_text(encoding="utf-8")
    )
    cfg, columns = contract["file"], contract["columns"]
    names = [c["name"] for c in columns]
    dialect = dict(
        delimiter=cfg.get("delimiter", ","),
        quotechar=cfg.get("text_qualifier") or '"',
        escapechar=cfg.get("escape_char"),
        doublequote=cfg.get("escape_char") is None,
    )
    src = Path(csv_path)
    valid_path = src.with_suffix(".valid.csv")
    error_path = src.with_suffix(".errors.csv")
    seen = {
        c["name"]: set()
        for c in columns
        if c.get("unique")
    }
    counts = {"valid": 0, "errors": 0}

    with open(
        src,
        newline="",
        encoding=cfg.get("encoding", "utf-8"),
    ) as fin, open(
        valid_path, "w", newline="", encoding="utf-8"
    ) as fok, open(
        error_path, "w", newline="", encoding="utf-8"
    ) as ferr:
        reader = csv.reader(fin, **dialect)
        ok = csv.writer(fok, **dialect)
        bad = csv.writer(ferr, **dialect)
        for _ in range(cfg.get("skip_rows", 0)):
            next(reader, None)
        if cfg.get("has_header", True):
            header = next(reader, [])
            if header != names:
                raise SystemExit(
                    f"Bad header: {header}"
                )
        ok.writerow(names)
        bad.writerow(["line_number", *names, "errors"])

        n = len(columns)
        for row in reader:
            line = reader.line_num
            if len(row) != n:
                errors = [f"{len(row)} of {n} fields"]
            else:
                errors = [
                    e
                    for raw, col in zip(row, columns)
                    if (e := check_value(raw, col, cfg))
                ]
                if not errors:
                    errors = check_unique(
                        row, columns, seen
                    )
            if errors:
                bad.writerow(
                    [line, *row, " | ".join(errors)]
                )
                counts["errors"] += 1
            else:
                ok.writerow(row)
                counts["valid"] += 1

    print(
        f"{counts['valid']} valid rows -> {valid_path}"
    )
    print(
        f"{counts['errors']} error rows -> {error_path}"
    )
    return counts


if __name__ == "__main__":
    validate(sys.argv[1], sys.argv[2])
```

## Trying it out

Here's a small file with a few deliberate problems:

```text
customer_id;first_name;email;age;balance;is_active;created_at
1;Anna;anna@example.com;34;1200.50;1;2026-01-05 09:15:00
2;Björn;not-an-email;41;99.99;1;2026-01-06 10:00:00
3;Chen;chen@example.com;-4;10.00;0;2026-01-07 11:30:00
4;"Dana; Jr.";;;5.5;1;2026-01-08 12:00:00
5;Eli;eli@example.com;29;abc;1;2026-02-30 08:00:00
1;Fay;fay@example.com;22;3.00;1;2026-01-09 13:45:00
6;Gus;gus@example.com;50;7.00;yes;2026-01-10 14:00:00
7;Hal;hal@example.com;31;1.00;1
```

```text
$ python validate_csv.py contract.json customers.csv
2 valid rows -> customers.valid.csv
6 error rows -> customers.errors.csv
```

`customers.errors.csv` explains every rejected row:

```text
line_number;customer_id;first_name;email;age;balance;is_active;created_at;errors
3;2;Björn;not-an-email;41;99.99;1;2026-01-06 10:00:00;email: 'not-an-email' fails the pattern
4;3;Chen;chen@example.com;-4;10.00;0;2026-01-07 11:30:00;age: -4 < min 0
6;5;Eli;eli@example.com;29;abc;1;2026-02-30 08:00:00;balance: 'abc' is not a decimal | created_at: '2026-02-30 08:00:00' does not match %Y-%m-%d %H:%M:%S
7;1;Fay;fay@example.com;22;3.00;1;2026-01-09 13:45:00;customer_id: duplicate '1'
8;6;Gus;gus@example.com;50;7.00;yes;2026-01-10 14:00:00;is_active: 'yes' is not a bit (0 or 1)
9;7;Hal;hal@example.com;31;1.00;1;6 of 7 fields
```

A few things are worth pointing out:

- Row 4 (`"Dana; Jr."`) is **valid**. The text qualifier protects the `;` inside the name, and the empty `email` and `age` are allowed because those columns are nullable.
- Row 6 collects **all** of its problems (a bad decimal *and* an impossible date), so the source team can fix them in one go.
- `2026-02-30` fails because it isn't a real date, not just because of its format.
- The short last row is caught before any column checks run.

## Taking it further

- **Validate the contract itself.** Write a JSON Schema for the contract, so a typo like `"tpye"` fails in CI instead of at load time.
- **Version contracts.** Keep them in Git next to the pipeline code, and bump `version` whenever the source changes its layout.
- **Quarantine, don't delete.** In an object-storage landing zone, write error files to a `quarantine/` prefix and alert on the error rate, not just on failures.
- **Watch the edges.** SQL Server's `datetime2` allows 7 fractional digits, but Python's `%f` reads 6. Decide which precision you accept, and state it in `format`.
- **Stream large files.** The validator processes one row at a time, so memory stays flat. Only the `unique` check keeps values in memory; for very large files, use a database or a Bloom filter instead.

A contract like this turns "the file looked wrong" into a precise, reviewable list of problems. It also gives the source system's owners something concrete to agree to.

**Next:** try the [live demo](https://titash.github.io/csv-contract-pipeline/), or read its [roadmap](https://github.com/titash/csv-contract-pipeline/blob/main/ROADMAP.md) for the features above.
