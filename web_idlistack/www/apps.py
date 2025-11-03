import frappe

def get_context(context):
    # Fetch only published apps
    context.apps = frappe.get_all(
        "App",
        fields=["name", "app_name", "app_logo", "description", "price","auto_migration_available"],
        filters={"published": 1},
        order_by="app_name asc"
    )
    context.title = "Available Applications"
