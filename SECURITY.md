# Security reporting

If a change allows an unintended read or closure, record the affected revision, Python version, smallest synthetic input sequence, and the expected and observed effects. For a receipt issue, include a synthetic trace and the commitment used for verification.

For a published GitHub copy, use **Report a vulnerability** when the repository owner has enabled private reporting. Otherwise, open an issue requesting a private contact and share the details through that channel. Use synthetic records in reports. [GitHub private reporting](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately)

The [threat model](docs/threat-model.md) specifies the in-process trust assumptions and the guarantees this project tests.
