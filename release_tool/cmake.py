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

from release_tool.file_utils import load_file
from release_tool.project import Project


class CMakeProject(Project):
    __PATTERN = r"project\s*\((.+?)\)"
    PROJECT_CONFIG = "CMakeLists.txt"

    def __init__(self, proj_dir: str | Path) -> None:
        super().__init__(proj_dir)
        project_args = self.__parse_project_arguments(
            load_file(self._project_path(self.PROJECT_CONFIG))
        )
        self.__name = project_args[0].strip()
        self._version = project_args[_index_of_version_value(project_args)].strip()

    @property
    def name(self) -> str:
        return self.__name

    def _replace_version(self, content: str, new_version: str) -> str:
        match = re.search(self.__PATTERN, content, re.DOTALL)
        if match is None:
            raise ValueError(f"Invalid project(...): '{content}'")

        project_args = match.group(1).split(" ")
        idx = _index_of_version_value(project_args)
        project_args[idx] = _replace_version_value(project_args[idx], new_version)

        return (
            content[: match.start(1)] + " ".join(project_args) + content[match.end(1) :]
        )

    def __parse_project_arguments(self, input_string: str) -> list[str]:
        match = re.search(self.__PATTERN, input_string, re.DOTALL)
        if not match:
            raise ValueError(f"Invalid project(...): '{input_string}'")
        args = match.group(1).split(" ")
        tokens = [token for token in args if token.strip()]
        if not tokens:
            raise ValueError("No project name found in project(...)")
        return tokens


def _index_of(args: list[str], name: str) -> int:
    for index, element in enumerate(args):
        if element.strip() == name:
            return index
    raise ValueError(f"No element '{name}' found in '{args}'")


def _index_of_version_value(args: list[str]) -> int:
    idx = _index_of(args, "VERSION") + 1
    while idx < len(args) and args[idx].strip() == "":
        idx += 1
    if idx >= len(args):
        raise ValueError("No version value found after 'VERSION' keyword")
    if args[idx].strip().startswith("#"):
        raise ValueError("Expected version value after 'VERSION' keyword")
    return idx


def _replace_version_value(token: str, new_version: str) -> str:
    return re.sub(
        r"^(\s*)\S+", lambda _match: _match.group(1) + new_version, token, count=1
    )
