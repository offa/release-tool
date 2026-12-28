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

from typing import Any

import tomlkit
from tomlkit.exceptions import TOMLKitError


def parse_toml(content: str) -> dict[str, Any]:
    try:
        return tomlkit.parse(content)
    except TOMLKitError as ex:
        raise ValueError(f"Invalid TOML: {ex}") from ex


def replace_project_version(content: str, new_version: str) -> str:
    document = parse_toml(content)
    project = document.get("project")
    if not isinstance(project, dict):
        raise ValueError(  # noqa: TRY004
            "Unable to locate '[project]' table in 'pyproject.toml'"
        )
    if not isinstance(project.get("version"), str):
        raise ValueError(  # noqa: TRY004
            "Unable to locate a supported '[project].version' entry in pyproject.toml"
        )

    project["version"] = new_version
    return tomlkit.dumps(document)
