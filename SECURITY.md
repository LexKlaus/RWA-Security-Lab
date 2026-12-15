# Security Policy

## Nature of this project

RWA Security Lab is an **educational simulation**. It contains deliberately simplified and, in later modules,
deliberately vulnerable-then-fixed code to teach security controls. It is unaudited, holds no real value, and must
never be deployed to a public blockchain or used with real assets, identities or credentials.

## Rules for using the lab

- Run it only on your own machine via the provided Docker Compose setup (all ports bind to `127.0.0.1`).
- Use only the synthetic accounts and data the lab generates. Never enter real personal data or real keys.
- Security tools in this repository (Slither, Semgrep, Gitleaks, Echidna, OWASP ZAP, Burp Suite) are to be pointed
  **only at this repository and its local services**. Do not scan or test external targets, third-party APIs,
  public RPC endpoints, bridges or production systems.
- Anvil's pre-funded accounts are public test keys. Treat any key that has ever been used in this lab as compromised.

## Reporting a vulnerability

If you find a security issue in the lab's own tooling (for example a guard that fails to prevent use against a
public network, or a secret accidentally committed), please open a private security advisory on the repository
hosting platform, or contact the maintainer privately. Please do not open a public issue for leaked secrets.

Intentionally vulnerable examples inside module `scenarios/` directories are not vulnerabilities in this sense;
they are labelled as such.

## Supported versions

Only the `main` branch is maintained.

## Disclaimer

Mapping lab controls to ISO/IEC 27001, NIST CSF 2.0, OWASP ASVS, OWASP API Security Top 10 or OWASP SCSVS is for
learning purposes. It does not imply compliance or certification.
