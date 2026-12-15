# ADR-0006 Threat model as validated code

- Status: Accepted (2026-12-15)

**Context.** Diagram-only threat models drift from reality and cannot be checked automatically. Financial
institutions expect traceability from threats to requirements, controls and test evidence.

**Decision.** The threat model is YAML validated against a JSON Schema plus semantic rules (V-01..V-10) by
`01-threat-modeling/tmtool`. Risk register, control matrix, security requirements and data-flow diagram are
generated from it; CI fails on drift. OWASP Threat Dragon remains the visual tool of choice for workshops; a
Threat Dragon export is planned (not produced in Phase 1).

**Consequences.** + Traceability and repeatability; the validator found real gaps during Phase 1 (see Module 01
README §11). - Contributors edit YAML instead of drawing; generated Markdown must not be edited by hand.
