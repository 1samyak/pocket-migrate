"""CLI: preview an import or export portable JSON or CSV."""
import argparse
import json
import sys
from pathlib import Path
from .core import MAX_BYTES, InputError, preview, load_mapping, canonical_csv, format_minor


def _read(path, encoding):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise InputError("input exceeds size limit")
    return data.decode(encoding)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "export"):
        command = sub.add_parser(name)
        command.add_argument("csv")
        command.add_argument("--mapping", required=True)
        if name == "export":
            command.add_argument("--allow-review", action="store_true")
            command.add_argument("--format", choices=("csv", "json"), default="json")
    args = parser.parse_args(argv)
    try:
        mapping = load_mapping(_read(args.mapping, "utf-8"))
        report = preview(_read(args.csv, "utf-8-sig"), mapping)
        if args.command == "preview":
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return {"ok": 0, "error": 2, "review": 3}[report["status"]]
        if report["status"] == "error" or (report["status"] == "review" and not args.allow_review):
            raise InputError("export blocked: inspect preview first")
        if args.format == "csv":
            print(canonical_csv(report, allow_review=args.allow_review), end="")
        else:
            # Include mapping for subsequent CSV re-import; source namespace/account
            # remain explicit and transaction amounts are exact integer minor units.
            remap = dict(mapping)
            remap.update(date_format="%Y-%m-%d", columns={x:x for x in ("id","date","description","amount")})
            remap["expected_closing"] = format_minor(report["closing_minor"], report["scale"])
            print(json.dumps({"report": report, "reimport_mapping": remap},
                             ensure_ascii=False, indent=2))
        return 0
    except (InputError, OSError, UnicodeError) as exc:
        print(f"pocket-migrate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
