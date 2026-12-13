"""Run from any directory with Helm, Helmfile and PyYAML installed.

    python3 tests/test_rendered_service_references.py

This renders manifests only. It does not contact Kubernetes or install anything.
"""

import os
from pathlib import Path
import subprocess
import unittest
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = "monitoring"


def render(command, **env):
    output = subprocess.check_output(
        command, cwd=ROOT, env={**os.environ, **env}, text=True
    )
    return [doc for doc in yaml.safe_load_all(output) if isinstance(doc, dict)]


class RenderedServiceTests(unittest.TestCase):
    def check_alloy(self, manifests):
        configs = {
            item["metadata"]["name"]: item["data"]
            for item in manifests
            if item.get("kind") == "ConfigMap" and "config.alloy" in item.get("data", {})
        }
        deployment = next(
            item for item in manifests
            if item.get("kind") == "Deployment" and item["metadata"]["name"] == "alloy"
        )
        volumes = deployment["spec"]["template"]["spec"]["volumes"]
        mounted = [entry["configMap"]["name"] for entry in volumes if "configMap" in entry]
        self.assertEqual(len(configs), 1)
        self.assertIn(next(iter(configs)), mounted)

    def check_central(self, manifests):
        services = {
            item["metadata"]["name"]: {port["port"] for port in item["spec"]["ports"]}
            for item in manifests
            if item.get("kind") == "Service"
            and item["metadata"].get("namespace", NAMESPACE) == NAMESPACE
        }

        def check_url(url):
            parsed = urlsplit(url)
            name, scope = parsed.hostname.split(".", 1)
            self.assertEqual(scope, f"{NAMESPACE}.svc.cluster.local", url)
            self.assertIn(name, services, url)
            self.assertIn(parsed.port or 80, services[name], url)

        configs = [item.get("data", {}) for item in manifests if item.get("kind") == "ConfigMap"]
        grafana = next(yaml.safe_load(data["datasources.yaml"]) for data in configs if "datasources.yaml" in data)
        urls = {entry["uid"]: entry["url"] for entry in grafana["datasources"]}
        for uid in ("prometheus", "tempo", "loki", "pyroscope"):
            check_url(urls[uid])

        tempo = next(yaml.safe_load(data["tempo.yaml"]) for data in configs if "tempo.yaml" in data)
        writes = tempo["metrics_generator"]["storage"]["remote_write"]
        self.assertTrue(writes)
        for write in writes:
            check_url(write["url"])

        for item in manifests:
            if item.get("kind") != "Ingress":
                continue
            for rule in item["spec"].get("rules", []):
                for path in rule.get("http", {}).get("paths", []):
                    backend = path["backend"].get("service")
                    if backend is None or backend["port"].get("name") == "use-annotation":
                        continue
                    self.assertIn(backend["name"], services, item["metadata"]["name"])
                    if "number" in backend["port"]:
                        self.assertIn(backend["port"]["number"], services[backend["name"]])

    def test_helmfile(self):
        for region in ("uk", "us"):
            for mode in ("central", "spoke"):
                with self.subTest(region=region, mode=mode):
                    manifests = render(["helmfile", "template", "--skip-deps"], MODE=mode, REGION=region)
                    self.check_alloy(manifests)
                    if mode == "central":
                        self.check_central(manifests)
                    else:
                        self.assertFalse(any(
                            "datasources.yaml" in item.get("data", {}) for item in manifests
                        ))

    def test_documented_argocd_release(self):
        manifests = render([
            "helm", "template", "central-monitoring", "deploy/chart",
            "--namespace", NAMESPACE, "-f", "deploy/chart/region/uk.yaml",
            "--set", "central.enabled=true", "--set", "remote.enabled=false",
        ])
        self.check_alloy(manifests)
        self.check_central(manifests)


if __name__ == "__main__":
    unittest.main()
