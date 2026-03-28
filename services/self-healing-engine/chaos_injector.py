import logging
from kubernetes import client, config
from kubernetes.client.rest import ApiException

logger = logging.getLogger(__name__)

class ChaosInjector:
    def __init__(self, namespace="default"):
        self.namespace = namespace
        try:
            config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()
        self.custom_api = client.CustomObjectsApi()
        self.group = "chaos-mesh.org"
        self.version = "v1alpha1"

    def _experiment_exists(self, plural: str, app_selector: str) -> bool:
        """Check if a chaos experiment already exists for the given selector to prevent stacking."""
        try:
            items = self.custom_api.list_namespaced_custom_object(
                group=self.group,
                version=self.version,
                namespace=self.namespace,
                plural=plural
            )
            for item in items.get('items', []):
                selectors = item.get('spec', {}).get('selector', {}).get('labelSelectors', {})
                if selectors.get('app') == app_selector:
                    return True
            return False
        except ApiException as e:
            if e.status == 404:
                return False
            logger.error(f"Error checking existing chaos objects: {e}")
            return False

    def inject_pod_kill(self, target_app: str) -> dict:
        """Injects a PodKill via PodChaos, deduplicating if necessary."""
        plural = "podchaos"
        if self._experiment_exists(plural, target_app):
            return {"status": "skipped", "reason": "Experiment already active on target"}

        manifest = {
            "apiVersion": f"{self.group}/{self.version}",
            "kind": "PodChaos",
            "metadata": {"name": f"pod-kill-{target_app}", "namespace": self.namespace},
            "spec": {
                "action": "pod-kill",
                "mode": "one",
                "selector": {
                    "namespaces": [self.namespace],
                    "labelSelectors": {"app": target_app}
                },
                "duration": "1m" # Actually single action but chaos-mesh wants duration for some modes. Actually pod-kill duration is generally minimal, but let's provide standard.
            }
        }
        try:
            resp = self.custom_api.create_namespaced_custom_object(
                group=self.group,
                version=self.version,
                namespace=self.namespace,
                plural=plural,
                body=manifest
            )
            return {"status": "success", "chaos_type": "PodKill", "target": target_app, "name": resp.get("metadata", {}).get("name")}
        except ApiException as e:
            logger.error(f"Error injecting pod kill: {e}")
            return {"status": "failed", "reason": str(e)}

    def disable_chaos(self, name: str, plural: str) -> dict:
        """Removes a chaos experiment by name."""
        try:
            self.custom_api.delete_namespaced_custom_object(
                group=self.group,
                version=self.version,
                namespace=self.namespace,
                plural=plural,
                name=name
            )
            return {"status": "success", "action": "delete", "name": name}
        except ApiException as e:
            return {"status": "failed", "reason": str(e)}
