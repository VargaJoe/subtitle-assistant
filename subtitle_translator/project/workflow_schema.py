"""Additional schema for recoverable collection runs (workspace version 5)."""

WORKFLOW_SCHEMA = (
    """CREATE TABLE workflows(
        run_id TEXT PRIMARY KEY, selected_json TEXT NOT NULL, options_json TEXT NOT NULL,
        started_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1)""",
    "CREATE UNIQUE INDEX one_active_workflow ON workflows(active) WHERE active=1",
    """CREATE TABLE workflow_drafts(
        run_id TEXT NOT NULL REFERENCES workflows(run_id),
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        unit_id TEXT NOT NULL, fingerprint TEXT NOT NULL, targets_json TEXT NOT NULL,
        batch_id TEXT NOT NULL, actor TEXT NOT NULL, saved_at TEXT NOT NULL,
        PRIMARY KEY(run_id,project_id,unit_id))""",
    """CREATE TABLE workflow_steps(
        id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES workflows(run_id),
        project_id TEXT, operation TEXT NOT NULL, stats_json TEXT NOT NULL, created_at TEXT NOT NULL)""",
)


def additions():
    from .collection_schema import COLLECTION_SCHEMA
    from .review_schema import REVIEW_SCHEMA
    return (*WORKFLOW_SCHEMA, *COLLECTION_SCHEMA, *REVIEW_SCHEMA)
