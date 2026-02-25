"""
Sprint Status Tracker
=====================

Parses and updates BMAD's sprint-status.yaml file.
Tracks story statuses: backlog → ready-for-dev → in-progress → review → done
"""

import re
from pathlib import Path
from typing import Optional


# Story status values
STATUS_BACKLOG = "backlog"
STATUS_READY = "ready-for-dev"
STATUS_IN_PROGRESS = "in-progress"
STATUS_REVIEW = "review"
STATUS_DONE = "done"

# Pattern for story keys: digit-digit-name (e.g., "1-2-user-auth")
STORY_KEY_PATTERN = re.compile(r"^\d+-\d+-.+$")

# Pattern for epic keys: epic-N
EPIC_KEY_PATTERN = re.compile(r"^epic-\d+$")

# Pattern for retrospective keys
RETRO_KEY_PATTERN = re.compile(r"^epic-\d+-retrospective$")


class SprintTracker:
    """Reads and writes BMAD sprint-status.yaml."""

    def __init__(self, status_file: Path):
        self.status_file = status_file
        self._lines: list[str] = []
        self._statuses: dict[str, str] = {}
        self._loaded = False

    def load(self) -> bool:
        """Load and parse the sprint status file. Returns True if successful."""
        if not self.status_file.exists():
            return False

        with open(self.status_file, "r", encoding="utf-8") as f:
            self._lines = f.readlines()

        self._statuses = {}
        in_dev_status = False

        for line in self._lines:
            stripped = line.strip()

            if stripped == "development_status:":
                in_dev_status = True
                continue

            if in_dev_status:
                # End of development_status block
                if stripped and not stripped.startswith("#") and ":" in stripped:
                    key, _, value = stripped.partition(":")
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")

                    # Check if this is a top-level key (not indented = new section)
                    if not line.startswith(" ") and not line.startswith("\t"):
                        if key != "development_status":
                            in_dev_status = False
                            continue

                    self._statuses[key] = value

        self._loaded = True
        return True

    def get_next_story(self) -> Optional[str]:
        """Find the first story with 'ready-for-dev' status."""
        if not self._loaded:
            self.load()

        for key, status in self._statuses.items():
            if self._is_story_key(key) and status == STATUS_READY:
                return key
        return None

    def get_in_progress_story(self) -> Optional[str]:
        """Find a story with 'in-progress' status (resumable)."""
        if not self._loaded:
            self.load()

        for key, status in self._statuses.items():
            if self._is_story_key(key) and status == STATUS_IN_PROGRESS:
                return key
        return None

    def update_story_status(self, story_key: str, new_status: str) -> bool:
        """Update a story's status in the file. Returns True if successful."""
        if not self._loaded:
            if not self.load():
                return False

        if story_key not in self._statuses:
            return False

        # Update in-memory
        old_status = self._statuses[story_key]
        self._statuses[story_key] = new_status

        # Update file content
        updated_lines = []
        for line in self._lines:
            stripped = line.strip()
            if stripped.startswith(f"{story_key}:"):
                # Preserve indentation
                indent = line[:len(line) - len(line.lstrip())]
                updated_lines.append(f"{indent}{story_key}: {new_status}\n")
            else:
                updated_lines.append(line)

        self._lines = updated_lines

        with open(self.status_file, "w", encoding="utf-8") as f:
            f.writelines(self._lines)

        return True

    def get_summary(self) -> str:
        """Get a formatted summary of sprint status."""
        if not self._loaded:
            if not self.load():
                return "Sprint status file not found"

        stories = {k: v for k, v in self._statuses.items() if self._is_story_key(k)}
        total = len(stories)
        if total == 0:
            return "No stories found in sprint status"

        by_status = {}
        for key, status in stories.items():
            by_status.setdefault(status, []).append(key)

        done_count = len(by_status.get(STATUS_DONE, []))
        ready_count = len(by_status.get(STATUS_READY, []))
        in_progress_count = len(by_status.get(STATUS_IN_PROGRESS, []))
        review_count = len(by_status.get(STATUS_REVIEW, []))
        backlog_count = len(by_status.get(STATUS_BACKLOG, []))

        lines = [
            f"Sprint Progress: {done_count}/{total} stories done",
            f"  done: {done_count}  review: {review_count}  "
            f"in-progress: {in_progress_count}  ready: {ready_count}  "
            f"backlog: {backlog_count}",
        ]

        if in_progress_count > 0:
            lines.append(f"  Current: {', '.join(by_status[STATUS_IN_PROGRESS])}")
        if ready_count > 0:
            lines.append(f"  Next up: {by_status[STATUS_READY][0]}")

        return "\n".join(lines)

    def is_all_done(self) -> bool:
        """Check if all stories are done."""
        if not self._loaded:
            self.load()

        stories = {k: v for k, v in self._statuses.items() if self._is_story_key(k)}
        return all(v == STATUS_DONE for v in stories.values()) and len(stories) > 0

    @staticmethod
    def _is_story_key(key: str) -> bool:
        """Check if a key is a story key (not epic or retrospective)."""
        if EPIC_KEY_PATTERN.match(key):
            return False
        if RETRO_KEY_PATTERN.match(key):
            return False
        if STORY_KEY_PATTERN.match(key):
            return True
        return False
