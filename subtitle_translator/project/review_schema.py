"""Review history is append-only. Current findings are derived from live cues."""

REVIEW_SCHEMA = (
    """CREATE TABLE review_actions (
        request_id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(project_id),
        entry_id TEXT NOT NULL REFERENCES entries(entry_id), finding_id TEXT NOT NULL,
        action TEXT NOT NULL, revision INTEGER NOT NULL, actor TEXT NOT NULL,
        reason TEXT NOT NULL, evidence_json TEXT NOT NULL, created_at TEXT NOT NULL)""",
    "CREATE INDEX review_by_project ON review_actions(project_id, finding_id)",
    """CREATE TABLE corrections (
        project_id TEXT NOT NULL REFERENCES projects(project_id),
        correction_id TEXT NOT NULL, request_id TEXT NOT NULL, entry_id TEXT NOT NULL REFERENCES entries(entry_id),
        before_text TEXT NOT NULL, after_text TEXT NOT NULL, reason TEXT NOT NULL, actor TEXT NOT NULL,
        change_id TEXT REFERENCES changes(change_id), proposal_id TEXT REFERENCES proposals(proposal_id),
        created_at TEXT NOT NULL, PRIMARY KEY(project_id, correction_id))""",
    "CREATE INDEX correction_history ON corrections(change_id)",
)
