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

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, call, patch

import git

from release_tool.cmake import CMakeProject
from release_tool.pyproject import PythonProject
from release_tool.release_cycle import (
    CommitAndTagStep,
    ConditionFailedException,
    PreconditionStep,
    ReleaseCycle,
    SetNextVersionStep,
    UnsupportedProjectException,
    UpdateVersionStep,
)

from .helpers import write_file

CMAKE_CONTENT = "project(TestProj VERSION 1.2.3)\n"
PYPROJECT_CONTENT = '[project]\nname = "TestProj"\nversion = "1.2.3"\n'


class TestReleaseCycle(unittest.TestCase):
    def test_project_and_repository_from_path(self) -> None:
        with tempfile.TemporaryDirectory() as proj_dir:
            write_file(Path(proj_dir) / "CMakeLists.txt", CMAKE_CONTENT)
            with patch.object(git.Repo, "__init__", lambda p0, p1: None):
                cycle = ReleaseCycle.from_path(proj_dir, [MagicMock()])

        self.assertIsInstance(cycle.project, CMakeProject)
        self.assertEqual(cycle.project.name, "TestProj")
        self.assertIsInstance(cycle.repository, git.Repo)
        self.assertEqual(1, cycle.number_of_steps())

    def test_python_project_and_repository_from_path(self) -> None:
        with tempfile.TemporaryDirectory() as proj_dir:
            write_file(Path(proj_dir) / "pyproject.toml", PYPROJECT_CONTENT)
            with patch.object(git.Repo, "__init__", lambda p0, p1: None):
                cycle = ReleaseCycle.from_path(proj_dir, [MagicMock()])

        self.assertIsInstance(cycle.project, PythonProject)
        self.assertEqual(cycle.project.name, "TestProj")
        self.assertIsInstance(cycle.repository, git.Repo)
        self.assertEqual(1, cycle.number_of_steps())

    def test_from_path_throws_if_no_project_file(self) -> None:
        with tempfile.TemporaryDirectory() as proj_dir:
            with (
                patch("release_tool.release_cycle.git.Repo") as mock_repo,
                self.assertRaises(UnsupportedProjectException),
            ):
                ReleaseCycle.from_path(proj_dir, [MagicMock()])
            mock_repo.assert_not_called()

    def test_from_path_throws_if_multiple_project_files(self) -> None:
        with tempfile.TemporaryDirectory() as proj_dir:
            write_file(Path(proj_dir) / "CMakeLists.txt", CMAKE_CONTENT)
            write_file(Path(proj_dir) / "pyproject.toml", PYPROJECT_CONTENT)
            with (
                patch("release_tool.release_cycle.git.Repo") as mock_repo,
                self.assertRaises(UnsupportedProjectException) as context,
            ):
                ReleaseCycle.from_path(proj_dir, [MagicMock()])
            mock_repo.assert_not_called()

        self.assertIn("multiple supported project files", str(context.exception))
        self.assertIn("CMakeLists.txt", str(context.exception))
        self.assertIn("pyproject.toml", str(context.exception))

    def test_step_executed(self) -> None:
        proj, repo = _create_mocks("0.1.0")
        step = MagicMock()

        cycle = ReleaseCycle(proj, repo, [step])
        cycle.create_release("0.1.1")

        self.assertEqual(1, step.execute.call_count)
        step.execute.assert_called_once_with(proj, repo, "0.1.1")

    def test_steps_executed_in_order(self) -> None:
        proj, repo = _create_mocks("6.6.7")
        steps = [MagicMock(), MagicMock(), MagicMock()]

        cycle = ReleaseCycle(proj, repo, steps)

        expected_args = (proj, repo, "6.7.8")
        manager = Mock()
        (manager.step_0, manager.step_1, manager.step_2) = (
            steps[0],
            steps[1],
            steps[2],
        )

        cycle.create_release("6.7.8")

        expected_calls = [
            call.step_0.execute(*expected_args),
            call.step_1.execute(*expected_args),
            call.step_2.execute(*expected_args),
        ]
        self.assertEqual(expected_calls, manager.mock_calls)

    def test_create_release_strips_whitespaces(self) -> None:
        proj, repo = _create_mocks("0.1.0")
        step = MagicMock()

        cycle = ReleaseCycle(proj, repo, [step])
        cycle.create_release("\t\n 0.3.4  ")

        self.assertEqual(1, step.execute.call_count)
        step.execute.assert_called_once_with(proj, repo, "0.3.4")


