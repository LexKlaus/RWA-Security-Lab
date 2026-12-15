# Contributing

## Ground rules

1. **No real data, keys or credentials.** Synthetic data only. Never commit `.env`. Gitleaks runs in CI.
2. **Threat model first.** New functionality starts with an update to `01-threat-modeling/model/` (threats,
   controls, requirements), followed by `make threat-model`.
3. **Evidence over claims.** Do not mark a control `implemented` or a test case `Pass` unless the test was executed;
   store the output under the module's `evidence/` directory and reference it.
4. **Shared code once.** Solidity in `contracts/src`, Python in `backend/app`. Modules import, never copy.
5. **Pin everything.** New dependencies need exact versions (lock files, digests, commit SHAs) and an ADR note if
   security-relevant.

## Workflow

```bash
make bootstrap        # install pinned Python deps
make test             # all tests
make threat-model     # validate + regenerate generated docs
make security         # Slither, Semgrep, Gitleaks (if installed)
```

Commit messages: imperative mood, reference IDs where relevant (e.g. `Add claim expiry check (CTL-08, TM-008)`).

## Conventions

| Item | Convention |
|---|---|
| Solidity | 0.8.39 exact pragma, custom errors `Contract__Reason`, NatSpec on public functions, `forge fmt` |
| Solidity tests | `test_<TESTID>_<Behaviour>`, `testFuzz_...`, `invariant_...` |
| Python | ruff (lint + format), type hints, pytest `test_<TESTID>_<behaviour>` |
| Docs | Each module README has the 15 mandatory sections; generated files carry a banner and are not hand-edited |
| IDs | TM-xxx threats, CTL-xx controls, SR-xx security requirements, BR-xx business requirements, TB-xx trust boundaries, DF-xx data flows, A-* assets |
