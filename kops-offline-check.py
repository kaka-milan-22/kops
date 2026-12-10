#!/usr/bin/env python3
"""Exercise kops over stdio with a hermetic kubectl fixture."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shlex
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

TOOLS = {
    "k8s_get", "k8s_describe", "k8s_logs", "k8s_events",
    "k8s_triage", "k8s_inventory",
}

FIXTURE = r"""
from datetime import datetime, timezone
import json
import os
import sys

args = sys.argv[1:]
if args not in (
    ["get", "pod", "-n", "demo", "-o", "json"],
    ["get", "events", "-n", "demo", "-o", "json"],
    ["get", "deploy", "-n", "demo", "-o", "json"],
):
    sys.exit(f"Unexpected fixture arguments: {args!r}")

kind = args[1]
if kind == "events" and os.environ["KOPS_FIXTURE_MODE"] == "forbidden":
    sys.exit("Error from server (Forbidden): events is forbidden")

pod = {
    "metadata": {"name": "broken", "namespace": "demo"},
    "status": {"phase": "Pending", "containerStatuses": [
        {"state": {"waiting": {"reason": "ImagePullBackOff"}}}
    ]},
}
event = {
    "type": "Warning", "reason": "Failed",
    "lastTimestamp": datetime.now(timezone.utc).isoformat(),
    "metadata": {"namespace": "demo"},
    "involvedObject": {"kind": "Pod", "name": "broken"},
    "message": "Failed to pull image: manifest unknown",
}
print(json.dumps({"items": {"pod": [pod], "events": [event], "deploy": []}[kind]}))
"""


async def check(mode):
    with TemporaryDirectory(prefix="kops-offline-") as directory:
        root = Path(directory)
        config = root / "offline.yaml"
        config.write_text(json.dumps({
            "apiVersion": "v1", "kind": "Config", "clusters": [],
            "contexts": [], "users": [], "current-context": "",
        }), encoding="utf-8")
        args = ["-c", "from kops import main; main()"]
        marker = root / "kubectl-called"
        if mode == "discovery":
            shim_command = f": > {shlex.quote(str(marker))}\nexit 97"
        else:
            fixture = root / "fixture.py"
            fixture.write_text(FIXTURE, encoding="utf-8")
            shim_command = f"exec {shlex.quote(sys.executable)} {shlex.quote(str(fixture))} \"$@\""
        shim = root / "kubectl"
        shim.write_text(f"#!/bin/sh\n{shim_command}\n", encoding="utf-8")
        shim.chmod(0o700)

        server = StdioServerParameters(
            command=sys.executable, args=args,
            env={
                "PATH": str(root),
                "KUBECONFIG": str(config),
                "KOPS_FIXTURE_MODE": mode,
            },
        )
        async with asyncio.timeout(30):
            async with stdio_client(server) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    catalog = await session.list_tools()
                    names = [tool.name for tool in catalog.tools]
                    assert len(names) == 6 and set(names) == TOOLS, names
                    assert all(t.inputSchema.get("type") == "object" for t in catalog.tools)
                    print("Discovered six tools:", ", ".join(sorted(names)))

                    if mode == "discovery":
                        assert not marker.exists(), "Discovery invoked kubectl"
                        return
                    result = await session.call_tool(
                        "k8s_triage", {"namespace": "demo", "since": "1h"}
                    )
                    assert not result.isError, result
                    data = result.structuredContent
                    if data is None:
                        data = json.loads(result.content[0].text)
                    summary = data["summary"]
                    assert summary["scope"] == "namespace=demo", data
                    assert summary["problem_pods"] == 1, data
                    assert data["pods"][0]["name"] == "broken", data
                    assert data["pods"][0]["reason"] == "ImagePullBackOff", data
                    assert data["query_status"]["pod"] == "ok", data
                    assert data["query_status"]["deploy"] == "empty", data
                    if mode == "forbidden":
                        assert summary["complete"] is False, data
                        assert data["query_status"]["events"] == "forbidden", data
                        assert summary["warning_events"] is None, data
                    else:
                        assert summary["complete"] is True, data
                        assert summary["warning_events"] == 1, data
                        assert data["query_status"]["events"] == "ok", data
                        assert data["events"][0]["object"] == "Pod/broken", data
                    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["discovery", "diagnosis", "forbidden"])
    asyncio.run(check(parser.parse_args().mode))
