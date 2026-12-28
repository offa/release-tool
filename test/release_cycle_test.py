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
    ReleaseStepException,
    SetNextVersionStep,
    Step,
    UnsupportedProjectException,
    UpdateVersionStep,
)
from release_tool.release_exception import ReleaseException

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

    def test_create_release_reports_failed_phase_and_completed_phases(self) -> None:
        proj, repo = _create_mocks("0.1.0")
        first = _NamedStep("first")
        error = OSError("disk full")
        second = _NamedStep("second", error)

        cycle = ReleaseCycle(proj, repo, [first, second])

        with self.assertRaises(ReleaseStepException) as context:
            cycle.create_release("0.2.0")

        exception = context.exception
        self.assertEqual(exception.failed_phase, "second")
        self.assertEqual(exception.completed_phases, ("first",))
        self.assertIn("completed phases: first", str(exception))
        self.assertIn("disk full", str(exception))
        self.assertIn("No automatic rollback was attempted", str(exception))
        self.assertIsInstance(exception.__cause__, OSError)

    def test_create_release_reports_no_completed_phases_for_first_failure(self) -> None:
        proj, repo = _create_mocks("0.1.0")
        step = _NamedStep("precondition", ValueError("failed"))

        cycle = ReleaseCycle(proj, repo, [step])

        with self.assertRaises(ReleaseStepException) as context:
            cycle.create_release("0.2.0")

        self.assertEqual(context.exception.completed_phases, ())
        self.assertIn("completed phases: none", str(context.exception))

    def test_create_release_does_not_wrap_unexpected_programming_errors(self) -> None:
        proj, repo = _create_mocks("0.1.0")
        step = _NamedStep("broken", AttributeError("programming error"))

        cycle = ReleaseCycle(proj, repo, [step])

        with self.assertRaises(AttributeError):
            cycle.create_release("0.2.0")

    def test_duplicate_tag_preflight_prevents_all_steps(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)
        existing_tag = Mock()
        existing_tag.name = "v0.1.3"
        repo.tags = [existing_tag]
        steps: list[Step] = [
            PreconditionStep(),
            UpdateVersionStep(),
            CommitAndTagStep(),
        ]

        cycle = ReleaseCycle(proj, repo, steps)

        with self.assertRaises(ReleaseStepException) as context:
            cycle.create_release("0.1.3")

        exception = context.exception
        self.assertEqual(exception.failed_phase, "preflight")
        self.assertEqual(exception.completed_phases, ())
        self.assertIsInstance(exception.__cause__, ConditionFailedException)
        proj.set_new_version.assert_not_called()
        repo.index.add.assert_not_called()
        repo.index.commit.assert_not_called()
        repo.create_tag.assert_not_called()

    def test_full_pipeline_reports_commit_created_when_tag_fails(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)
        repo.tags = []
        _set_config_paths(proj, repo)
        repo.create_tag.side_effect = git.GitCommandError("tag", 128)
        steps: list[Step] = [
            PreconditionStep(),
            UpdateVersionStep(),
            CommitAndTagStep(),
        ]

        cycle = ReleaseCycle(proj, repo, steps)

        with self.assertRaises(ReleaseStepException) as context:
            cycle.create_release("1.2.3")

        exception = context.exception
        self.assertEqual(exception.failed_phase, "commit and tag")
        self.assertEqual(exception.completed_phases, ("precondition", "update version"))
        self.assertIn("Release commit was created", str(exception))
        self.assertIn("completed phases: precondition, update version", str(exception))
        cause = exception.__cause__
        if cause is None:
            self.fail("ReleaseStepException has no cause")
        self.assertIsInstance(cause, ReleaseException)
        self.assertIsInstance(cause.__cause__, git.GitCommandError)
        proj.set_new_version.assert_called_once_with("1.2.3")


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

    def test_fails_if_release_tag_already_exists(self) -> None:
        proj, repo = _create_mocks("0.1.2")
        repo.is_dirty = MagicMock(return_value=False)
        existing_tag = Mock()
        existing_tag.name = "v0.1.3"
        repo.tags = [existing_tag]

        step = PreconditionStep()
        with self.assertRaises(ConditionFailedException) as context:
            step.execute(proj, repo, "0.1.3")

        self.assertIn("Tag 'v0.1.3' already exists", str(context.exception))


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

    def test_reports_created_commit_if_tag_creation_fails(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        _set_config_paths(proj, repo)
        repo.create_tag.side_effect = git.GitCommandError("tag", 128)

        step = CommitAndTagStep()
        with self.assertRaises(ReleaseException) as context:
            step.execute(proj, repo, "1.2.3")

        self.assertIn("Release commit was created", str(context.exception))
        self.assertIn("tag 'v1.2.3' could not be created", str(context.exception))
        self.assertIsInstance(context.exception.__cause__, git.GitCommandError)
        repo.index.commit.assert_called_once_with("Release v1.2.3")

    def test_reports_staged_changes_if_commit_fails(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        _set_config_paths(proj, repo)
        repo.index.commit.side_effect = git.GitCommandError("commit", 128)

        step = CommitAndTagStep()
        with self.assertRaises(ReleaseException) as context:
            step.execute(proj, repo, "1.2.3")

        self.assertIn("modified and staged", str(context.exception))
        self.assertIn("creating the release commit failed", str(context.exception))
        repo.create_tag.assert_not_called()

    def test_reports_staging_failure_before_commit(self) -> None:
        proj, repo = _create_mocks("1.2.3")
        _set_config_paths(proj, repo)
        repo.index.add.side_effect = git.GitCommandError("add", 128)

        step = CommitAndTagStep()
        with self.assertRaises(ReleaseException) as context:
            step.execute(proj, repo, "1.2.3")

        self.assertIn("modified, but staging them failed", str(context.exception))
        repo.index.commit.assert_not_called()
        repo.create_tag.assert_not_called()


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

    def test_reports_written_next_version_if_commit_fails(self) -> None:
        proj, repo = _create_mocks("0.0.1")
        _set_config_paths(proj, repo)
        repo.index.commit.side_effect = git.GitCommandError("commit", 128)

        step = SetNextVersionStep("0.2.0")
        with self.assertRaises(ReleaseException) as context:
            step.execute(proj, repo, "0.1.3")

        self.assertIn("Next version was written and staged", str(context.exception))
        self.assertIn("next-iteration commit failed", str(context.exception))
        proj.set_new_version.assert_called_once_with("0.2.0")

    def test_reports_written_next_version_if_staging_fails(self) -> None:
        proj, repo = _create_mocks("0.0.1")
        _set_config_paths(proj, repo)
        repo.index.add.side_effect = git.GitCommandError("add", 128)

        step = SetNextVersionStep("0.2.0")
        with self.assertRaises(ReleaseException) as context:
            step.execute(proj, repo, "0.1.3")

        self.assertIn("Next version was written", str(context.exception))
        self.assertIn("staging them failed", str(context.exception))
        proj.set_new_version.assert_called_once_with("0.2.0")
        repo.index.commit.assert_not_called()


class _NamedStep(Step):
    def __init__(self, name: str, error: Exception | None = None) -> None:
        self.phase_name = name
        self.__error = error

    def execute(self, proj: object, repo: object, new_version: str) -> None:
        del proj, repo, new_version
        if self.__error is not None:
            raise self.__error


def _create_mocks(version: str) -> tuple[MagicMock, MagicMock]:
    proj = MagicMock()
    repo = MagicMock()
    proj.version = version
    return (proj, repo)


def _set_config_paths(proj: MagicMock, repo: MagicMock) -> None:
    proj.version_files = [Path("/repo/CMakeLists.txt")]
    repo.working_dir = "/repo"
