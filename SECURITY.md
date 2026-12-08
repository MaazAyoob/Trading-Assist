# Security Policy

## Project Security Scope

**Trading-Assist** is a **read-only analytical market research platform**:

- It consumes **public** exchange market data endpoints (Binance public REST & WebSocket streams).
- It has **zero automated order execution**, broker integration, or wallet/custody functionality.
- `ENABLE_PAPER_TRADING` and `ENABLE_LIVE_TRADING` default to `false`.
- API key fields (`BINANCE_API_KEY`, `BINANCE_API_SECRET`, `AI_API_KEY`) are optional placeholders and are **not required** to run the platform.

---

## Supported Versions

Security fixes are applied to the latest state of the `main` branch.

| Version / Branch | Supported |
| ---------------- | --------- |
| `main`           | Yes       |

---

## Reporting a Vulnerability

If you discover a security vulnerability (for example: dependency vulnerabilities, CORS misconfiguration, WebSocket DoS vectors, path traversal, or accidental secret exposure), please report it responsibly:

1. **Do not open a public GitHub issue** for unpatched security vulnerabilities.
2. **Preferred method**: Use **GitHub Private Vulnerability Reporting** under the **Security** tab of [MaazAyoob/Trading-Assist](https://github.com/MaazAyoob/Trading-Assist/security) (if enabled), or contact the repository maintainer via GitHub.
3. **Include in your report**:
   - Affected component, endpoint, or file path
   - Clear reproduction steps or proof of concept
   - Potential security impact and any suggested remediation

We will acknowledge receipt, investigate the report, and coordinate a fix before public disclosure.

---

## Security Best Practices for Self-Hosting

- Set `DEBUG=false` in production environments.
- Restrict `BACKEND_CORS_ORIGINS` to your exact frontend domain(s) rather than wildcard origins.
- Never commit `.env` files, private API keys, or local SQLite databases (`*.db`) to version control.
- Run the backend behind HTTPS/WSS termination (e.g., Render, Fly.io, or reverse proxy) when serving a remote frontend.
