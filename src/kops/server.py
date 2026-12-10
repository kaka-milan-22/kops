"""kops — read-only kubectl helper exposed via MCP.

Six tools: k8s_get, k8s_describe, k8s_logs, k8s_events, k8s_triage, k8s_inventory.

All operations are strictly read-only. The verb passed to kubectl is hardcoded
in each tool function; user input only fills argument values, never the verb,
so there is no path to mutation even with malicious input.
"""

from __future__ import annotations

import json
import os
import re
import selectors
import signal
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from importlib.metadata import version
from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

mcp = FastMCP("kops")
# FastMCP 1.x exposes the initialize version on its underlying MCP server.
mcp._mcp_server.version = version("kops")


# ---------- validation ----------

NAME_RE = re.compile(r"^[a-zA-Z0-9._][a-zA-Z0-9._-]{0,252}$")
SELECTOR_RE = re.compile(r"^[a-zA-Z0-9._=,!\-/() ]{1,512}$")
SINCE_RE = re.compile(r"^[0-9]{1,10}[smhd]$")
KIND_FALLBACK_RE = re.compile(r"^[a-z][a-z0-9.-]{0,62}$")

ALLOWED_KINDS = {
    "pod", "pods", "po",
    "svc", "service", "services",
    "deploy", "deployment", "deployments",
    "sts", "statefulset", "statefulsets",
    "ds", "daemonset", "daemonsets",
    "rs", "replicaset", "replicasets",
    "cm", "configmap", "configmaps",
    "secret", "secrets",
    "ns", "namespace", "namespaces",
    "node", "nodes", "no",
    "ingress", "ingresses", "ing",
    "gateway", "gateways", "gw",
    "virtualservice", "virtualservices", "vs",
    "destinationrule", "destinationrules", "dr",
    "event", "events", "ev",
    "job", "jobs",
    "cronjob", "cronjobs", "cj",
    "pvc", "persistentvolumeclaim", "persistentvolumeclaims",
    "pv", "persistentvolume", "persistentvolumes",
    "hpa", "horizontalpodautoscaler", "horizontalpodautoscalers",
    "sa", "serviceaccount", "serviceaccounts",
    "endpoints", "ep",
    "networkpolicy", "networkpolicies", "netpol",
}


def _validate_kind(kind: str) -> str:
    k = kind.lower().strip()
    if k in ALLOWED_KINDS:
        return k
    if KIND_FALLBACK_RE.fullmatch(k):
        return k
    raise ValueError(f"invalid kind")


def _validate_name(name: str | None, field: str = "name") -> str | None:
    if name is None or name == "":
        return None
    if not NAME_RE.fullmatch(name):
        raise ValueError(f"invalid {field}")
    return name


def _validate_selector(selector: str | None) -> str | None:
    if selector is None or selector == "":
        return None
    if not SELECTOR_RE.fullmatch(selector):
        raise ValueError(f"invalid selector")
    return selector


def _validate_since(since: str) -> str:
    if not SINCE_RE.fullmatch(since):
        raise ValueError(f"invalid since (expected like '30m', '1h', '7d')")
    return since


def _since_to_seconds(s: str) -> int:
    n = int(s[:-1])
    unit = s[-1]
    return n * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]


# ---------- subprocess helper ----------


class _KubectlError(RuntimeError):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def _kubectl_failure_reason(stderr: str, kind: str) -> str:
    message = stderr.lower()
    # Discovery can emit connection errors before reporting an unknown kind.
    if any(marker in message for marker in (
        "timed out", "i/o timeout", "context deadline exceeded", "(timeout)",
        "(servertimeout)", "timeout awaiting response headers",
    )):
        return "timeout"
    if any(marker in message for marker in (
        "unable to connect to the server", "connection refused", "was refused",
        "no such host", "tls handshake failure", "x509:",
        "network is unreachable", "no route to host", "connection reset by peer",
    )):
        return "api_unreachable"
    if "(forbidden)" in message or " is forbidden:" in message:
        return "forbidden"
    if "(unauthorized)" in message or "provide credentials" in message:
        return "unauthorized"
    if "couldn't get current server api group list" in message:
        return "kubectl_error"
    if "the server doesn't have a resource type" in message:
        return "crd_not_installed" if kind in _INVENTORY_ISTIO_KINDS else "resource_type_unavailable"
    if "(notfound)" in message:
        return "not_found"
    return "kubectl_error"


# Shared across direct tool calls and aggregate queries.
_PROCESS_SLOTS = BoundedSemaphore(8)
_AGGREGATE_SLOTS = BoundedSemaphore(2)
_QUERY_POOL = ThreadPoolExecutor(max_workers=8)
_MAX_CAPTURE = 4 * 1024 * 1024


