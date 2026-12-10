import json
import subprocess
import sys

import pytest

from kops import server


@pytest.mark.parametrize("name", ["-option", "pod\n", "pod/name"])
def test_invalid_positional_value(name):
    with pytest.raises(ValueError):
        server._validate_name(name)


def test_capture_limits_both_streams(monkeypatch):
    monkeypatch.setattr(server, "_MAX_CAPTURE", 16)
    with pytest.raises(server._KubectlError, match="output exceeded"):
        server._capture([sys.executable, "-c", "import os; os.write(2, b'x'*17)"], 5)


def test_capture_timeout():
    with pytest.raises(subprocess.TimeoutExpired):
        server._capture([sys.executable, "-c", "import time; time.sleep(5)"], 0.1)


def test_failure_redaction(monkeypatch):
    monkeypatch.setattr(server, "_capture", lambda *_: (1, "private", "(Forbidden) private"))
    with pytest.raises(server._KubectlError) as error:
        server.k8s_get("pod")
    assert str(error.value) == "kubectl failed (forbidden)"


@pytest.mark.parametrize("kind", ["cm", "secret", "configmaps.v1", "customkind"])
def test_sensitive_describe_only_summarizes(monkeypatch, kind):
    def query(args):
        assert args == ["get", kind, "example", "-o", "json"]
        return json.dumps({"kind": "ConfigMap", "metadata": {"name": "example"},
                           "data": {"content": "private"}})

    monkeypatch.setattr(server, "_run_kubectl", query)
    result = server.k8s_describe(kind, "example")
    assert "example" in result
    assert "private" not in result


def test_saturated_runner(monkeypatch):
    monkeypatch.setattr(server, "_PROCESS_SLOTS", server.BoundedSemaphore(0))
    with pytest.raises(server._KubectlError, match="concurrency limit"):
        server.k8s_get("pod")


def test_invalid_events_response(monkeypatch):
    monkeypatch.setattr(server, "_run_kubectl", lambda _: '{"kind":"Status"}')
    with pytest.raises(ValueError, match="expected a Kubernetes list"):
        server.k8s_events()
