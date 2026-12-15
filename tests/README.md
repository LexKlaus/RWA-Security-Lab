# Repository-wide tests

Hygiene tests that protect the whole repository (test IDs `REPO-xx`): required files, module structure, Compose
security posture, pinned CI actions, absence of key material. Module- and component-specific tests live next to
their code (`contracts/test`, `backend/tests`, `NN-module/tests`). Run with `make test-python`.
