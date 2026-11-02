from __future__ import annotations

import shutil
from pathlib import Path

from data.storage.object_store import ObjectStore


class LocalObjectStore(ObjectStore):
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save_file(self, src_path: Path, dest_rel_path: str) -> str:
        dst = self.root / dest_rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst)
        return f"local://{dest_rel_path}"

    def resolve_uri(self, uri: str) -> Path:
        prefix = "local://"
        if not uri.startswith(prefix):
            raise ValueError(f"unsupported uri: {uri}")
        rel = uri[len(prefix) :]
        return self.root / rel
