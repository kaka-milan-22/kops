# kops — read-only kubectl MCP server.
#
# This image exists so registries (e.g. Glama) can build the server, start it,
# and exercise MCP introspection (initialize + tools/list) without a cluster:
# tools are registered statically and kubectl is only invoked at tool-CALL time,
# so the server starts and introspects fine with no kubeconfig present.
#
# For ACTUAL use, the container needs `kubectl` on PATH and a kubeconfig mounted
# (e.g. -e KUBECONFIG=/config/readonly -v /path/to/readonly:/config/readonly:ro); kubectl is intentionally not baked in to keep
# the image small and version-neutral.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim@sha256:531f855bda2c73cd6ef67d56b733b357cea384185b3022bd09f05e002cd144ca

WORKDIR /app

# Install dependencies against the locked set first (better layer caching),
# then the project itself.
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --frozen --no-dev

# Run the installed server directly so startup works on a read-only filesystem.
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
USER 65532:65532
ENTRYPOINT ["/app/.venv/bin/kops"]
