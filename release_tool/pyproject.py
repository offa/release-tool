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

import re
from pathlib import Path
from typing import Any

from release_tool._python_module import find_version_assignment
from release_tool._toml_editor import parse_toml, replace_project_version
from release_tool.file_utils import load_file
from release_tool.project import Project

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class PythonProject(Project):
    PROJECT_CONFIG = "pyproject.toml"

    def __init__(self, proj_dir: str | Path) -> None:
        super().__init__(proj_dir)
        config = parse_toml(load_file(self._project_path(self.PROJECT_CONFIG)))
        project = _project_table(config)
        self.__name = _required_string(project, "name", "[project].name")

        dynamic = project.get("dynamic", [])
        if not isinstance(dynamic, list) or any(
            not isinstance(item, str) for item in dynamic
        ):
            raise ValueError("'[project].dynamic' must be an array of strings")

        has_direct_version = "version" in project
        has_dynamic_version = "version" in dynamic
        if has_direct_version and has_dynamic_version:
            raise ValueError(
                "'[project]' must not define both 'version' and dynamic 'version'"
            )

        if has_dynamic_version:
            self.__version_file, self.__attribute = _resolve_dynamic_version(
                self._proj_dir, config
            )
            self._version = _read_version_from_module(
                self._proj_dir, self.__version_file, self.__attribute
            )
        elif has_direct_version:
            self._version = _required_string(project, "version", "[project].version")
            self.__version_file = Path(self.PROJECT_CONFIG)
            self.__attribute = None
        else:
            raise ValueError(
                "No version found in '[project]'; expected a direct version "
                "or a supported dynamic version"
            )

    @property
    def name(self) -> str:
        return self.__name

    def _version_filename(self) -> Path:
        return self.__version_file

    def _replace_version(self, content: str, new_version: str) -> str:
        if self.__attribute is None:
            return replace_project_version(content, new_version)

        assignment = find_version_assignment(content, self.__attribute)
        return content[: assignment.start] + new_version + content[assignment.end :]


def _project_table(config: dict[str, Any]) -> dict[str, Any]:
    project = config.get("project")
    if not isinstance(project, dict):
        raise ValueError("No '[project]' table found in 'pyproject.toml'")  # noqa: TRY004
    return project


def _required_string(table: dict[str, Any], key: str, label: str) -> str:
    value = table.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{label}' must be a non-empty string")
    return value.strip()


def _resolve_dynamic_version(
    proj_dir: str | Path, config: dict[str, Any]
) -> tuple[Path, str]:
    attribute_path = _dynamic_version_attribute(config)
    module_path, attribute = _split_attribute(attribute_path)
    version_file = _resolve_module_file(proj_dir, module_path)
    return version_file, attribute


def _nested_table(table: dict[str, Any], *keys: str) -> dict[str, Any] | None:
    current: Any = table
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current if isinstance(current, dict) else None


def _dynamic_version_attribute(config: dict[str, Any]) -> str:
    dynamic = _nested_table(config, "tool", "setuptools", "dynamic")
    if dynamic is None:
        raise ValueError(
            "Dynamic version requires '[tool.setuptools.dynamic]' configuration"
        )

    version = dynamic.get("version")
    error = "Unsupported dynamic version configuration; expected {attr = '...'}"
    if not isinstance(version, dict) or set(version) != {"attr"}:
        raise ValueError(error)

    attr = version["attr"]
    if not isinstance(attr, str):
        raise ValueError(error)  # noqa: TRY004
    attr = attr.strip()
    if not attr:
        raise ValueError(error)
    return attr


def _split_attribute(attribute_path: str) -> tuple[str, str]:
    parts = attribute_path.split(".")
    if len(parts) < 2 or not all(_IDENTIFIER_RE.fullmatch(part) for part in parts):
        raise ValueError(
            f"Invalid dynamic version attribute '{attribute_path}'; "
            "expected 'module.attribute'"
        )
    return ".".join(parts[:-1]), parts[-1]


def _resolve_module_file(proj_dir: str | Path, module_path: str) -> Path:
    project_dir = Path(proj_dir)
    module_file = Path(*module_path.split("."))
    candidates = [
        root / candidate
        for root in (Path(), Path("src"))
        for candidate in (module_file.with_suffix(".py"), module_file / "__init__.py")
    ]
    existing = [
        candidate for candidate in candidates if (project_dir / candidate).is_file()
    ]

    if not existing:
        raise ValueError(f"Unable to resolve module '{module_path}' in '{proj_dir}'")
    if len(existing) > 1:
        raise ValueError(
            f"Ambiguous module '{module_path}' in '{proj_dir}': "
            f"{', '.join(str(candidate) for candidate in existing)}"
        )
    return existing[0]


def _read_version_from_module(proj_dir: Path, filename: Path, attribute: str) -> str:
    content = load_file(proj_dir / filename)
    assignment = find_version_assignment(content, attribute)
    version = assignment.value.strip()
    if not version:
        raise ValueError(f"Empty version assignment for '{attribute}' in '{filename}'")
    return version
