# Test runner image: the lab's whole automated test suite without installing Foundry, Python or uv on the host.
# Built from the repository root (see docker-compose.yml, profile "tests"); the repository itself is bind-mounted
# at run time, so the image holds only pinned tools and dependencies (ADR-0003). linux/amd64 only (the pinned
# solc release binary is amd64).
#
#   docker compose --profile tests run --rm tests
#
ARG FOUNDRY_VERSION=v1.10.1
FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
ARG FOUNDRY_VERSION

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
# Foundry release tarball and solc static binary, both checksum-verified by BuildKit.
ADD --checksum=sha256:577ba5548f74748c7e75bd324a98084b8812b1a34001b5c9527c832975ad06bc \
    https://github.com/foundry-rs/foundry/releases/download/${FOUNDRY_VERSION}/foundry_${FOUNDRY_VERSION}_linux_amd64.tar.gz \
    /tmp/foundry.tgz
ADD --checksum=sha256:b8b0642d46838575d3177628b685564b52f51f2aee546cb4dce781951d23c666 \
    https://github.com/argotorg/solidity/releases/download/v0.8.39/solc-static-linux \
    /root/.svm/0.8.39/solc-0.8.39
# Echidna 2.4.0 (Phase 4 property tests). The release publishes no checksum file; this digest was recorded when
# the tarball was first downloaded on 2026-12-28 (trust on first use, see ADR-0013).
ADD --checksum=sha256:a77a90501dd6269e12807156e9d409b160ce0c87fbb36fe323a896a4fb7a2d1d \
    https://github.com/crytic/echidna/releases/download/v2.4.0/echidna-2.4.0-x86_64-linux.tar.gz \
    /tmp/echidna.tgz
RUN tar -xzf /tmp/foundry.tgz -C /usr/local/bin forge anvil cast \
 && tar -xzf /tmp/echidna.tgz -C /usr/local/bin echidna \
 && rm /tmp/foundry.tgz /tmp/echidna.tgz \
 && chmod 0755 /root/.svm/0.8.39/solc-0.8.39 \
 && ln -s /root/.svm/0.8.39/solc-0.8.39 /usr/local/bin/solc \
 && pip install --no-cache-dir uv==0.11.32

# Three locked environments: repository tools (threat model, role matrix, layout checker), the backend, and
# crytic-compile for Echidna.
WORKDIR /opt/deps
COPY pyproject.toml uv.lock ./tools/
COPY backend/pyproject.toml backend/uv.lock ./backend/
COPY infrastructure/echidna/pyproject.toml infrastructure/echidna/uv.lock ./echidna/
RUN cd tools && UV_PROJECT_ENVIRONMENT=/opt/venv-tools uv sync --frozen --no-install-project \
 && cd ../backend && UV_PROJECT_ENVIRONMENT=/opt/venv-backend uv sync --frozen --no-install-project \
 && cd ../echidna && UV_PROJECT_ENVIRONMENT=/opt/venv-echidna uv sync --frozen --no-install-project
ENV PATH="$PATH:/opt/venv-echidna/bin"

COPY infrastructure/test-runner/run-tests.sh /usr/local/bin/run-tests
RUN tr -d '\r' < /usr/local/bin/run-tests > /usr/local/bin/lab-run-tests && chmod 0555 /usr/local/bin/lab-run-tests \
 && rm /usr/local/bin/run-tests
WORKDIR /repo
ENTRYPOINT ["/usr/local/bin/lab-run-tests"]
