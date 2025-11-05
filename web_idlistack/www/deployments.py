import frappe
from datetime import datetime

logger = frappe.logger("deployment-page", allow_site=True)


@frappe.whitelist(allow_guest=False)
def get_deployments(context):
    try:
        deployments = frappe.get_all(
            "New Deployment Request",
            filters={"owner": frappe.session.user},
            fields=[
                "name",
                "organization",
                "app_type",
                "environment",
                "region",
                "domain",
                "status",
                "namespace",
                "namespace_status",
                "release_name",
                "plan_type",
                "valid_till",
                "cname",
                "modified",
            ],
            order_by="creation desc",
        )
    except Exception as e:
        logger.error(f"[deployments.get_deployments] DB query failed: {e}", exc_info=True)
        frappe.throw("Database error while fetching deployments.")

    today = datetime.today().date()
    result = []

    for d in deployments:
        try:
            plan = d.plan_type or "Free"
            valid_till = today
            days_left = 0

            # Handle valid_till gracefully
            if d.valid_till:
                try:
                    if hasattr(d.valid_till, "date"):
                        valid_till = d.valid_till.date()
                    else:
                        valid_till = datetime.strptime(str(d.valid_till), "%Y-%m-%d").date()
                except Exception:
                    logger.warning(f"[deployments] Invalid valid_till for {d.name}: {d.valid_till}")
                    valid_till = today

                days_left = (valid_till - today).days

            status = d.status or "Pending"

            # Auto-expire free plans
            if plan.lower() == "free" and days_left <= 0:
                status = "Expired"

            result.append({
                "name": d.name,
                "organization": d.organization or "Unknown",
                "app_type": d.app_type or "N/A",
                "environment": d.environment or "production",
                "region": d.region or "in-central",
                "domain": d.domain or "N/A",
                "cname": d.cname or "N/A",
                "namespace": d.namespace or "N/A",
                "namespace_status": d.namespace_status or "Unknown",
                "release_name": d.release_name or "N/A",
                "plan": plan,
                "valid_till": valid_till.strftime("%d %b %Y"),
                "days_left": days_left,
                "status": status,
                "last_updated": (
                    d.modified.strftime("%d %b %Y %H:%M")
                    if hasattr(d, "modified") else "N/A"
                ),
            })
        except Exception as e:
            logger.error(f"[deployments] Error processing {getattr(d, 'name', 'Unknown')}: {e}", exc_info=True)

    logger.info(f"[deployments] Returning {len(result)} records.")
    return result


def get_context(context):
    """Attach deployment data to the Jinja context for deployments.html"""
    context.deployments = get_deployments(context)
    context.title = "My Deployments"
