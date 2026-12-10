# kops

[![Listed on awesome-remote-mcp-servers](https://img.shields.io/badge/Listed_on-awesome--remote--mcp--servers-blue?logo=github)](https://github.com/Appnova-EU-OU/awesome-remote-mcp-servers)

Read-only `kubectl` helper exposed to Claude Code via MCP. Six tools, all strictly read-only — verbs (`get`, `describe`, `logs`) are hardcoded; user input only fills argument values, never the verb itself.

![kops quickstart](docs/quickstart.gif)

| Tool | What it does |
|------|------|
| `k8s_get` | List/fetch resources, returns summarized key fields per kind |
| `k8s_describe` | `kubectl describe` text output for one resource |
| `k8s_logs` | Pod logs with `tail` / `since` / `previous` flags |
| `k8s_events` | Recent events filtered by namespace / kind / name |
| `k8s_triage` | ⭐ One-shot cluster health scan — start here for diagnostics |
| `k8s_inventory` | ⭐ One-shot comprehensive snapshot — start here for documentation / audits |

## Why

`kubectl` over Bash gives Claude text tables that need re-parsing every turn. Wrapping it as MCP returns **structured JSON** Claude can reason over directly — fewer tokens, fewer parse errors, and built-in safety boundaries (read-only verbs, name validation, output size caps).

Two aggregator tools (`k8s_triage`, `k8s_inventory`) compress common multi-step queries into single round-trips:

- `k8s_triage` — "what's broken?" → 4 concurrent kubectl calls, returns problem pods + warning events + unhealthy nodes + stale deployments
- `k8s_inventory` — "show me everything" → 14+ kubectl queries using up to eight workers, returns cluster-wide snapshot grouped by namespace. Replaces ~50 individual `k8s_get` calls (~6× faster end-to-end for cluster docs).

## Install v0.1.3

Install the public wheel on Python 3.13:

```bash
uv tool install --python 3.13 https://github.com/kaka-milan-22/kops/releases/download/v0.1.3/kops-0.1.3-py3-none-any.whl
```

For a reproducible environment using the release lockfile, use the tagged checkout below. See [v0.1.2 behavior changes](CHANGELOG.md#behavior-changes).

Requires [`uv`](https://docs.astral.sh/uv/) and `kubectl` in your `PATH`.

```bash
git clone --branch v0.1.3 --depth 1 https://github.com/kaka-milan-22/kops.git
cd kops
uv sync --locked
```

> The commands below use `/path/to/kops` for the absolute path of this clone —
> replace it with your actual path (e.g. the output of `pwd` run from inside the
> cloned directory). `uv --directory` needs an absolute path.

## Smoke test (no cluster needed)

MCP requires a handshake (`initialize` → `notifications/initialized`) before any business request, so a bare `tools/list` over stdin is rejected with `Received request before initialization was complete`. Feed all three messages in order:

```bash
{
  printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"smoke","version":"0"}}}'
  printf '%s\n' '{"jsonrpc":"2.0","method":"notifications/initialized"}'
  printf '%s\n' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
} | uv run kops
```

Expect: an `initialize` response, then a `tools/list` response listing the **6 tools** with input schemas. (The notification has no `id` and produces no reply.)

## Visual debug with MCP Inspector

For interactive debugging, skip the raw stdio dance and use the official tools — they handle the handshake for you:

```bash
# Option A: MCP Inspector (browser UI)
npx @modelcontextprotocol/inspector uv --directory /path/to/kops run kops

# Option B: temporarily add the optional SDK CLI for local debugging
uv run --with 'mcp[cli]==1.30.0' mcp dev src/kops/server.py
```

Open the URL each prints, click a tool, exercise its parameters.

## Register with Claude Code

```bash
claude mcp add -s user kops -- uv --directory /path/to/kops run --locked kops
```

Or manually in `~/.claude.json` under `mcpServers`:

```json
{
  "mcpServers": {
    "kops": {
      "command": "uv",
      "args": ["--directory", "/path/to/kops", "run", "--locked", "kops"]
    }
  }
}
```

Reload Claude Code (or open a new session). Tools surface as `mcp__kops__k8s_get`, `mcp__kops__k8s_triage`, `mcp__kops__k8s_inventory`, etc.

### Multi-cluster (kubeconfig isolation)

To talk to a foreign cluster without polluting `~/.kube/config`, register a separate server entry with its own `KUBECONFIG`:

```bash
claude mcp add -s user -e KUBECONFIG=/path/to/qa-cluster.yaml \
  kops-qa -- uv --directory /path/to/kops run kops
```

Tools then surface as `mcp__kops_qa__k8s_triage` etc, fully isolated.

## Register with Codex CLI

After installing kops, run `uv sync --locked` in the checkout. To find the executable path, run `command -v uv`. On Apple Silicon, Homebrew typically installs uv at `/opt/homebrew/bin/uv`. The standalone installer typically uses `$HOME/.local/bin/uv`. Use the actual absolute executable and checkout paths.

Create a dedicated kubeconfig for cluster-free discovery. This command refuses to overwrite an existing file. If the file exists, inspect it or choose a fresh filename and update the server config to match.

```bash
(
  umask 077
  mkdir -p "$HOME/.kube"
  set -C
  cat > "$HOME/.kube/kops-offline.yaml" <<'YAML'
apiVersion: v1
kind: Config
clusters: []
contexts: []
users: []
current-context: ""
YAML
)
```

Use the synced v0.1.3 checkout for the server directory. Merge the following into `~/.codex/config.toml` (or `$CODEX_HOME/config.toml` if set). Replace the example paths, and include the directory containing `kubectl` in the server PATH. Run the sync step again after changing the project dependencies. The launch command reuses the synced environment.

```toml
[mcp_servers.kops_offline]
command = "/opt/homebrew/bin/uv"
args = ["--directory", "/Users/REPLACE_ME/src/kops", "run", "--offline", "--no-sync", "kops"]
startup_timeout_sec = 30
tool_timeout_sec = 120
enabled_tools = [
  "k8s_get",
  "k8s_describe",
  "k8s_logs",
  "k8s_events",
  "k8s_triage",
  "k8s_inventory",
]

[mcp_servers.kops_offline.env]
KUBECONFIG = "/Users/REPLACE_ME/.kube/kops-offline.yaml"
PATH = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
```

Alternatively, register the same entry with the CLI. Then edit the generated table to add the allowlist and timeouts shown above.

```bash
UV_BIN="$(command -v uv)"
KOPS_DIR="/absolute/path/to/kops"
codex mcp add kops_offline \
  --env "KUBECONFIG=$HOME/.kube/kops-offline.yaml" \
  --env "PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
  -- "$UV_BIN" --directory "$KOPS_DIR" run --offline --no-sync kops
```

Run `codex mcp list` to check registration. Start a fresh `codex` session and run `/mcp` to inspect the six tools. For API access, use a separate server entry with a dedicated, single-context kubeconfig and least-privilege Kubernetes credentials. The Codex allowlist controls tool exposure. Kubernetes RBAC controls resource access.

### Use Codex over SSH on macOS

Check `command -v codex uv kubectl tmux` in your SSH session and again inside tmux. For zsh, put login-shell PATH setup in `~/.zprofile` and interactive-shell setup in `~/.zshrc` as appropriate. Existing tmux panes keep their environment. Update PATH and restart the Codex process in the pane after changing it.

```bash
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
tmux new-session -A -s codex-kops
# Inside tmux
codex
```

Detach with `Ctrl-b`, then `d`. Reconnect over SSH and run `tmux attach -t codex-kops`.

### Verify without a cluster

For server discovery, use the earlier [stdio smoke test](#smoke-test-no-cluster-needed) with the dedicated kubeconfig, or use the deterministic test below. With [`kops-offline-check.py`](./kops-offline-check.py) in the checkout, run:

```bash
uv run --offline --no-sync python kops-offline-check.py discovery
uv run --offline --no-sync python kops-offline-check.py diagnosis
uv run --offline --no-sync python kops-offline-check.py forbidden
```

The test opens a real stdio MCP session with an empty kubeconfig and a temporary PATH containing only a fake `kubectl`. Discovery checks all six tool names and their schemas. The diagnosis fixture reports `ImagePullBackOff` for `demo/broken` and a Warning event containing `manifest unknown`. The Forbidden fixture preserves the pod finding and reports `summary.complete=false` and `query_status.events=forbidden`.

See the [Codex MCP documentation](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

## End-to-end smoke (with a kind cluster)

```bash
kind create cluster --name kops-test
kubectl run broken --image=nonexistent:fake --restart=Never
sleep 30
```

Then in Claude Code, ask: "this cluster has problems, what's wrong?"

Expected: Claude calls `mcp__kops__k8s_triage` first, sees the `broken` pod in `ImagePullBackOff`, then `k8s_describe` for root cause.

For a documentation example, ask: "give me a full report of this cluster".

Expected: Claude calls `mcp__kops__k8s_inventory` once and assembles a structured markdown report covering nodes, namespaces, workloads, services, exposure surface, and configuration counts.

## What `k8s_get` returns per kind

`_summarize_resource` extracts only the fields most useful for diagnostics and documentation. Avoids dumping full `spec` to keep token usage sane.

| Kind | Summarized fields |
|------|------|
| Pod | `phase`, `ready`, `restarts`, `node`, `podIP`, `images`, `containerCount`, `resources` (when declared), `reason` (when stuck) |
| Service | `type`, `clusterIP`, `externalIPs`, `loadBalancer`, `ports[]` (incl. `nodePort`) |
| Deployment | `desired`, `available`, `updated`, `ready`, `images`, `containerCount`, `resources` |
| StatefulSet / DaemonSet / ReplicaSet | `desired`, `ready`, `images`, `containerCount`, `resources` |
| Node | `ready`, `kubeletVersion`, `internalIP`, `pressures` (only if any are True) |
| Ingress | `hosts[]` |
| Namespace / generic | `name`, `namespace`, `kind`, `age`, `labels` (top 5) |

Where `resources` is the **sum across all main containers** of `requests` and `limits` (init containers excluded — they don't run concurrently with steady state, so don't add to scheduling footprint). CPU normalized to millicores, memory normalized to binary units (`Ki/Mi/Gi`). Init containers still appear in `images[]` with an `init: True` flag.

## What `k8s_inventory` returns

```python
{
  "summary": {
    "scope": "cluster-wide" | "namespace=<name>",
    "namespaces": int | None, "nodes": int | None, "pods_total": int | None,
    "by_kind_counts": {"deployments": N, "services": N, ...},
    "istio_present": bool | None,
    "include_istio": bool,
  },
  "nodes": [<summarized node>, ...],         # cluster-scoped only
  "namespaces": [
    {
      "name": "...", "age": "...", "labels": {...},
      "pods": int | None,                            # count only (full pod list not included)
      "deployments": [<summarized>, ...],
      "statefulsets": [...], "daemonsets": [...],
      "services": [...], "ingresses": [...], "hpa": [...],
      "pvcs": [...], "configmaps": [...], "secrets": [...],
      "jobs": [...], "cronjobs": [...],
      "istio_gateways": [...], "istio_virtualservices": [...], "istio_destinationrules": [...],
    },
    ...
  ]
}
```

ConfigMap data and Secret values are **never** returned — only metadata (names, key lists, age). This is a hard safety boundary; if you need actual config content, go through Bash + `kubectl` under explicit permission.

Pods are not included as a list (potentially huge). Use `k8s_triage` for pod health, `k8s_get pod` for specific pods.

## Safety

- **Mutation defense**: verb is hardcoded inside each tool function. User input only fills argument values, never the verb. There is no path to `delete` / `apply` / `patch` / `scale` / `exec` from any input.
- **Argument validation**: kubectl receives an argv array. Positional names reject leading hyphens and all fields use full-string validation.
- **Resource limits**: each kubectl command has a 30-second deadline and a combined 4 MiB stdout/stderr budget. Eight subprocess slots and two aggregate-query slots are shared across requests. A saturated call reports `busy`. Logs return up to 1,000 lines and 50,000 characters, and describe returns up to 30,000 characters, plus a truncation notice.
- **Partial results**: inspect `query_status` and `summary.complete`. A failed or unqueried source has a null summary count. A successful query with zero matching resources has a count of zero.
- **Disclosure boundary**: kubectl errors expose a reason code. Describe uses a metadata summary for ConfigMaps, Secrets and unrecognized kinds. Pod logs, event messages, labels and workload descriptions may contain application-supplied sensitive text. Grant access to these tools and their kubeconfig accordingly.
- **Context isolation**: default uses `kubectl config current-context`. The optional `context` argument can override but cannot inject a `KUBECONFIG` path. For full isolation across clusters, register a separate MCP server entry with its own `KUBECONFIG` env var.

### Container runtime

Build from the v0.1.3 checkout and start the stdio server for registry discovery:

```bash
docker build -t kops:0.1.3 .
docker run --rm -i --read-only --network=none kops:0.1.3
```

Registry introspection works with the default UID/GID 65532 and a read-only root filesystem. For cluster access, supply a Linux kubectl binary matching the image architecture and mount one dedicated kubeconfig read-only at a path readable by that UID. Set `KUBECONFIG` to the mounted path. The default server starts over stdio.

Use least-privilege Kubernetes RBAC for every KUBECONFIG. Read-only access can disclose sensitive application data in workload logs. The six tools support diagnosis and cannot detect every Kubernetes security issue.

See the [dependency advisory verification](docs/dependency-audit.md) for affected ranges and fixes.

## Extending

Add another tool by writing a new `@mcp.tool()` function in `src/kops/server.py`:

- Hardcode the verb.
- Validate inputs with the existing helpers (`_validate_kind`, `_validate_name`, `_validate_selector`, `_validate_since`).
- Call kubectl via `_run_kubectl([...])`.
- Reuse `_summarize_resource` for output shaping if your tool returns resources.
- Type hints on the function signature become the JSON-RPC input schema automatically (FastMCP handles this).

Aggregate tools use the shared query pool and preserve per-kind failure reasons in `query_status`.
