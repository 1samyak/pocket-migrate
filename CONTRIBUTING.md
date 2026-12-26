# Contributing

Start with a small fictional CSV and its explicit mapping. Explain the
expected accepted rows, balance and diagnostic. Do not include real
statements, financial identifiers, tokens or private provider exports.
Run `python -m unittest discover -s tests -v` before submitting. A new
mapping format must preserve exact amount, source namespace, dates and
identity semantics; never switch to fuzzy automatic deduplication.
