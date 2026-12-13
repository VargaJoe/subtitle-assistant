"""Remove only version-five tables before simulating a legacy local workspace."""

import re
from subtitle_translator.project.workflow_schema import additions


def remove_m4(db):
    for sql in reversed(additions()):
        match = re.match(r"\s*CREATE TABLE (?:IF NOT EXISTS )?(\w+)", sql, re.I)
        if match:
            db.execute(f'DROP TABLE "{match[1]}"')
