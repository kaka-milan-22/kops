# Changelog

## v0.1.3 — CI and Wheel provenance

GitHub Actions builds one Wheel and verifies its SHA256 before testing it on native Linux AMD64 and ARM64 runners. Both runners check discovery of all six MCP tools and exercise a simulated Forbidden response. They also verify the container with a read-only root filesystem, networking disabled and UID/GID 65532.

CI audits the installed dependencies in the locked test, locked runtime and clean Wheel environments and records CycloneDX SBOMs. Successful pushes to master issue a GitHub artifact attestation for the tested Wheel.

## v0.1.2 — Security hardening

### Dependency security

OSV-Scanner and Trivy previously reported 84 observations across nine Python packages. Matching GHSA and CVE aliases identified 42 distinct advisories. Upgrading all nine packages reduced the observations to zero. MCP SDK is now 1.30.0. The server uses the core SDK without the CLI extra. The full uv.lock is included, with no advisory ignores or severity overrides.

### Read-only tool hardening

The six MCP tool names, call interfaces and Kubernetes RBAC requirements are unchanged. Positional arguments reject leading hyphens. Each kubectl subprocess has a 30-second deadline and a combined stdout/stderr limit of 4 MiB. Each server process allows eight concurrent kubectl processes and two concurrent aggregate queries.

### Container

The Dockerfile pins the base image by multi-platform OCI index digest. Both linux/arm64 and linux/amd64 passed MCP initialize, tools/list and a simulated Forbidden call with networking disabled, a read-only root filesystem and UID/GID 65532.

### Behavior changes

- Failed or unexecuted queries return null for the corresponding summary count. Zero indicates a successful query with an empty result.
- kubectl failures return a classified error. Raw stderr stays out of MCP responses.
- ConfigMap, Secret and unrecognized resource kinds return a safe summary from describe.
- The container runs as UID/GID 65532 by default. Existing KUBECONFIG mounts may need a different mount path or file permissions. Grant read access only to the intended runtime identity.

### Security scope

Use a dedicated KUBECONFIG with least-privilege RBAC. Read-only access can expose sensitive data, including application-written secrets in workload logs. These diagnostic tools do not detect every Kubernetes security issue.