def _capture(cmd: list[str], timeout: int) -> tuple[int, str, str]:
    deadline = monotonic() + timeout
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, start_new_session=True) as proc:
        stdout, stderr = bytearray(), bytearray()
        try:
            with selectors.DefaultSelector() as streams:
                streams.register(proc.stdout, selectors.EVENT_READ, stdout)
                streams.register(proc.stderr, selectors.EVENT_READ, stderr)
                while streams.get_map():
                    remaining = deadline - monotonic()
                    if remaining <= 0 or not (events := streams.select(remaining)):
                        raise subprocess.TimeoutExpired(cmd, timeout)
                    for key, _ in events:
                        chunk = os.read(key.fd, 65536)
                        if not chunk:
                            streams.unregister(key.fd)
                            continue
                        if len(stdout) + len(stderr) + len(chunk) > _MAX_CAPTURE:
                            raise _KubectlError("output_limit", "kubectl output exceeded 4 MiB")
                        key.data.extend(chunk)
            code = proc.wait(timeout=max(0, deadline - monotonic()))
        finally:
            if proc.returncode is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    return code, stdout.decode(errors="replace"), stderr.decode(errors="replace")


def _run_kubectl(args: list[str], timeout: int = 30) -> str:
    if not _PROCESS_SLOTS.acquire(blocking=False):
        raise _KubectlError("busy", "kubectl concurrency limit reached")
    try:
        code, stdout, stderr = _capture(["kubectl", *args], timeout)
    except subprocess.TimeoutExpired:
        raise _KubectlError("timeout", f"kubectl timed out after {timeout}s") from None
    except FileNotFoundError:
        raise _KubectlError("kubectl_unavailable", "kubectl not found in PATH") from None
    except OSError:
        raise _KubectlError("kubectl_error", "kubectl execution failed") from None
    finally:
        _PROCESS_SLOTS.release()
    if code:
        reason = _kubectl_failure_reason(stderr, args[1])
        raise _KubectlError(reason, f"kubectl failed ({reason})")
    return stdout


def _query_lists(queries: dict[str, list[str]]) -> tuple[dict, dict]:
    if not _AGGREGATE_SLOTS.acquire(blocking=False):
        return {}, dict.fromkeys(queries, "busy")
    try:
        return _collect_lists(queries)
    finally:
        _AGGREGATE_SLOTS.release()


def _list_items(payload: dict) -> list[dict]:
    items = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError("expected a Kubernetes list")
    return items


def _collect_lists(queries: dict[str, list[str]]) -> tuple[dict, dict]:
    payloads = {}
    statuses = {}
    futures = {kind: _QUERY_POOL.submit(_run_kubectl, args) for kind, args in queries.items()}
    for kind, future in futures.items():
        try:
            payload = json.loads(future.result())
            items = _list_items(payload)
        except _KubectlError as error:
            statuses[kind] = error.reason
        except OSError:
            statuses[kind] = "kubectl_error"
        except ValueError:
            statuses[kind] = "invalid_response"
        else:
            payloads[kind] = payload
            statuses[kind] = "ok" if items else "empty"
    return payloads, statuses


def _ctx_args(context: str | None) -> list[str]:
    ctx = _validate_name(context, "context")
    return ["--context", ctx] if ctx else []


# ---------- formatting helpers ----------


def _age(ts: str | None) -> str:
    if not ts:
        return ""
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return ""
    delta = datetime.now(timezone.utc) - dt
    s = int(delta.total_seconds())
    if s < 60:
        return f"{s}s"
    if s < 3600:
        return f"{s // 60}m"
    if s < 86400:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


