import os
import re
import subprocess
import traceback
import logging
import frappe
from frappe.utils.background_jobs import enqueue

# -------------------------------------------------------------------
# Global Configuration
# -------------------------------------------------------------------
os.environ["KUBECONFIG"] = "/home/frappe/.kube/config"
frappe.utils.logger.set_log_level("DEBUG")
logger = frappe.logger("deployment", allow_site=True)

# -------------------------------------------------------------------
# Utility Functions
# -------------------------------------------------------------------

def start_deployment_process(docname: str):
    """Entry point — enqueue deployment process."""
    logger.info(f"[start_deployment_process] Enqueuing deployment for {docname}")
    enqueue(
        "web_idlistack.deployment.process_deployment",
        docname=docname,
        queue="long",
        job_name=f"deploy-process-{docname}",
    )
    logger.info(f"[start_deployment_process] Deployment enqueued for {docname}")


def sanitize_name(name: str) -> str:
    """Make Helm-compatible names (<=53 chars, lowercase, valid chars only)."""
    safe = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")
    return safe[:53]


def ensure_namespace(namespace: str, doc):
    """Ensure Kubernetes namespace exists. Create if missing."""
    logger.info(f"[ensure_namespace] Checking namespace: {namespace}")
    result = subprocess.run(["kubectl", "get", "ns", namespace], capture_output=True, text=True)

    if result.returncode == 0:
        doc.namespace_status = "Exists"
        logger.info(f"[ensure_namespace] Namespace '{namespace}' already exists.")
    else:
        logger.info(f"[ensure_namespace] Namespace '{namespace}' not found, creating...")
        create_result = subprocess.run(["kubectl", "create", "ns", namespace], capture_output=True, text=True)
        doc.namespace_status = "Created" if create_result.returncode == 0 else "Failed"

    doc.namespace = namespace
    doc.save(ignore_permissions=True)
    return doc.namespace_status in ["Exists", "Created"]


def build_helm_command(doc, release, chart_path, namespace, mode="upgrade"):
    """Build Helm command dynamically based on mode ('template' or 'upgrade')."""
    common_args = [
        "-n", namespace,
        "--set", f"labels.organization={doc.organization}",
        "--set", f"labels.environment={doc.environment or 'production'}",
        "--set", f"labels.region={doc.region or 'in-central'}",
        "--set", f"labels.appType={doc.app_type}",
        "--set", f"ingress.hosts[0].host={doc.domain}",
        "--set", f"ingress.tls[0].secretName={release}-tls",
    ]

    if mode == "template":
        return ["helm", "template", release, chart_path] + common_args
    elif mode == "upgrade":
        return ["helm", "upgrade", "--install", release, chart_path] + common_args
    else:
        raise ValueError("Invalid mode. Use 'template' or 'upgrade'.")


# -------------------------------------------------------------------
# Helm Execution Logic (no streaming)
# -------------------------------------------------------------------

def run_helm_command(cmd):
    """Run a shell command and return (rc, stdout, stderr)."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def run_helm_deployment(doc, release, chart_path, namespace):
    """Run Helm template and upgrade (no streaming)."""

    # Step 1 — Helm Template
    template_cmd = build_helm_command(doc, release, chart_path, namespace, mode="template")
    doc.cmd = " ".join(template_cmd)
    doc.save(ignore_permissions=True)

    frappe.publish_realtime("deployment_progress", {"percent": 30, "msg": "Validating Helm template..."})
    logger.info(f"[run_helm_deployment] Running Helm template: {doc.cmd}")

    rc, stdout, stderr = run_helm_command(template_cmd)
    doc.helm_template = stdout  # full manifest output
    doc.save(ignore_permissions=True)

    if rc != 0:
        raise Exception(f"Helm template validation failed: {stderr}")

    frappe.publish_realtime("deployment_progress", {"percent": 50, "msg": "Template validation passed."})

    # Step 2 — Helm Upgrade
    upgrade_cmd = build_helm_command(doc, release, chart_path, namespace, mode="upgrade")
    frappe.publish_realtime("deployment_progress", {"percent": 70, "msg": "Deploying Helm chart..."})
    logger.info(f"[run_helm_deployment] Running Helm upgrade: {' '.join(upgrade_cmd)}")

    rc, stdout, stderr = run_helm_command(upgrade_cmd)

    #Keep only Helm summary before YAML
    summary = stdout.split('---', 1)[0].strip() if stdout else ""
    doc.logs = summary
    doc.status = "Success" if rc == 0 else "Failed"
    doc.release_name = release
    doc.save(ignore_permissions=True)

    if rc != 0:
        raise Exception(f"Helm upgrade failed: {stderr}")

    frappe.publish_realtime(
        "deployment_progress",
        {"percent": 100, "msg": f"Deployment successful for {release}"},
    )
    logger.info(f"[run_helm_deployment] Deployment successful for {release}")


# -------------------------------------------------------------------
# Main Deployment Flow
# -------------------------------------------------------------------

def process_deployment(docname: str):
    """Main deployment handler (executed by frappe.enqueue)."""
    logger.info(f"[process_deployment] Starting deployment for {docname}")

    doc = frappe.get_doc("New Deployment Request", docname)
    doc.status = "Running"
    doc.save(ignore_permissions=True)

    frappe.publish_realtime("deployment_progress", {"percent": 5, "msg": "Initializing deployment..."})

    try:
        #step 1 Validate chart path
        chart_path = frappe.get_app_path("web_idlistack", "helm_charts", doc.app_type)
        if not os.path.exists(chart_path):
            raise FileNotFoundError(f"Helm chart not found for app type: {doc.app_type}")

        #step 2 Prepare release and namespace
        namespace = sanitize_name(f"{doc.app_type}-{doc.organization}")
        release = sanitize_name(f"{doc.app_type}-{doc.organization}")
        logger.info(f"[process_deployment] Using namespace={namespace}, release={release}")

        frappe.publish_realtime("deployment_progress", {"percent": 10, "msg": f"Checking namespace {namespace}"})
        ensure_namespace(namespace, doc)
        frappe.publish_realtime("deployment_progress", {"percent": 20, "msg": f"Namespace ready: {namespace}"})

        #step 3 Run Helm deployment
        run_helm_deployment(doc, release, chart_path, namespace)

    except Exception as e:
        trace = traceback.format_exc()
        doc.status = "Failed"
        doc.logs = f"Error: {str(e)}\n\n{trace}"
        frappe.publish_realtime("deployment_progress", {"percent": 100, "msg": f"Error: {str(e)}"})
        logger.error(f"[process_deployment] Error: {e}\n{trace}")

    finally:
        doc.save(ignore_permissions=True)
        logger.info(f"[process_deployment] Finished deployment for {docname}")
