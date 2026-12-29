# VeriNexxa security audit

| Finding | Correction and evidence |
|---|---|
| Credential exposure in previous enterprise ZIP | Quarantined outside release outputs. Replaced the example values with blank provider keys. Rotate both keys if the prior archive was shared. |
| Anonymous reads accessed operator state | Public and read-only requests use separate seeded synthetic state. Tests confirmed operator policy and Risk rows, Claims exports and reviewer comments are invisible anonymously. |
| Inconsistent write boundaries | All public POST routes require the operator token. Read-only writes are denied. Local mode binds loopback. Origin and Host validation, auth throttling, mutation throttling and provider quotas guard the interface. |
| Upload and export risks | Bound file type and size, preserve uploaded bytes, validate multipart, neutralize spreadsheet prefixes, escape report HTML and separate authenticating exports. |
| Audit identity and persistence | Require a visible finding ID and its module before updating. SQLite serializes updates and skips identical repeat writes. Reviewer is an operator-supplied name. |

Credentials belong in environment secrets. Keep TLS and upstream connection limits at the reverse proxy, use one writer process per runtime directory and keep forwarded-header trust disabled except behind a verified loopback proxy. AI destinations are fixed and models have no execution API. Uploaded policy documents stay local. Explicit live requests can transmit operator-entered instructions and questions. PDF parsing has input and text bounds and occurs in-process. Multi-tenant identity, adversarial resource isolation, PHI handling certification and production penetration testing remain outside this audit.

