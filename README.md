# Pocket Migrate

Moving your own transaction history should not mean handing your bank statement
to a cloud service, or trusting an importer that silently guesses dates and
deletes similar-looking transactions. Pocket Migrate is a local Python library
and CLI for previewing explicitly mapped CSV exports and migrating the selected
fields into a portable format.

## Try the fictional statement

Python 3.11+, standard library only at runtime. Run from a checkout:

```sh
python -m pocket_migrate preview examples/statement.csv --mapping examples/mapping.json
python -m pocket_migrate export examples/statement.csv --mapping examples/mapping.json > portable.json
python -m pocket_migrate export examples/statement.csv --mapping examples/mapping.json --format csv > portable.csv
```

The sample starts at INR 5,000.00, includes two different INR 250.00
debits, a repeat of the first debit and a INR 100.00 refund. It ends
at INR 4,600.00. There are three accepted transactions and one replay.
The two debits look the same apart from their IDs; neither is deleted.

Install locally with `python -m pip install .` (requires setuptools and wheel)
and use `pocket-migrate` instead of `python -m pocket_migrate`.
No package registry publication is implied.

## Mapping

See [mapping.json](examples/mapping.json). A caller supplies a stable
source namespace and account label, currency and scale, the source date
format, and four column mappings. The CSV is UTF-8 (with optional BOM),
comma-delimited, and uses a single signed decimal amount; negative means
outflow, positive inflow. Use null for the ID column only when none exists.
Opening balance is required; expected closing is optional (null).

Supported date formats are ISO YYYY-MM-DD, DD/MM/YYYY and MM/DD/YYYY,
explicitly selected. A currency scale is caller supplied (0–6), not checked
against a currency registry. Amounts are ASCII decimal strings; comma
grouping, exponent notation, whitespace, currency symbols, zero amounts,
and fractional values not exactly representable at the chosen scale are
rejected. Extra trailing zero digits are permitted. No rounding.

Identity is scoped to one namespace/account batch. An identical normalized
payload with the same nonempty ID is a replay. A conflicting payload is
an error. Distinct IDs remain distinct. Unidentified rows all remain
present; matching unidentified rows receive a review flag. There is no
persistent cross-file deduplication. Source row means logical data record
number, not necessarily physical line number.

The preview reports unmapped columns, source namespace/account, accepted
rows and minor-unit integer amounts, replay count, opening/net/closing
balances, and row-indexed diagnostics without echoing malformed values.
A failed or review-bearing preview has a provisional balance. A matching
closing balance alone is not proof of a complete or valid import.

## Export

Default JSON output includes the report and a mapping to use to re-import a
canonical CSV. CSV export is a portable subset (ID, ISO date, description,
signed exact decimal amount). To re-import it, save the JSON's
`reimport_mapping` object as a new mapping; keep the original source file.
Source row and replay counts will necessarily change when re-importing
deduplicated CSV, while accepted values, scope and closing balance remain
the same. A CSV alone does not carry account/currency metadata. It is not
a lossless copy of the original file: unmapped columns and replayed rows
are omitted, explicitly reported in preview.

Errors always block export. A missing-ID review also blocks unless
`--allow-review` is deliberately supplied. This option does not deduplicate
or mark the report clean. CSV export refuses formula-like text (including
leading whitespace before a formula prefix); use JSON for reviewed
text that cannot safely be exported to a spreadsheet. The guard isn't
a general spreadsheet security guarantee.

Preview exit codes: 0 clean, 2 hard error or unreadable input, 3 review.
Export exit codes: 0 success, 2 blocked or invalid input. Export prints
to stdout, so redirect only to a new intended file; shell redirection may
truncate existing files even on error.

## Library and tests

```python
from pathlib import Path
from pocket_migrate import load_mapping, preview

mapping = load_mapping(Path("examples/mapping.json").read_text())
report = preview(Path("examples/statement.csv").read_text(), mapping)
assert report["status"] == "ok"
assert report["closing_minor"] == 460000
```

```sh
python -m unittest discover -s tests -v
```

This is an offline technical preview, not an accounting ledger or
production bank integration. There is no network, bank login, real
statement data, automatic matching, refund-reference validation,
currency conversion, tax categorization, debit/credit split-column
adapter, OFX/QIF parser, or financial advice. It operates on one
account/currency per batch, up to 10 MiB and 50,000 logical records.
Retain original files and independently check migration results. Never
upload personal statements or customer data to issue trackers.

Apache-2.0. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
