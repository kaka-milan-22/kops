import json
import subprocess
import unittest
from unittest.mock import patch

from kops import server


def failed(message):
    return 1, "", message


def listed(*items):
    return 0, json.dumps({"items": items}), ""


class PartialQueriesTest(unittest.TestCase):
    def setUp(self):
        self.responses = {}
        self.default = listed()
        runner = patch.object(server, "_capture", side_effect=self.run_kubectl)
        self.runner = runner.start()
        self.addCleanup(runner.stop)

    def run_kubectl(self, argv, timeout):
        self.assertEqual(argv[:2], ["kubectl", "get"])
        response = self.responses.get(argv[2], self.default)
        if response is None:
            raise subprocess.TimeoutExpired(argv, timeout)
        return response

    def test_triage_preserves_findings_after_other_queries_fail(self):
        self.responses.update({
            "pod": listed({"metadata": {"name": "worker"}, "status": {"phase": "Pending"}}),
            "events": failed('Error from server (Forbidden): events is forbidden: cannot list'),
            "node": None,
            "deploy": failed('The connection to the server 127.0.0.1:6443 was refused'),
        })
        result = server.k8s_triage()
        self.assertFalse(result["summary"]["complete"])
        self.assertEqual(result["query_status"], {
            "pod": "ok", "events": "forbidden", "node": "timeout",
            "deploy": "api_unreachable",
        })
        self.assertEqual(result["summary"]["problem_pods"], 1)
        self.assertEqual(result["pods"][0]["name"], "worker")
        self.assertEqual(result["events"], [])

    def test_scoped_empty_triage_is_complete(self):
        result = server.k8s_triage(namespace="apps")
        self.assertTrue(result["summary"]["complete"])
        self.assertEqual(result["query_status"], {
            "pod": "empty", "events": "empty", "deploy": "empty",
        })
        self.assertEqual(result["summary"]["scope"], "namespace=apps")
        for call in self.runner.call_args_list:
            self.assertIn("-n", call.args[0])
            self.assertIn("apps", call.args[0])

    def test_inventory_distinguishes_missing_type_from_discovery_failure(self):
        gateway, virtual_service, destination_rule = server._INVENTORY_ISTIO_KINDS
        self.responses.update({
            gateway: failed(f'error: the server doesn\'t have a resource type "{gateway}"'),
            virtual_service: failed(
                'Unable to connect to the server: dial tcp: connection refused\n'
                f'error: the server doesn\'t have a resource type "{virtual_service}"'
            ),
            destination_rule: listed(),
            "service": failed("Error from server (Timeout): request timed out"),
            "deployment": (0, '{"kind":"Status"}', ""),
            "job": (0, "not JSON", ""),
        })
        result = server.k8s_inventory()
        self.assertFalse(result["summary"]["complete"])
        counts = result["summary"]["by_kind_counts"]
        statuses = result["query_status"]
        self.assertEqual(statuses[gateway], "crd_not_installed")
        self.assertEqual(statuses[virtual_service], "api_unreachable")
        self.assertEqual(statuses[destination_rule], "empty")
        self.assertEqual(statuses["service"], "timeout")
        self.assertEqual(statuses["deployment"], "invalid_response")
        self.assertEqual(statuses["job"], "invalid_response")
        self.assertEqual(counts["istio_destinationrules"], 0)
        self.assertNotIn("istio_gateways", counts)

    def test_inventory_keeps_namespaced_data_when_namespace_list_is_forbidden(self):
        self.responses.update({
            "namespace": failed("Error from server (Forbidden): namespaces is forbidden"),
            "deployment": listed({"kind": "Deployment", "metadata": {
                "namespace": "apps", "name": "web",
            }}),
        })
        for mode in ("full", "overview"):
            with self.subTest(mode=mode):
                result = server.k8s_inventory(namespace="apps", include_istio=False, mode=mode)
                self.assertFalse(result["summary"]["complete"])
                statuses = result["query_status"]
                self.assertEqual(statuses["namespace"], "forbidden")
                self.assertNotIn("node", statuses)
                self.assertNotIn("secret", statuses)
                self.assertNotIn(server._INVENTORY_ISTIO_KINDS[0], statuses)
                entry, = result["namespaces"]
                self.assertEqual(entry["name"], "apps")
                if mode == "overview":
                    self.assertEqual(entry["by_kind_counts"]["deployments"], 1)
                else:
                    self.assertEqual(entry["deployments"][0]["name"], "web")

    def test_all_inventory_queries_fail(self):
        self.default = failed("Unable to connect to the server: no such host")
        result = server.k8s_inventory()
        self.assertFalse(result["summary"]["complete"])
        self.assertEqual(set(result["query_status"].values()), {"api_unreachable"})
        self.assertEqual(result["summary"]["by_kind_counts"], {})
        for field in ("pods_total", "namespaces", "nodes", "istio_present"):
            self.assertIsNone(result["summary"][field])
        self.assertEqual(result["namespaces"], [])

    def test_scoped_empty_inventory_is_complete(self):
        result = server.k8s_inventory(namespace="apps", include_istio=False)
        self.assertTrue(result["summary"]["complete"])
        self.assertEqual(set(result["query_status"].values()), {"empty"})
        self.assertEqual(result["summary"]["by_kind_counts"]["deployments"], 0)
        self.assertEqual(result["summary"]["pods_total"], 0)


if __name__ == "__main__":
    unittest.main()
