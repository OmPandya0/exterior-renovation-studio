from pathlib import Path


class RenderStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def path_for(self, project_id: str, render_id: str) -> Path:
        path = (self.root / project_id / "renders" / f"{render_id}.png").resolve()
        if self.root not in path.parents:
            raise ValueError("Unsafe render path")
        return path

    def relative_path(self, project_id: str, render_id: str) -> str:
        return str(self.path_for(project_id, render_id).relative_to(self.root))
