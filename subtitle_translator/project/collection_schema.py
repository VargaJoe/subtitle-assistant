"""Import metadata and verified file pointers for schema 5."""

COLLECTION_SCHEMA = (
    """CREATE TABLE collection_sources (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id),
        variant TEXT NOT NULL, sdh INTEGER, request_id TEXT NOT NULL REFERENCES requests(request_id))""",
    """CREATE TABLE delivery_files (
        project_id TEXT PRIMARY KEY REFERENCES projects(project_id), revision INTEGER NOT NULL,
        request_id TEXT NOT NULL REFERENCES requests(request_id), export_id TEXT NOT NULL REFERENCES requests(request_id),
        filename TEXT NOT NULL, sha256 TEXT NOT NULL)""",
    """CREATE TABLE delivery_archives (
        snapshot TEXT PRIMARY KEY, project_ids_json TEXT NOT NULL,
        request_id TEXT NOT NULL REFERENCES requests(request_id), filename TEXT NOT NULL,
        sha256 TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, report_sha256 TEXT NOT NULL)""",
)
