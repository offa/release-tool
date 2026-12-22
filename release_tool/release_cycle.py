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
from pathlib import Path

import git

from release_tool.cmake import CMakeProject
from release_tool.project import Project, validate_version
from release_tool.pyproject import PythonProject
from release_tool.release_exception import ReleaseException


class UnsupportedProjectException(ReleaseException):
    pass


class ConditionFailedException(ReleaseException):
    pass


_PROJECT_TYPES: tuple[tuple[str, type[Project]], ...] = (
    (CMakeProject.PROJECT_CONFIG, CMakeProject),
    (PythonProject.PROJECT_CONFIG, PythonProject),
)


def _version_paths(proj: Project, repo: git.Repo) -> list[str]:
    working_dir = Path(repo.working_dir)
    return [
        Path(path).relative_to(working_dir).as_posix() for path in proj.version_files
    ]


def _commit_changes(proj: Project, repo: git.Repo, message: str) -> None:
    repo.index.add(_version_paths(proj, repo))
    repo.index.commit(message)


class Step(abc.ABC):
    @abc.abstractmethod
    def execute(self, proj: Project, repo: git.Repo, new_version: str) -> None:
        raise NotImplementedError


def _check_version(value: str, label: str) -> None:
    try:
        validate_version(value, label)
    except ValueError as ex:
        raise ConditionFailedException(str(ex)) from ex


class PreconditionStep(Step):
    def execute(self, proj: Project, repo: git.Repo, new_version: str) -> None:
        _check_version(new_version, "version")
        if repo.is_dirty():
            raise ConditionFailedException("The project contains uncommited changes")
        if proj.version == new_version:
            raise ConditionFailedException("Version already up-to-date")


class UpdateVersionStep(Step):
    def execute(self, proj: Project, repo: git.Repo, new_version: str) -> None:
        proj.set_new_version(new_version)


class CommitAndTagStep(Step):
    def __init__(self, message: str | None = None) -> None:
        self.__message = message if message else "Release v$v"

    def execute(self, proj: Project, repo: git.Repo, new_version: str) -> None:
        commit_message = self.__message.replace("$v", new_version)
        _commit_changes(proj, repo, commit_message)
        repo.create_tag(f"v{new_version}", message=commit_message)


class SetNextVersionStep(Step):
    def __init__(self, next_version: str) -> None:
        _check_version(next_version, "next version")
        self.__next_version = next_version

    def execute(self, proj: Project, repo: git.Repo, new_version: str) -> None:
        proj.set_new_version(self.__next_version)
        _commit_changes(proj, repo, "Prepare next iteration")


# Backwards-compatible alias for the pre-existing class name.
SetNextVersion = SetNextVersionStep  # pylint: disable=invalid-name


class ReleaseCycle:
    def __init__(self, proj: Project, repo: git.Repo, steps: list[Step]) -> None:
        self.__proj = proj
        self.__repo = repo
        self.__steps = steps

    @classmethod
    def from_path(cls, path: str, steps: list[Step]) -> "ReleaseCycle":
        project_dir = Path(path)
        matches = [
            (config_file, project_cls)
            for config_file, project_cls in _PROJECT_TYPES
            if (project_dir / config_file).is_file()
        ]

        if not matches:
            raise UnsupportedProjectException(f"no supported project found at '{path}'")
        if len(matches) > 1:
            names = ", ".join(f"'{name}'" for name, _ in matches)
            raise UnsupportedProjectException(
                f"multiple supported project files found at '{path}': "
                f"{names}; remove or relocate one of them"
            )

        _, project_cls = matches[0]
        repo = git.Repo(path)
        return cls(project_cls(path), repo, steps)

    def number_of_steps(self) -> int:
        return len(self.__steps)

    @property
    def repository(self) -> git.Repo:
        return self.__repo

    @property
    def project(self) -> Project:
        return self.__proj

    def create_release(self, new_version: str) -> None:
        version = new_version.strip()
        for step in self.__steps:
            step.execute(self.__proj, self.__repo, version)