class TestPreconditionStep(unittest.TestCase):
    def test_passes_if_repo_not_dirty(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        step.execute(proj, repo, "0.1.3")

    def test_fails_if_repo_dirty(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=True)

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException):
            step.execute(proj, repo, "0.1.3")

    def test_passes_if_different_version(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        step.execute(proj, repo, "0.1.3")

    def test_fails_if_same_version(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException):
            step.execute(proj, repo, "0.1.2")

    def test_fails_if_version_format_is_invalid(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException) as context:
            step.execute(proj, repo, "not-a-version")

        self.assertIn("Invalid version", str(context.exception))

    def test_fails_if_version_has_a_v_prefix(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException):
            step.execute(proj, repo, "v0.1.3")

    def test_fails_if_version_is_empty(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException):
            step.execute(proj, repo, "")

    def test_fails_if_version_contains_whitespace(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException):
            step.execute(proj, repo, "1.2 3")

    def test_passes_for_valid_version_formats(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)

        step = PreconditionStep()
        for version in (
            "1",
            "12",
            "1.2",
            "1.2.3",
            "1.2.3.4.5",
            "1.2.3-dev",
            "1.2-rc3",
            "34.5676",
            "59.5939dev0",
        ):
            with self.subTest(version=version):
                step.execute(proj, repo, version)


class TestUpdateVersionStep(unittest.TestCase):
    def test_sets_new_version(self) -> None:
        proj, repo = _create_mocks("0.0.1")

        step = UpdateVersionStep()
        step.execute(proj, repo, "0.1.3")
        proj.set_new_version.assert_called_once_with("0.1.3")


class TestCommitAndTagStep(unittest.TestCase):
    def test_commits_changes_and_creates_tag(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        _set_config_paths(proj, repo)

        step = CommitAndTagStep()
        step.execute(proj, repo, "1.2.3")
        repo.index.add.assert_called_once_with(["CMakeLists.txt"])
        repo.index.commit.assert_called_once_with("Release v1.2.3")
        repo.create_tag.assert_called_once_with("v1.2.3", message="Release v1.2.3")

    def test_commits_changes_and_creates_tag_with_message(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        _set_config_paths(proj, repo)

        step = CommitAndTagStep("Custom message for version '$v'")
        step.execute(proj, repo, "1.2.3")
        repo.index.add.assert_called_once_with(["CMakeLists.txt"])
        repo.index.commit.assert_called_once_with("Custom message for version '1.2.3'")
        repo.create_tag.assert_called_once_with(
            "v1.2.3", message="Custom message for version '1.2.3'"
        )

    def test_commits_config_of_subdirectory_project(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        proj.version_files = [Path("/repo/example/project/CMakeLists.txt")]
        repo.working_dir = "/repo"

        step = CommitAndTagStep()
        step.execute(proj, repo, "1.2.3")

        repo.index.add.assert_called_once_with(["example/project/CMakeLists.txt"])

    def test_commits_all_version_files(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        proj.version_files = [
            Path("/repo/example/project/pyproject.toml"),
            Path("/repo/example/project/pkg/version.py"),
        ]
        repo.working_dir = "/repo"

        step = CommitAndTagStep()
        step.execute(proj, repo, "1.2.3")

        repo.index.add.assert_called_once_with(
            ["example/project/pyproject.toml", "example/project/pkg/version.py"]
        )


class TestSetNextVersionStep(unittest.TestCase):
    def test_sets_next_version_with_commit(self) -> None:
        proj, repo = _create_mocks("0.0.1")
        _set_config_paths(proj, repo)

        step = SetNextVersionStep("0.2.0")
        step.execute(proj, repo, "0.1.3")

        proj.set_new_version.assert_called_once_with("0.2.0")
        repo.index.add.assert_called_once_with(["CMakeLists.txt"])
        repo.index.commit.assert_called_once_with("Prepare next iteration")

    def test_sets_next_version_stages_all_version_files(self) -> None:
        proj, repo = _create_mocks("0.0.1")
        proj.version_files = [
            Path("/repo/pyproject.toml"),
            Path("/repo/pkg/version.py"),
        ]
        repo.working_dir = "/repo"

        step = SetNextVersionStep("0.2.0")
        step.execute(proj, repo, "0.1.3")

        proj.set_new_version.assert_called_once_with("0.2.0")
        repo.index.add.assert_called_once_with(["pyproject.toml", "pkg/version.py"])
        repo.index.commit.assert_called_once_with("Prepare next iteration")

    def test_raises_if_next_version_format_is_invalid(self) -> None:
        with self.assertRaises(ConditionFailedException) as context:
            SetNextVersionStep("v0.2.0")

        self.assertIn("Invalid next version", str(context.exception))


def _create_mocks(version: str) -> tuple[MagicMock, MagicMock]:
    proj = MagicMock()
    repo = MagicMock()
    proj.version = version
    return (proj, repo)


def _set_config_paths(proj: MagicMock, repo: MagicMock) -> None:
    proj.version_files = [Path("/repo/CMakeLists.txt")]
    repo.working_dir = "/repo"
