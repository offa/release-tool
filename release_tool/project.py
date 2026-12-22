# release-tool - Tool to create project releases
#
# Copyright (C) 2019-2026  offa
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import abc
import os
import re
from pathlib import Path

from release_tool.file_utils import load_file, write_file

_VERSION_RE = re.compile(r"[0-9][A-Za-z0-9.+-]*")


def is_valid_version(version: str) -> bool:
    return isinstance(version, str) and _VERSION_RE.fullmatch(version) is not None


def validate_version(version: str, label: str = "version") -> None:
    if not is_valid_version(version):
        raise ValueError(
            f"Invalid {label} '{version}': expected a version like "
            "'1.2.3' or '1.2.3-dev'"
        )


class Project(abc.ABC):
    PROJECT_CONFIG: str

    def __init__(self, proj_dir: str | Path) -> None:
        self._proj_dir = Path(os.path.abspath(proj_dir))
        self._version = ""

    def _project_path(self, filename: str | Path) -> Path:
        return self._proj_dir / filename

    def _version_filename(self) -> str | Path:
        return self.PROJECT_CONFIG

    @property
    def config_file(self) -> Path:
        """Absolute path to the project configuration file."""
        return self._project_path(self.PROJECT_CONFIG)

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Project name."""

    @property
    def version(self) -> str:
        """Current project version."""
        return self._version

    @property
    def version_files(self) -> list[Path]:
        """Absolute paths of files modified by ``set_new_version``.

        Release steps stage these files in the release commit.
        """
        return [self._project_path(self._version_filename())]

    @abc.abstractmethod
    def _replace_version(self, content: str, new_version: str) -> str:
        """Return ``content`` with the project version replaced."""

    def set_new_version(self, new_version: str) -> None:
        """Update the project version in its ``version_files``.

        Validation and transformation failures leave the files on disk and the
        in-memory version unchanged. The in-memory version is updated only after
        the write completes; the write itself is not atomic.
        """
        validate_version(new_version)
        path = self._project_path(self._version_filename())
        content = load_file(path)
        result = self._replace_version(content, new_version)
        write_file(path, result)
        self._version = new_version
