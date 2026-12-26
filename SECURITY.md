# Security

This package runs locally and deliberately needs no credentials or network.
It is a technical preview, not a hardened multi-tenant service. CSV and JSON
inputs are untrusted; keep original files and inspect diagnostics before
using exports. The CLI accepts bounded input and rejects formula-like CSV
text rather than rewriting it. No spreadsheet is guaranteed safe.

Report security issues through GitHub's private vulnerability reporting if
enabled; otherwise describe the problem without sensitive input and request
a private channel. Only share minimal synthetic reproductions.
