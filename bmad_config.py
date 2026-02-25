"""
BMAD Configuration Loader
=========================

Parses _bmad/bmm/config.yaml and resolves template variables
({project-root}, {output_folder}) to actual filesystem paths.
"""

import re
from pathlib import Path
from typing import Optional


# Default output folder if not specified in config
DEFAULT_OUTPUT_FOLDER = "docs"

# Config file relative path within a BMAD project
BMAD_CONFIG_RELATIVE = "_bmad/bmm/config.yaml"


class BmadConfig:
    """Loads and resolves BMAD project configuration."""

    def __init__(self, project_dir: Path):
        self.project_root = project_dir.resolve()
        self._raw: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        config_path = self.project_root / BMAD_CONFIG_RELATIVE
        if not config_path.exists():
            raise FileNotFoundError(
                f"BMAD config not found: {config_path}\n"
                f"Run 'npx bmad-method install' in the project first."
            )

        self._raw = {}
        with open(config_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if ":" in line:
                    key, _, value = line.partition(":")
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    self._raw[key] = value

    def _resolve(self, template: str) -> str:
        """Resolve template variables in a config value."""
        output_folder = self._raw.get("output_folder", DEFAULT_OUTPUT_FOLDER)
        result = template
        result = result.replace("{project-root}", str(self.project_root))
        result = result.replace("{output_folder}", output_folder)
        # Resolve any remaining {config_source:xxx} references
        result = re.sub(r"\{config_source:[^}]+\}", "", result)
        return result

    @property
    def project_name(self) -> str:
        return self._raw.get("project_name", self.project_root.name)

    @property
    def output_folder(self) -> str:
        return self._raw.get("output_folder", DEFAULT_OUTPUT_FOLDER)

    @property
    def planning_artifacts(self) -> Path:
        raw = self._raw.get("planning_artifacts", "{project-root}/docs/planning-artifacts")
        return Path(self._resolve(raw))

    @property
    def implementation_artifacts(self) -> Path:
        raw = self._raw.get("implementation_artifacts", "{project-root}/docs/implementation-artifacts")
        return Path(self._resolve(raw))

    @property
    def sprint_status_file(self) -> Path:
        return self.implementation_artifacts / "sprint-status.yaml"

    @property
    def communication_language(self) -> str:
        return self._raw.get("communication_language", "English")

    @property
    def document_output_language(self) -> str:
        return self._raw.get("document_output_language", "English")

    def find_story_file(self, story_key: str) -> Optional[Path]:
        """Find a story file by its key in implementation_artifacts."""
        impl_dir = self.implementation_artifacts
        if not impl_dir.exists():
            return None

        # Try exact match first
        exact = impl_dir / f"{story_key}.md"
        if exact.exists():
            return exact

        # Try glob pattern
        for f in impl_dir.glob(f"*{story_key}*.md"):
            return f

        return None

    def validate(self) -> list[str]:
        """Validate the configuration and return any issues."""
        issues = []
        if not (self.project_root / "_bmad").exists():
            issues.append("_bmad directory not found - BMAD not installed")
        if not self.sprint_status_file.exists():
            issues.append(
                f"sprint-status.yaml not found at {self.sprint_status_file}\n"
                f"  Run 'sprint-planning' workflow first to generate it."
            )
        return issues
