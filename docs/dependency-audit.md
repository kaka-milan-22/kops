# Dependency advisory verification

Baseline `28c8b5c`. Each row links to the GitHub Advisory Database range covering the baseline package. Fixed is the first patched release on that branch. The resolved lockfile is outside each listed range.

| Package | Before | After | Advisory | CVE alias | Affected | Fixed | Severity |
|---|---|---|---|---|---|---|---|
| anyio | 4.13.0 | 4.16.0 | [GHSA-5p39-cfhj-2xmp](https://github.com/advisories/GHSA-5p39-cfhj-2xmp) | CVE-2026-64847 | < 4.14.2 | 4.14.2 | medium |
| anyio | 4.13.0 | 4.16.0 | [GHSA-82r6-8w77-94w6](https://github.com/advisories/GHSA-82r6-8w77-94w6) | CVE-2026-63374 | < 4.14.2 | 4.14.2 | critical |
| certifi | 2026.4.22 | 2026.11.20 | [GHSA-6q48-6c7w-9gw2](https://github.com/advisories/GHSA-6q48-6c7w-9gw2) | CVE-2026-144304 | >= 2019.03.09, < 2026.10.18 | 2026.10.18 | critical |
| cryptography | 48.0.0 | 51.0.1 | [GHSA-537c-gmf6-5ccf](https://github.com/advisories/GHSA-537c-gmf6-5ccf) | — | >= 0.5.0, < 48.0.1 | 48.0.1 | high |
| cryptography | 48.0.0 | 51.0.1 | [GHSA-g6cj-pr64-35w5](https://github.com/advisories/GHSA-g6cj-pr64-35w5) | CVE-2026-69247 | >= 44.0.0, < 50.0.0 | 50.0.0 | high |
| cryptography | 48.0.0 | 51.0.1 | [GHSA-jwv3-5hgf-82ww](https://github.com/advisories/GHSA-jwv3-5hgf-82ww) | CVE-2026-69249 | >= 42.0.0, < 49.0.0 | 49.0.0 | high |
| cryptography | 48.0.0 | 51.0.1 | [GHSA-m2h6-j472-rp4c](https://github.com/advisories/GHSA-m2h6-j472-rp4c) | CVE-2026-69248 | >= 45.0.0, < 49.0.0 | 49.0.0 | medium |
| idna | 3.13 | 3.21 | [GHSA-65pc-fj4g-8rjx](https://github.com/advisories/GHSA-65pc-fj4g-8rjx) | CVE-2026-45409 | < 3.15 | 3.15 | medium |
| mcp | 1.27.0 | 1.30.0 | [GHSA-5h93-6whr-6q8j](https://github.com/advisories/GHSA-5h93-6whr-6q8j) | CVE-2026-116685 | >= 1.8.0, < 1.30.0 | 1.30.0 | medium |
| mcp | 1.27.0 | 1.30.0 | [GHSA-84m7-p3x7-pcfv](https://github.com/advisories/GHSA-84m7-p3x7-pcfv) | CVE-2026-59951 | >= 1.8.0, < 1.30.0 | 1.30.0 | medium |
| mcp | 1.27.0 | 1.30.0 | [GHSA-hvrp-rf83-w775](https://github.com/advisories/GHSA-hvrp-rf83-w775) | CVE-2026-52870 | >= 1.23.0, <= 1.27.1 | 1.27.2 | high |
| mcp | 1.27.0 | 1.30.0 | [GHSA-jpw9-pfvf-9f58](https://github.com/advisories/GHSA-jpw9-pfvf-9f58) | CVE-2026-52869 | <= 1.27.1 | 1.27.2 | high |
| mcp | 1.27.0 | 1.30.0 | [GHSA-qx49-fqc8-xw99](https://github.com/advisories/GHSA-qx49-fqc8-xw99) | CVE-2026-115563 | >= 1.9.1, < 1.30.0 | 1.30.0 | high |
| mcp | 1.27.0 | 1.30.0 | [GHSA-rwrf-2pqf-9j8j](https://github.com/advisories/GHSA-rwrf-2pqf-9j8j) | CVE-2026-116686 | >= 1.10.0, < 1.30.0 | 1.30.0 | medium |
| mcp | 1.27.0 | 1.30.0 | [GHSA-vj7q-gjh5-988w](https://github.com/advisories/GHSA-vj7q-gjh5-988w) | CVE-2026-59950 | < 1.28.1 | 1.28.1 | high |
| mcp | 1.27.0 | 1.30.0 | [GHSA-w4fh-qvv9-3v23](https://github.com/advisories/GHSA-w4fh-qvv9-3v23) | CVE-2026-116684 | >= 1.10.0, < 1.30.0 | 1.30.0 | medium |
| pydantic-settings | 2.14.0 | 2.16.4 | [GHSA-4xgf-cpjx-pc3j](https://github.com/advisories/GHSA-4xgf-cpjx-pc3j) | — | >= 2.12.0, < 2.14.2 | 2.14.2 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-2gx3-rcp4-g85q](https://github.com/advisories/GHSA-2gx3-rcp4-g85q) | CVE-2026-101917 | <= 2.13.0 | 2.14.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-42vr-xj54-vc7v](https://github.com/advisories/GHSA-42vr-xj54-vc7v) | CVE-2026-101918 | >= 2.0.0a1, <= 2.14.0 | 2.15.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-993g-76c3-p5m4](https://github.com/advisories/GHSA-993g-76c3-p5m4) | CVE-2026-48522 | >= 2.0.0, <= 2.12.1 | 2.13.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-9v7f-9g4p-ffgj](https://github.com/advisories/GHSA-9v7f-9g4p-ffgj) | CVE-2026-102267 | <= 2.13.0 | 2.14.0 | high |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-ffc3-869f-jxw9](https://github.com/advisories/GHSA-ffc3-869f-jxw9) | CVE-2026-102268 | <= 2.13.0 | 2.14.0 | critical |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-fhv5-28vv-h8m8](https://github.com/advisories/GHSA-fhv5-28vv-h8m8) | CVE-2026-48524 | >= 2.0.0, <= 2.12.1 | 2.13.0 | low |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-gvp8-978c-rx2q](https://github.com/advisories/GHSA-gvp8-978c-rx2q) | CVE-2026-103001 | >= 2.11.0, <= 2.13.0 | None | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-hxm8-2xgr-2p9m](https://github.com/advisories/GHSA-hxm8-2xgr-2p9m) | CVE-2026-102269 | <= 2.13.0 | 2.14.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-jq35-7prp-9v3f](https://github.com/advisories/GHSA-jq35-7prp-9v3f) | CVE-2026-48523 | >= 2.9.0, < 2.13.0 | 2.13.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-jwrc-g2q2-pq5p](https://github.com/advisories/GHSA-jwrc-g2q2-pq5p) | CVE-2026-102270 | <= 2.13.0 | 2.14.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-p4g4-x82p-q773](https://github.com/advisories/GHSA-p4g4-x82p-q773) | CVE-2026-102271 | >= 2.4.0, < 2.14.0 | 2.14.0 | high |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-pxh4-856f-4h89](https://github.com/advisories/GHSA-pxh4-856f-4h89) | — | <= 2.13.0 | 2.14.0 | high |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-w6j9-cwv2-h6wq](https://github.com/advisories/GHSA-w6j9-cwv2-h6wq) | CVE-2026-102274 | >= 2.9.0, <= 2.13.0 | 2.14.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-w7vc-732c-9m39](https://github.com/advisories/GHSA-w7vc-732c-9m39) | CVE-2026-48525 | >= 2.8.0, <= 2.12.1 | 2.13.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-x33g-cr3x-6449](https://github.com/advisories/GHSA-x33g-cr3x-6449) | CVE-2026-102275 | >= 2.1.0, <= 2.14.0 | 2.15.0 | medium |
| pyjwt | 2.12.1 | 2.15.1 | [GHSA-xgmm-8j9v-c9wx](https://github.com/advisories/GHSA-xgmm-8j9v-c9wx) | CVE-2026-48526 | < 2.13.0 | 2.13.0 | high |
| python-multipart | 0.0.27 | 0.0.34 | [GHSA-5rvq-cxj2-64vf](https://github.com/advisories/GHSA-5rvq-cxj2-64vf) | CVE-2026-53539 | < 0.0.30 | 0.0.30 | high |
| python-multipart | 0.0.27 | 0.0.34 | [GHSA-6jv3-5f52-599m](https://github.com/advisories/GHSA-6jv3-5f52-599m) | CVE-2026-53538 | < 0.0.30 | 0.0.30 | low |
| python-multipart | 0.0.27 | 0.0.34 | [GHSA-v9pg-7xvm-68hf](https://github.com/advisories/GHSA-v9pg-7xvm-68hf) | CVE-2026-53540 | < 0.0.31 | 0.0.31 | low |
| python-multipart | 0.0.27 | 0.0.34 | [GHSA-vffw-93wf-4j4q](https://github.com/advisories/GHSA-vffw-93wf-4j4q) | CVE-2026-53537 | < 0.0.30 | 0.0.30 | low |
| starlette | 1.0.0 | 1.10.0 | [GHSA-82w8-qh3p-5jfq](https://github.com/advisories/GHSA-82w8-qh3p-5jfq) | CVE-2026-54283 | >= 0.4.1, < 1.3.1 | 1.3.1 | high |
| starlette | 1.0.0 | 1.10.0 | [GHSA-86qp-5c8j-p5mr](https://github.com/advisories/GHSA-86qp-5c8j-p5mr) | CVE-2026-48710 | <= 1.0.0 | 1.0.1 | medium |
| starlette | 1.0.0 | 1.10.0 | [GHSA-jp82-jpqv-5vv3](https://github.com/advisories/GHSA-jp82-jpqv-5vv3) | CVE-2026-54282 | < 1.3.0 | 1.3.0 | low |
| starlette | 1.0.0 | 1.10.0 | [GHSA-wqp7-x3pw-xc5r](https://github.com/advisories/GHSA-wqp7-x3pw-xc5r) | CVE-2026-48818 | < 1.1.0 | 1.1.0 | high |
| starlette | 1.0.0 | 1.10.0 | [GHSA-x746-7m8f-x49c](https://github.com/advisories/GHSA-x746-7m8f-x49c) | CVE-2026-48817 | < 1.1.0 | 1.1.0 | medium |

The baseline contained 42 OSV-Scanner and 42 Trivy observations. Matching GHSA identifiers and CVE aliases yields 42 distinct advisories across nine packages. Each baseline version falls within the linked affected range.

## Runtime scope

The application imports FastMCP and Pydantic directly. MCP depends on AnyIO, pydantic-settings, Starlette, python-multipart and PyJWT with its crypto extra. HTTPX pulls in certifi and idna, AnyIO also uses idna, and PyJWT pulls in cryptography. Removing the CLI extra drops Typer and Rich from runtime. The dev group supplies pytest.

On macOS, importing the server loads MCP, AnyIO, pydantic-settings, Starlette, python-multipart and idna. This entry point uses stdio. The six tools execute local kubectl commands. The application configures no HTTP listener, multipart upload route, JWT verifier, OAuth client or experimental task handlers. Import and installation evidence alone cannot establish vulnerable function reachability. The audit covers the locked Python dependencies. A separately supplied kubectl, auth plugins, cluster configuration, release provenance and base OS vulnerabilities require their own assessment.
