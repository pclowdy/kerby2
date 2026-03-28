import logging
import asyncio
import datetime
from kubernetes import client, config
from kubernetes.client.rest import ApiException

logger = logging.getLogger(__name__)

class SelfHealingEngine:
    def __init__(self, incident_log: list, lock: asyncio.Lock, namespace="default"):
        self.namespace = namespace
        self.incident_log = incident_log
        self.lock = lock
        try:
            config.load_incluster_config()
        except config.ConfigException:
            config.load_kube_config()
            
        self.apps_api = client.AppsV1Api()
        self.core_api = client.CoreV1Api()
        self.is_running = False

    async def log_incident(self, app_name: str, action: str, details: str):
        async with self.lock:
            self.incident_log.append({
                "timestamp": datetime.datetime.now().isoformat(),
                "app": app_name,
                "action": action,
                "details": details
            })

    async def heal_podkill(self, app_selector: str):
        """Triggers a rollout restart for the deployment associated with the app selector."""
        try:
            deployments = self.apps_api.list_namespaced_deployment(
                namespace=self.namespace,
                label_selector=f"app={app_selector}"
            )
            for d in deployments.items:
                name = d.metadata.name
                
                # patch to force rollout restart
                patch = {
                    "spec": {
                        "template": {
                            "metadata": {
                                "annotations": {
                                    "kubectl.kubernetes.io/restartedAt": datetime.datetime.now(datetime.timezone.utc).isoformat()
                                }
                            }
                        }
                    }
                }
                self.apps_api.patch_namespaced_deployment(
                    name=name,
                    namespace=self.namespace,
                    body=patch
                )
                logger.info(f"Triggered rollout restart for {name}")
                await self.log_incident(app_selector, "RolloutRestart", "Triggered rollout restart due to pod anomalies.")
        except ApiException as e:
            logger.error(f"Failed to rollout restart {app_selector}: {e}")

    async def monitor_loop(self):
        self.is_running = True
        logger.info("Self-healing monitor loop started.")
        while self.is_running:
            try:
                deployments = self.apps_api.list_namespaced_deployment(namespace=self.namespace)
                for d in deployments.items:
                    app_name = d.metadata.labels.get('app', d.metadata.name)
                    
                    desired = d.spec.replicas or 0
                    ready = d.status.ready_replicas or 0
                    
                    if desired > 0 and ready < desired:
                        logger.warning(f"Anomaly detected in {app_name}. Desired: {desired}, Ready: {ready}")
                        await self.heal_podkill(app_name)
            except ApiException as e:
                logger.error(f"API Exception in monitor loop: {e}")
                
            await asyncio.sleep(15)  # Polling interval
            
    def stop(self):
        self.is_running = False
