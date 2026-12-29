# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability, exposed credential, or data-isolation issue in VeriNexxa, please report it privately to the repository maintainer via GitHub Security Advisories (do not open a public issue containing exploit details, secrets, or sensitive data).

Include:

- A concise description of the issue and affected component or route.
- Steps to reproduce using synthetic data only.
- Potential impact and any suggested remediation.

## Security Model and Boundaries

VeriNexxa is an Enterprise MVP designed around explicit trust boundaries:

- **Demo isolation:**
  - `local` mode binds to loopback (`127.0.0.1`) for single-operator local use.
  - `public` mode serves anonymous visitors an isolated synthetic workspace; all state-changing `POST` routes and operator reads/exports require `CLAIMGUARD_ADMIN_TOKEN`.
  - `readonly` mode serves the synthetic workspace and blocks all write operations.
- **Credential handling:** Real provider keys (`GEMINI_API_KEY`, `GROQ_API_KEY`) and `CLAIMGUARD_ADMIN_TOKEN` belong exclusively in ignored `.env` files or hosting secret managers. `.env.example` contains blank placeholder values only.
- **AI data minimization:** External LLM calls are strictly opt-in. Only short operator-entered policy instructions or draft metadata (and eligible synthetic passages during explicit Policy Q&A) are transmitted. Claim rows, identifiers, restricted CMS tables, and uploaded documents stay local.
- **Input, upload, and export protections:** Request size caps, `Content-Length` checks, multipart boundary validation, file-type allowlists, CSV formula-prefix neutralization, escaped HTML reports, CSP headers (including external print script), Host/Origin checks, auth/mutation throttling, and daily AI caps are enforced server-side.
- **Prior credential incident:** An earlier pre-audit enterprise ZIP contained live credential values in `.env.example`. That archive was quarantined outside release outputs and replaced with blank placeholders; both provider keys must be rotated if the prior archive was ever shared.

## Out of Scope

The current MVP does not provide multi-tenant SSO/RBAC identity, PHI/HIPAA compliance certification, adversarial resource isolation between untrusted tenants, or production penetration testing. Keep public deployments synthetic until hardened behind a verified TLS reverse proxy and dedicated identity layer.

For detailed audit notes, see [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md).
