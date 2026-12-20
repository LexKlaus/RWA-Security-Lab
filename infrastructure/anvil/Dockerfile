# Local Anvil node for the RWA Security Lab.
#
# Why not the upstream ghcr.io/foundry-rs/foundry image? It is fine to use, but building from the pinned
# release tarball lets BuildKit verify a SHA-256 that we recorded ourselves (ADR-0003), and keeps the base
# image pinned by digest. To upgrade: change FOUNDRY_VERSION and BOTH checksums together.
ARG FOUNDRY_VERSION=v1.10.1
ARG BASE=debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

FROM ${BASE} AS fetch-amd64
ARG FOUNDRY_VERSION
ADD --checksum=sha256:577ba5548f74748c7e75bd324a98084b8812b1a34001b5c9527c832975ad06bc \
    https://github.com/foundry-rs/foundry/releases/download/${FOUNDRY_VERSION}/foundry_${FOUNDRY_VERSION}_linux_amd64.tar.gz \
    /tmp/foundry.tgz

FROM ${BASE} AS fetch-arm64
ARG FOUNDRY_VERSION
ADD --checksum=sha256:a040ac0f6ec0953ede57a7a130d46b43f185a5167feb69856e37ef03710b230d \
    https://github.com/foundry-rs/foundry/releases/download/${FOUNDRY_VERSION}/foundry_${FOUNDRY_VERSION}_linux_arm64.tar.gz \
    /tmp/foundry.tgz

# TARGETARCH is set by BuildKit (amd64 or arm64); other architectures fail the build on purpose.
FROM fetch-${TARGETARCH} AS final
COPY healthcheck.sh /tmp/healthcheck.sh
# The tr step strips Windows CR characters: a CRLF checkout (or an editor that saved CRLF) would otherwise
# make the shebang "/bin/bash\r" and the healthcheck fails with "exec ... no such file or directory".
# .gitattributes forces LF as well; this keeps the image correct however the file reached the build context.
RUN tar -xzf /tmp/foundry.tgz -C /usr/local/bin anvil \
 && rm /tmp/foundry.tgz \
 && tr -d '\r' < /tmp/healthcheck.sh > /usr/local/bin/lab-healthcheck \
 && rm /tmp/healthcheck.sh \
 && chmod 0555 /usr/local/bin/lab-healthcheck \
 && useradd --create-home --uid 10001 anvil

USER anvil
EXPOSE 8545
# Liveness plus a check that the node reports the expected lab chain id (see healthcheck.sh).
HEALTHCHECK --interval=5s --timeout=5s --retries=20 CMD ["/usr/local/bin/lab-healthcheck"]
ENTRYPOINT ["sh", "-c", "exec anvil --host 0.0.0.0 --port 8545 --chain-id ${ANVIL_CHAIN_ID:-31337} --hardfork ${ANVIL_HARDFORK:-osaka} --accounts ${ANVIL_ACCOUNTS:-10} ${ANVIL_EXTRA_ARGS:-}"]
