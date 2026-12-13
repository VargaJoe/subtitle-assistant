"""Shared fixed dispatch table for the season workflow."""

READS = {
    "collection.plan": "plan_import",
    "delivery.status": "delivery_status",
    "review.search": "search_work",
    "review.impact": "preview_impact",
    "review.report": "quality_report",
    "workflow.status": "workflow_status",
    "workflow.packet": "workflow_packet",
    "workflow.verify": "verify_workflow",
    "workflow.check": "check_work",
}
WRITES = {
    "collection.apply": "apply_import",
    "delivery.publish": "publish_delivery",
    "review.edit": "review_edit",
    "workflow.start": "start_workflow",
    "workflow.resume": "resume_workflow",
    "workflow.analyze": "save_analysis",
    "workflow.draft": "save_draft",
}
NEW_OPERATIONS = {**READS, **WRITES}