def _truncate(text: str, limit: int = 30000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n[truncated; full output was {len(text)} chars, showing first {limit}]"


def _container_images(pod_template_spec: dict) -> list[dict]:
    """Extract container name + image pairs from a pod-template-like spec section.
    Accepts either a Pod's spec or a workload's spec.template.spec — both have `containers`.
    """
    out = []
    for c in (pod_template_spec.get("containers") or []):
        out.append({"container": c.get("name"), "image": c.get("image")})
    inits = pod_template_spec.get("initContainers") or []
    for c in inits:
        out.append({"container": c.get("name"), "image": c.get("image"), "init": True})
    return out


# Memory units. Order matters — binary suffixes must be checked before decimal
# (otherwise "Mi" gets matched as "M" first).
_MEM_UNITS = [
    ("Ei", 1024 ** 6), ("Pi", 1024 ** 5), ("Ti", 1024 ** 4),
    ("Gi", 1024 ** 3), ("Mi", 1024 ** 2), ("Ki", 1024),
    ("E", 10 ** 18), ("P", 10 ** 15), ("T", 10 ** 12),
    ("G", 10 ** 9), ("M", 10 ** 6), ("K", 10 ** 3),
]


def _parse_cpu(v: str | None) -> int:
    """Return millicores. K8s CPU: '100m'=100mc, '1'=1000mc, '0.5'=500mc."""
    if not v:
        return 0
    s = str(v).strip()
    if s.endswith("m"):
        try:
            return int(float(s[:-1]))
        except ValueError:
            return 0
    try:
        return int(float(s) * 1000)
    except ValueError:
        return 0


def _parse_mem(v: str | None) -> int:
    """Return bytes. Accepts Ki/Mi/Gi (binary), K/M/G (decimal), or plain bytes."""
    if not v:
        return 0
    s = str(v).strip()
    for unit, mult in _MEM_UNITS:
        if s.endswith(unit):
            try:
                return int(float(s[:-len(unit)]) * mult)
            except ValueError:
                return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def _fmt_cpu(mc: int) -> str | None:
    """millicores → human string. None when 0 (signals 'not declared')."""
    if not mc:
        return None
    if mc < 1000:
        return f"{mc}m"
    cores = mc / 1000
    return str(int(cores)) if cores == int(cores) else f"{cores:.1f}"


def _fmt_mem(b: int) -> str | None:
    """bytes → human string in binary units."""
    if not b:
        return None
    if b >= 1024 ** 3:
        gi = b / 1024 ** 3
        return f"{int(gi)}Gi" if gi == int(gi) else f"{gi:.1f}Gi"
    if b >= 1024 ** 2:
        mi = b / 1024 ** 2
        return f"{int(mi)}Mi" if mi == int(mi) else f"{mi:.0f}Mi"
    if b >= 1024:
        return f"{b // 1024}Ki"
    return f"{b}"


def _aggregate_resources(pod_template_spec: dict) -> dict | None:
    """Sum resources.requests/limits across all main containers.

    Init containers are excluded — they don't run concurrently with the workload's
    steady state, so they don't add to standing resource footprint (k8s effectively
    uses max(init_resources, sum(main_resources)) for scheduling).

    Returns None when nothing was declared, so the caller can omit the field.
    """
    cs = pod_template_spec.get("containers") or []
    if not cs:
        return None
    req_cpu = req_mem = lim_cpu = lim_mem = 0
    seen_any = False
    for c in cs:
        r = c.get("resources") or {}
        req = r.get("requests") or {}
        lim = r.get("limits") or {}
        for v in (req.get("cpu"), req.get("memory"), lim.get("cpu"), lim.get("memory")):
            if v:
                seen_any = True
                break
        req_cpu += _parse_cpu(req.get("cpu"))
        req_mem += _parse_mem(req.get("memory"))
        lim_cpu += _parse_cpu(lim.get("cpu"))
        lim_mem += _parse_mem(lim.get("memory"))
    if not seen_any:
        return None
    out = {}
    requests = {k: v for k, v in (("cpu", _fmt_cpu(req_cpu)), ("memory", _fmt_mem(req_mem))) if v}
    limits = {k: v for k, v in (("cpu", _fmt_cpu(lim_cpu)), ("memory", _fmt_mem(lim_mem))) if v}
    if requests:
        out["requests"] = requests
    if limits:
        out["limits"] = limits
    return out or None


def _summarize_resource(item: dict) -> dict:
    """Extract key fields per kind. Avoids dumping full spec to keep token usage sane."""
    md = item.get("metadata") or {}
    kind = item.get("kind", "")
    base: dict = {
        "name": md.get("name"),
        "namespace": md.get("namespace"),
        "kind": kind,
        "age": _age(md.get("creationTimestamp")),
    }
    labels = md.get("labels") or {}
    if labels:
        base["labels"] = dict(list(labels.items())[:5])

    spec = item.get("spec") or {}
    status = item.get("status") or {}

    if kind == "Pod":
        cstats = status.get("containerStatuses") or []
        ready = sum(1 for c in cstats if c.get("ready"))
        total = len(cstats)
        restarts = sum(c.get("restartCount", 0) for c in cstats)
        reason = ""
        for c in cstats:
            waiting = (c.get("state") or {}).get("waiting") or {}
            if waiting.get("reason"):
                reason = waiting["reason"]
                break
        if not reason:
            reason = status.get("reason", "") or ""
        base.update({
            "phase": status.get("phase"),
            "ready": f"{ready}/{total}" if total else "",
            "restarts": restarts,
            "node": spec.get("nodeName"),
            "podIP": status.get("podIP"),
            "images": _container_images(spec),
            "containerCount": len(spec.get("containers") or []),
        })
        res = _aggregate_resources(spec)
        if res:
            base["resources"] = res
        if reason:
            base["reason"] = reason
    elif kind == "Service":
        lb_ingress = (status.get("loadBalancer") or {}).get("ingress") or []
        base.update({
            "type": spec.get("type"),
            "clusterIP": spec.get("clusterIP"),
            "externalIPs": spec.get("externalIPs", []),
            "loadBalancer": lb_ingress,
            "ports": [
                {"name": p.get("name"), "port": p.get("port"),
                 "targetPort": p.get("targetPort"), "protocol": p.get("protocol"),
                 "nodePort": p.get("nodePort")}
                for p in spec.get("ports", [])
            ],
        })
    elif kind == "Deployment":
        template_spec = ((spec.get("template") or {}).get("spec")) or {}
        base.update({
            "desired": spec.get("replicas"),
            "available": status.get("availableReplicas", 0),
            "updated": status.get("updatedReplicas", 0),
            "ready": status.get("readyReplicas", 0),
            "images": _container_images(template_spec),
            "containerCount": len(template_spec.get("containers") or []),
        })
        res = _aggregate_resources(template_spec)
        if res:
            base["resources"] = res
    elif kind in ("StatefulSet", "DaemonSet", "ReplicaSet"):
        template_spec = ((spec.get("template") or {}).get("spec")) or {}
        base.update({
            "desired": spec.get("replicas") or status.get("desiredNumberScheduled"),
            "ready": status.get("readyReplicas") or status.get("numberReady"),
            "images": _container_images(template_spec),
            "containerCount": len(template_spec.get("containers") or []),
        })
        res = _aggregate_resources(template_spec)
        if res:
            base["resources"] = res
    elif kind == "Node":
        conds = {c["type"]: c["status"] for c in (status.get("conditions") or [])}
        base.update({
            "ready": conds.get("Ready"),
            "kubeletVersion": (status.get("nodeInfo") or {}).get("kubeletVersion"),
            "internalIP": next(
                (a["address"] for a in (status.get("addresses") or []) if a["type"] == "InternalIP"),
                None,
            ),
        })
        pressures = [t for t in ("MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable")
                     if conds.get(t) == "True"]
        if pressures:
            base["pressures"] = pressures
    elif kind == "Ingress":
        base["hosts"] = [r.get("host") for r in spec.get("rules", []) if r.get("host")]

    return base


# ---------- tools ----------


@mcp.tool()
def k8s_get(
    kind: Annotated[str, Field(description=(
        "Resource kind (singular, plural, or short alias). Accepted: pod/po, "
        "svc/service, deploy/deployment, sts/statefulset, ds/daemonset, "
        "rs/replicaset, cm/configmap, secret, ns/namespace, node, ingress, "
        "hpa, pvc, job, cronjob, sa/serviceaccount, and the Istio kinds "
        "gateway/virtualservice/destinationrule. Other lowercase kinds are "
        "passed through. Secret/ConfigMap VALUES are never returned — metadata only."
    ))],
    namespace: Annotated[str | None, Field(description=(
        "Target namespace. Omit to scan ALL namespaces (adds -A). "
        "Must match ^[a-zA-Z0-9._][a-zA-Z0-9._-]{0,252}$."
    ))] = None,
    name: Annotated[str | None, Field(description=(
        "Exact resource name to fetch one item. Omit to list many. "
        "Must match ^[a-zA-Z0-9._][a-zA-Z0-9._-]{0,252}$. No partial/glob matching."
    ))] = None,
    selector: Annotated[str | None, Field(description=(
        'K8s label selector, comma-separated, e.g. "app=foo,env=prod" or '
        '"tier!=cache". Ignored when `name` is given.'
    ))] = None,
    context: Annotated[str | None, Field(description=(
        "kubeconfig context name. Omit to use the current context. Cannot "
        "inject a KUBECONFIG path."
    ))] = None,
) -> list[dict]:
    """List or fetch K8s resources, returning summarized key fields per resource.

    Read-only: runs `kubectl get -o json` only — never creates, mutates, or
    deletes anything, and is safe to call repeatedly (idempotent). Requires a
    kubeconfig with read/list access to the target kind/namespace; raises on
    kubectl failure (e.g. NotFound, Forbidden, unreachable cluster). Output is
    summarized (not raw spec) to keep tokens low; Secret/ConfigMap values are
    never included. For deeper detail (events, conditions, container info), use
    k8s_describe.

    Args:
        kind: Resource kind. Common: pod, svc, deploy, sts, ds, cm, secret, ns,
              node, ingress, gateway, virtualservice, destinationrule, hpa, pvc.
        namespace: Target namespace; omit to scan all namespaces.
        name: Specific resource name; omit to list multiple.
        selector: K8s label selector, e.g. "app=foo,env=prod".
        context: kubeconfig context to use; defaults to current context.
    """
    k = _validate_kind(kind)
    ns = _validate_name(namespace, "namespace")
    nm = _validate_name(name, "name")
    sel = _validate_selector(selector)

    args = ["get", k]
    if nm:
        args.append(nm)
    if ns:
        args += ["-n", ns]
    elif nm is None:
        args.append("-A")
    if sel:
        args += ["-l", sel]
    args += ["-o", "json"]
    args += _ctx_args(context)

    out = _run_kubectl(args)
    payload = json.loads(out)
    if nm is None or payload.get("kind", "").endswith("List"):
        items = _list_items(payload)
    else:
        items = [payload]
    return [_summarize_resource(it) for it in items]


@mcp.tool()
def k8s_describe(
    kind: Annotated[str, Field(description=(
        "Resource kind (singular, plural, or short alias), same set as k8s_get "
        "(e.g. pod, deploy, svc, node, ingress). Required."
    ))],
    name: Annotated[str, Field(description=(
        "Exact resource name. Required, no glob/partial matching. "
        "Must match ^[a-zA-Z0-9._][a-zA-Z0-9._-]{0,252}$."
    ))],
    namespace: Annotated[str | None, Field(description=(
        "Target namespace. Omit for cluster-scoped kinds (e.g. node) or to use "
        "the default namespace. Must match ^[a-zA-Z0-9._][a-zA-Z0-9._-]{0,252}$."
    ))] = None,
    context: Annotated[str | None, Field(description=(
        "kubeconfig context name; omit to use the current context."
    ))] = None,
) -> str:
    """Describe a single K8s resource, returning up to 30,000 characters.

    ConfigMaps, Secrets and unrecognized kinds use a summarized kubectl get.
    Other supported kinds use kubectl describe for conditions, events and
    container details. Both operations require read access and raise on failure.

    Args:
        kind: Resource kind.
        name: Resource name (required).
        namespace: Target namespace.
        context: kubeconfig context.
    """
    k = _validate_kind(kind)
    nm = _validate_name(name, "name")
    if nm is None:
        raise ValueError("name is required")
    ns = _validate_name(namespace, "namespace")

    # Raw describe can include ConfigMap data, service-account tokens and
    # arbitrary fields for dynamically discovered resource kinds.
    if k in {"cm", "configmap", "configmaps", "secret", "secrets"} or k not in ALLOWED_KINDS:
        return _truncate(json.dumps(k8s_get(k, ns, nm, context=context)), 30000)

    args = ["describe", k, nm]
    if ns:
        args += ["-n", ns]
    args += _ctx_args(context)

    out = _run_kubectl(args)
    return _truncate(out, 30000)


@mcp.tool()
def k8s_logs(
    pod: Annotated[str, Field(description=(
        "Pod name (required, exact match, ^[a-zA-Z0-9._][a-zA-Z0-9._-]{0,252}$)."
    ))],
    namespace: Annotated[str | None, Field(description=(
        "Target namespace; omit to use the default namespace."
    ))] = None,
    container: Annotated[str | None, Field(description=(
        "Container name — required only for multi-container pods; omit for "
        "single-container pods."
    ))] = None,
    tail: Annotated[int, Field(description=(
        "Number of lines from the end of the log. Default 100; clamped to "
        "1..1000 (values above 1000 are capped)."
    ))] = 100,
    since: Annotated[str | None, Field(description=(
        'Only logs newer than this relative window. Format ^\\d+[smhd]$ '
        '(e.g. "5m", "1h", "2d"). Omit for no time bound.'
    ))] = None,
    previous: Annotated[bool, Field(description=(
        "If true, fetch the PREVIOUS (crashed/restarted) container instance's "
        "logs — use to debug a CrashLoopBackOff. Default false."
    ))] = False,
    context: Annotated[str | None, Field(description=(
        "kubeconfig context name; omit to use the current context."
    ))] = None,
) -> str:
    """Fetch logs from a pod.

    Read-only: runs `kubectl logs` only — never mutates the cluster, idempotent.
    Requires read access to pod logs; raises on kubectl failure (e.g. pod
    NotFound, container not yet started, Forbidden). Output is truncated to
    ~50 KB.

    Args:
        pod: Pod name (required).
        namespace: Target namespace.
        container: Container name in multi-container pods.
        tail: Lines from the tail (default 100, hard max 1000).
        since: Look-back window like "5m", "1h"; only logs newer than this.
        previous: If True, fetch the previous container instance's logs (post-crash).
        context: kubeconfig context.
    """
    pd = _validate_name(pod, "pod")
    if pd is None:
        raise ValueError("pod is required")
    ns = _validate_name(namespace, "namespace")
    cn = _validate_name(container, "container")
    tail_clamped = max(1, min(int(tail), 1000))

    args = ["logs", pd]
    if ns:
        args += ["-n", ns]
    if cn:
        args += ["-c", cn]
    args.append(f"--tail={tail_clamped}")
    if since:
        _validate_since(since)
        args.append(f"--since={since}")
    if previous:
        args.append("--previous")
    args += _ctx_args(context)

    out = _run_kubectl(args)
    return _truncate(out, 50000)


@mcp.tool()
def k8s_events(
    namespace: Annotated[str | None, Field(description=(
        "Target namespace. Omit for cluster-wide events."
    ))] = None,
    kind: Annotated[str | None, Field(description=(
        'Filter by involvedObject.kind, capitalized as K8s reports it '
        '(e.g. "Pod", "Node", "Deployment"). Omit for all kinds.'
    ))] = None,
    name: Annotated[str | None, Field(description=(
        "Filter by involvedObject.name. Use together with `kind` to target one "
        "object's events."
    ))] = None,
    since: Annotated[str, Field(description=(
        'Recency window, format ^\\d+[smhd]$ (e.g. "30m", "1h", "2d"). '
        'Default "30m".'
    ))] = "30m",
    context: Annotated[str | None, Field(description=(
        "kubeconfig context name; omit to use the current context."
    ))] = None,
) -> list[dict]:
    """List recent K8s events, most recent first.

    Read-only: lists events only — never mutates the cluster, idempotent.
    Requires read access to events; raises on kubectl failure. Use this to
    surface scheduling failures, image pull problems, OOMKilled, network issues,
    etc. Filter by namespace and/or involved object.

    Args:
        namespace: Target namespace; omit for cluster-wide.
        kind: Filter by involvedObject.kind (e.g. "Pod").
        name: Filter by involvedObject.name (use with `kind`).
        since: Look-back window (default "30m"). Format: "Ns", "Nm", "Nh", "Nd".
        context: kubeconfig context.
    """
    _validate_since(since)
    ns = _validate_name(namespace, "namespace")
    k = _validate_kind(kind) if kind else None
    nm = _validate_name(name, "name")

    args = ["get", "events", "-o", "json"]
    if ns:
        args += ["-n", ns]
    else:
        args.append("-A")
    selectors = []
    if k:
        selectors.append(f"involvedObject.kind={k.capitalize()}")
    if nm:
        selectors.append(f"involvedObject.name={nm}")
    if selectors:
        args += ["--field-selector", ",".join(selectors)]
    args += _ctx_args(context)

    out = _run_kubectl(args)
    payload = json.loads(out)
    items = _list_items(payload)

    cutoff_s = _since_to_seconds(since)
    now = datetime.now(timezone.utc)

    rows = []
    for ev in items:
        ts = (
            ev.get("lastTimestamp")
            or ev.get("eventTime")
            or (ev.get("metadata") or {}).get("creationTimestamp")
        )
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            continue
        if (now - dt).total_seconds() > cutoff_s:
            continue
        obj = ev.get("involvedObject") or {}
        rows.append({
            "time": ts,
            "type": ev.get("type"),
            "reason": ev.get("reason"),
            "object": f"{obj.get('kind')}/{obj.get('name')}" if obj.get("kind") else "",
            "namespace": (ev.get("metadata") or {}).get("namespace"),
            "message": ev.get("message"),
            "count": ev.get("count", 1),
        })
    rows.sort(key=lambda r: r["time"], reverse=True)
    return rows[:200]


@mcp.tool()
def k8s_triage(
    namespace: Annotated[str | None, Field(description=(
        "Limit the scan to one namespace; omit for cluster-wide triage."
    ))] = None,
    since: Annotated[str, Field(description=(
        'Warning-event recency window, format ^\\d+[smhd]$ (e.g. "1h", "30m", '
        '"1d"). Default "1h".'
    ))] = "1h",
    context: Annotated[str | None, Field(description=(
        "kubeconfig context name; omit to use the current context."
    ))] = None,
) -> dict:
    """⭐ Start here for cluster diagnostics. Single call returns:
    problem pods, recent warning events, unhealthy nodes, and stale deployments.

    Read-only: fans out several `kubectl get` calls only — never mutates the
    cluster, idempotent. Requires read access cluster-wide (or to the given
    namespace). Check summary.complete and query_status before interpreting zero
    counts. An omitted query was outside the requested scope. Use this as the
    FIRST tool for broad questions like
    "what's wrong with this cluster", "anything broken", or "give me a health
    summary", then dig deeper with k8s_describe / k8s_logs / k8s_events.

    Args:
        namespace: Limit scope to a single namespace; omit for cluster-wide.
        since: Event recency window (default "1h"). Format: "Ns", "Nm", "Nh", "Nd".
        context: kubeconfig context.
    """
    _validate_since(since)
    ns = _validate_name(namespace, "namespace")
    ctx = _ctx_args(context)
    ns_args = ["-n", ns] if ns else ["-A"]

    queries = {
        "pod": ["get", "pod", *ns_args, "-o", "json", *ctx],
        "events": ["get", "events", *ns_args, "-o", "json", *ctx],
        "deploy": ["get", "deploy", *ns_args, "-o", "json", *ctx],
    }
    if ns is None:
        queries["node"] = ["get", "node", "-o", "json", *ctx]
    payloads, query_status = _query_lists(queries)
    pods_payload = payloads.get("pod", {})
    events_payload = payloads.get("events", {})
    nodes_payload = payloads.get("node", {})
    deploys_payload = payloads.get("deploy", {})

    problem_reasons = {
        "CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull",
        "CreateContainerConfigError", "CreateContainerError",
        "InvalidImageName", "ContainerCannotRun", "RunContainerError",
    }
    problem_pods = []
    for p in pods_payload.get("items", []):
        st = p.get("status") or {}
        phase = st.get("phase", "")
        cstats = st.get("containerStatuses") or []
        problematic = phase not in ("Running", "Succeeded")
        reason = ""
        for c in cstats:
            waiting = (c.get("state") or {}).get("waiting") or {}
            r = waiting.get("reason")
            if r in problem_reasons:
                problematic = True
                reason = r
                break
            term = (c.get("lastState") or {}).get("terminated") or {}
            if term.get("reason") in {"OOMKilled", "Error"} and c.get("restartCount", 0) > 0:
                problematic = True
                reason = term["reason"]
        if problematic:
            md = p.get("metadata") or {}
            problem_pods.append({
                "name": md.get("name"),
                "namespace": md.get("namespace"),
                "phase": phase,
                "reason": reason or st.get("reason", ""),
                "restarts": sum(c.get("restartCount", 0) for c in cstats),
                "age": _age(md.get("creationTimestamp")),
                "node": (p.get("spec") or {}).get("nodeName"),
            })

    cutoff_s = _since_to_seconds(since)
    now = datetime.now(timezone.utc)
    warning_events = []
    for ev in events_payload.get("items", []):
        if ev.get("type") != "Warning":
            continue
        ts = (
            ev.get("lastTimestamp")
            or ev.get("eventTime")
            or (ev.get("metadata") or {}).get("creationTimestamp")
        )
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            continue
        if (now - dt).total_seconds() > cutoff_s:
            continue
        obj = ev.get("involvedObject") or {}
        warning_events.append({
            "time": ts,
            "reason": ev.get("reason"),
            "object": f"{obj.get('kind')}/{obj.get('name')}" if obj.get("kind") else "",
            "namespace": (ev.get("metadata") or {}).get("namespace"),
            "message": ev.get("message"),
            "count": ev.get("count", 1),
        })
    warning_events.sort(key=lambda r: r["time"], reverse=True)

    unhealthy_nodes = []
    for n in nodes_payload.get("items", []):
        conds = {c["type"]: c["status"] for c in (n.get("status", {}).get("conditions") or [])}
        ready = conds.get("Ready")
        pressures = [t for t in ("MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable")
                     if conds.get(t) == "True"]
        if ready != "True" or pressures:
            md = n.get("metadata") or {}
            unhealthy_nodes.append({
                "name": md.get("name"),
                "ready": ready,
                "pressures": pressures,
                "kubeletVersion": (n.get("status", {}).get("nodeInfo") or {}).get("kubeletVersion"),
            })

    stale_deploys = []
    for d in deploys_payload.get("items", []):
        spec = d.get("spec") or {}
        status = d.get("status") or {}
        desired = spec.get("replicas", 0) or 0
        available = status.get("availableReplicas", 0) or 0
        progressing = next(
            (c for c in (status.get("conditions") or []) if c.get("type") == "Progressing"),
            None,
        )
        progressing_status = progressing.get("status") if progressing else None
        if available != desired or progressing_status not in (None, "True"):
            md = d.get("metadata") or {}
            stale_deploys.append({
                "name": md.get("name"),
                "namespace": md.get("namespace"),
                "desired": desired,
                "available": available,
                "ready": status.get("readyReplicas", 0),
                "progressing": progressing_status,
            })

    truncated = len(problem_pods) > 50 or len(warning_events) > 30

    return {
        "summary": {
            "complete": len(payloads) == len(queries),
            "problem_pods": len(problem_pods) if "pod" in payloads else None,
            "warning_events": len(warning_events) if "events" in payloads else None,
            "unhealthy_nodes": len(unhealthy_nodes) if "node" in payloads else None,
            "stale_deployments": len(stale_deploys) if "deploy" in payloads else None,
            "truncated": truncated,
            "scope": f"namespace={ns}" if ns else "cluster-wide",
            "since": since,
        },
        "query_status": query_status,
        "pods": problem_pods[:50],
        "events": warning_events[:30],
        "nodes": unhealthy_nodes,
        "deployments": stale_deploys,
    }


# Mapping from kubectl singular kind → output key on namespace entry.
_INVENTORY_KIND_KEYS = {
    "deployment": "deployments",
    "statefulset": "statefulsets",
    "daemonset": "daemonsets",
    "service": "services",
    "ingress": "ingresses",
    "horizontalpodautoscaler": "hpa",
    "persistentvolumeclaim": "pvcs",
    "configmap": "configmaps",
    "secret": "secrets",
    "job": "jobs",
    "cronjob": "cronjobs",
    "gateways.networking.istio.io": "istio_gateways",
    "virtualservices.networking.istio.io": "istio_virtualservices",
    "destinationrules.networking.istio.io": "istio_destinationrules",
}

_INVENTORY_DEFAULT_KINDS = [
    "deployment", "statefulset", "daemonset",
    "service", "ingress", "horizontalpodautoscaler",
    "persistentvolumeclaim",
    "configmap", "secret",
    "job", "cronjob",
]

_INVENTORY_ISTIO_KINDS = [
    "gateways.networking.istio.io",
    "virtualservices.networking.istio.io",
    "destinationrules.networking.istio.io",
]


@mcp.tool()
def k8s_inventory(
    namespace: Annotated[str | None, Field(description=(
        "Limit the snapshot to one namespace; omit for a cluster-wide snapshot."
    ))] = None,
    mode: Annotated[str, Field(description=(
        'Detail level. "full" (default) expands each item to summarized fields; '
        '"overview" returns per-namespace by_kind_counts only (~10-20× smaller). '
        'Only these two values are accepted.'
    ))] = "full",
    include_config_resources: Annotated[bool, Field(description=(
        "Include ConfigMaps and Secrets in counts and per-namespace breakdown. "
        "Default false (they are the biggest noise source). Values are NEVER "
        "returned either way — metadata only."
    ))] = False,
    include_istio: Annotated[bool, Field(description=(
        "Auto-detect and include Istio CRDs (Gateway/VirtualService/"
        "DestinationRule) when present. Default true; absent CRDs are reported in query_status."
    ))] = True,
    context: Annotated[str | None, Field(description=(
        "kubeconfig context name; omit to use the current context."
    ))] = None,
) -> dict:
    """⭐ One-shot comprehensive cluster snapshot. Use for documentation, audits,
    or any task that needs broad visibility — replaces ~50 individual k8s_get calls.

    Read-only: fans out many `kubectl get -o json` calls only — never mutates the
    cluster, idempotent. Requires broad read access (or read on the given
    namespace). Check summary.complete and query_status before interpreting zero
    counts. Pods are excluded from the payload (counts only).

    Modes:
      - "full" (default): expand each namespaced item to its summarized form
        (deployment images, service ports, etc.). Use for documentation or audits.
      - "overview": skip per-item expansion. Each namespace entry carries only
        a `by_kind_counts` map. ~10-20× smaller payload. Use to scan cluster
        shape before drilling in with namespace-scoped follow-up calls.

    By default, ConfigMap and Secret lists are EXCLUDED — they are typically the
    largest noise-to-signal source in cluster-wide inventories. Set
    include_config_resources=True to include them in by_kind_counts and the
    per-namespace breakdown. ConfigMap data and Secret values are NEVER
    returned — only metadata.

    Pods are NOT included in the snapshot (potentially huge); only per-namespace
    pod counts are surfaced. Use k8s_triage for pod health, k8s_get pod for specifics.

    Istio CRDs (Gateway / VirtualService / DestinationRule) are auto-included
    when present. Unavailable types are reported in query_status. Set
    include_istio=False to omit these queries.

    Args:
        namespace: Limit scope to a single namespace; omit for cluster-wide.
        mode: "full" (default, expand items) or "overview" (counts only).
        include_config_resources: Include ConfigMaps and Secrets (default False).
        include_istio: Auto-detect and include Istio CRDs (default True).
        context: kubeconfig context.
    """
    if mode not in ("full", "overview"):
        raise ValueError("mode must be 'full' or 'overview'")

    ns = _validate_name(namespace, "namespace")
    ctx = _ctx_args(context)
    ns_args = ["-n", ns] if ns else ["-A"]

    namespaced_kinds = list(_INVENTORY_DEFAULT_KINDS)
    if not include_config_resources:
        namespaced_kinds = [k for k in namespaced_kinds if k not in ("configmap", "secret")]
    if include_istio:
        namespaced_kinds.extend(_INVENTORY_ISTIO_KINDS)

    queries = {
        kind: ["get", kind, *ns_args, "-o", "json", *ctx]
        for kind in ["pod", *namespaced_kinds]
    }
    queries["namespace"] = ["get", "namespace", "-o", "json", *ctx]
    if ns is None:
        queries["node"] = ["get", "node", "-o", "json", *ctx]
    payloads, query_status = _query_lists(queries)
    namespaces_payload = payloads.get("namespace", {})
    nodes_payload = payloads.get("node", {})
    pods_payload = payloads.get("pod", {})

    items_by_ns_kind: dict[str, dict[str, list[dict]]] = {}
    counts_by_ns_kind: dict[str, dict[str, int]] = {}
    by_kind_counts: dict[str, int] = {}
    istio_present = False
    for kind in namespaced_kinds:
        payload = payloads.get(kind)
        if payload is None:
            continue
        items = payload.get("items", [])
        out_key = _INVENTORY_KIND_KEYS.get(kind, kind)
        if kind in _INVENTORY_ISTIO_KINDS and items:
            istio_present = True
        by_kind_counts[out_key] = len(items)
        for item in items:
            item_ns = (item.get("metadata") or {}).get("namespace") or ""
            if mode == "overview":
                ns_counts = counts_by_ns_kind.setdefault(item_ns, {})
                ns_counts[out_key] = ns_counts.get(out_key, 0) + 1
            else:
                items_by_ns_kind.setdefault(item_ns, {}).setdefault(out_key, []).append(
                    _summarize_resource(item)
                )

    pods_per_ns: dict[str, int] = {}
    for p in pods_payload.get("items", []):
        item_ns = (p.get("metadata") or {}).get("namespace") or ""
        pods_per_ns[item_ns] = pods_per_ns.get(item_ns, 0) + 1

    nodes_summary = [_summarize_resource(n) for n in nodes_payload.get("items", [])]

    namespace_entries: list[dict] = []
    namespace_items = namespaces_payload.get("items", [])
    if "namespace" not in payloads:
        observed = (pods_per_ns.keys() | items_by_ns_kind.keys() | counts_by_ns_kind.keys()) - {""}
        namespace_items = [{"metadata": {"name": name}} for name in observed]
    for ns_item in namespace_items:
        nm = (ns_item.get("metadata") or {}).get("name")
        if ns and nm != ns:
            continue
        entry = _summarize_resource(ns_item)
        entry["pods"] = pods_per_ns.get(nm, 0) if "pod" in payloads else None
        if mode == "overview":
            entry["by_kind_counts"] = counts_by_ns_kind.get(nm, {})
        else:
            for out_key, items in items_by_ns_kind.get(nm, {}).items():
                entry[out_key] = items
        namespace_entries.append(entry)

    namespace_entries.sort(key=lambda e: e["name"])

    return {
        "summary": {
            "scope": f"namespace={ns}" if ns else "cluster-wide",
            "mode": mode,
            "complete": len(payloads) == len(queries),
            "namespaces": len(namespace_entries) if "namespace" in payloads else None,
            "nodes": len(nodes_summary) if "node" in payloads else None,
            "pods_total": sum(pods_per_ns.values()) if "pod" in payloads else None,
            "by_kind_counts": by_kind_counts,
            "istio_present": istio_present if istio_present or all(
                query_status.get(k) in {"ok", "empty", "crd_not_installed"} for k in _INVENTORY_ISTIO_KINDS
            ) else None,
            "include_istio": include_istio,
            "include_config_resources": include_config_resources,
        },
        "query_status": query_status,
        "nodes": nodes_summary,
        "namespaces": namespace_entries,
    }


def main() -> None:
    """Entry point — runs the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
