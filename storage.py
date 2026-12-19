"""Atomic, owner-only files for local measurements."""

import json
import os
import tempfile
from pathlib import Path


def write_private(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as out:
        temporary = Path(out.name)
        try:
            json.dump(data, out, allow_nan=False)
            out.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
