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

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from release_tool.pyproject import PythonProject

from .helpers import read_file as read_test_file
from .helpers import write_file as write_test_file

STATIC_PYPROJECT = (
    "[build-system]\n"
    'requires = ["setuptools"]\n\n'
    "[project]\n"
    'name = "TestProj"\n'
    'version = "{}"\n'
)

DYNAMIC_PYPROJECT = (
    "[project]\n"
    'name = "release-tool"\n'
    'dynamic = ["version"]\n\n'
    "[tool.setuptools.dynamic]\n"
    'version = {attr = "release_tool.version.__version__"}\n'
)

VERSION_FILE = '__version__ = "0.0.20.dev0"\n'


class _ProjectTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_dir, ignore_errors=True)
        self.proj_dir = Path(tmp_dir)

    def write_file(self, filename: str, content: str) -> None:
        write_test_file(self.proj_dir / filename, content)

    def read_file(self, filename: str) -> str:
        return read_test_file(self.proj_dir / filename)

    def create_static_project(self, content: str) -> PythonProject:
        self.write_file("pyproject.toml", content)
        return PythonProject(self.proj_dir)

    def create_dynamic_project(
        self,
        module_file: str,
        version_content: str = VERSION_FILE,
        proj_dir: Path | None = None,
    ) -> PythonProject:
        project_dir = proj_dir or self.proj_dir
        write_test_file(project_dir / "pyproject.toml", DYNAMIC_PYPROJECT)
        write_test_file(project_dir / module_file, version_content)
        return PythonProject(project_dir)

    def project_path(self, filename: str) -> Path:
        return self.proj_dir / filename


class TestPythonProject(_ProjectTestCase):  # pylint: disable=too-many-public-methods
    def test_parse_static_version_parses_values(self) -> None:
        proj = self.create_static_project(STATIC_PYPROJECT.format("1.23.456"))

        self.assertEqual(proj.name, "TestProj")
        self.assertEqual(proj.version, "1.23.456")

    def test_parse_static_version_handles_comments_and_sections(self) -> None:
        content = (
            "[tool.foo]\n"
            'version = "9.9.9"\n\n'
            "[project]\n"
            "# project metadata\n"
            "name = 'TestProj'\n"
            "version = '395.18.20'  # release version\n"
        )

        proj = self.create_static_project(content)

        self.assertEqual(proj.name, "TestProj")
        self.assertEqual(proj.version, "395.18.20")

    def test_parse_static_version_with_other_dynamic_fields(self) -> None:
        content = (
            '[project]\nname = "TestProj"\nversion = "1.2.3"\ndynamic = ["readme"]\n'
        )

        proj = self.create_static_project(content)

        self.assertEqual(proj.version, "1.2.3")

    def test_parse_raises_on_missing_project_table(self) -> None:
        with self.assertRaises(ValueError):
            self.create_static_project('[tool.foo]\nversion = "1.2.3"\n')

    def test_parse_raises_on_missing_name(self) -> None:
        with self.assertRaises(ValueError):
            self.create_static_project('[project]\nversion = "1.2.3"\n')

    def test_parse_raises_on_missing_version(self) -> None:
        with self.assertRaises(ValueError):
            self.create_static_project('[project]\nname = "TestProj"\n')

    def test_parse_raises_on_invalid_version_type(self) -> None:
        with self.assertRaises(ValueError):
            self.create_static_project('[project]\nname = "TestProj"\nversion = 123\n')

    def test_parse_raises_on_direct_and_dynamic_version(self) -> None:
        content = (
            '[project]\nname = "TestProj"\nversion = "1.2.3"\ndynamic = ["version"]\n'
        )

        with self.assertRaises(ValueError):
            self.create_static_project(content)

    def test_parse_raises_on_invalid_toml(self) -> None:
        with self.assertRaises(ValueError):
            self.create_static_project("[project\n")

    def test_parse_raises_on_dynamic_version_without_setuptools_config(self) -> None:
        content = '[project]\nname = "TestProj"\ndynamic = ["version"]\n'

        with self.assertRaises(ValueError):
            self.create_static_project(content)

    def test_parse_raises_on_dynamic_file_form(self) -> None:
        content = (
            "[project]\n"
            'name = "TestProj"\n'
            'dynamic = ["version"]\n\n'
            "[tool.setuptools.dynamic]\n"
            'version = {file = "VERSION"}\n'
        )

        with self.assertRaises(ValueError):
            self.create_static_project(content)

    def test_parse_raises_on_unsupported_backend(self) -> None:
        content = (
            "[project]\n"
            'name = "TestProj"\n'
            'dynamic = ["version"]\n\n'
            "[tool.hatch.version]\n"
            'path = "pkg/version.py"\n'
        )

        with self.assertRaises(ValueError):
            self.create_static_project(content)

    def test_parse_raises_on_invalid_dynamic_attribute(self) -> None:
        content = DYNAMIC_PYPROJECT.replace(
            "release_tool.version.__version__", "release_tool..version"
        )

        with self.assertRaises(ValueError):
            self.create_static_project(content)

    def test_parse_raises_on_path_traversal_attribute(self) -> None:
        content = DYNAMIC_PYPROJECT.replace(
            "release_tool.version.__version__", "../version.__version__"
        )

        with self.assertRaises(ValueError):
            self.create_static_project(content)

    def test_set_new_version_writes_static_data(self) -> None:
        content = STATIC_PYPROJECT.format("0.1.2")
        proj = self.create_static_project(content)

        proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "1.9.10")
        self.assertEqual(
            self.read_file("pyproject.toml"), STATIC_PYPROJECT.format("1.9.10")
        )

    def test_set_new_version_without_change_keeps_content(self) -> None:
        content = STATIC_PYPROJECT.format("0.1.2")
        proj = self.create_static_project(content)

        proj.set_new_version("0.1.2")

        self.assertEqual(proj.version, "0.1.2")
        self.assertEqual(self.read_file("pyproject.toml"), content)

    def test_set_new_version_keeps_formatting(self) -> None:
        content = (
            "[build-system]\n"
            'requires = ["setuptools"]\n\n'
            "[project]\n"
            'name = "TestProj"  # name\n'
            'version = "0.1.2"  # release\n'
            'dynamic = ["readme"]\n'
        )
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(proj.version, "4.8.2")
        self.assertEqual(
            self.read_file("pyproject.toml"), content.replace("0.1.2", "4.8.2")
        )

    def test_set_new_version_ignores_section_headers_in_multiline_strings(
        self,
    ) -> None:
        content = (
            "[project]\n"
            'name = "TestProj"\n'
            'description = """\n'
            "[not-a-table]\n"
            'version = "9.9.9"\n'
            '"""\n'
            'version = "1.2.3"\n'
        )
        expected = content.replace('version = "1.2.3"', 'version = "4.8.2"')
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(self.read_file("pyproject.toml"), expected)

    def test_set_new_version_ignores_project_header_in_multiline_string(self) -> None:
        content = (
            "[tool.foo]\n"
            'description = """\n'
            "[project]\n"
            'version = "9.9.9"\n'
            '"""\n\n'
            "[project]\n"
            'name = "TestProj"\n'
            'version = "1.2.3"\n'
        )
        expected = content.replace('version = "1.2.3"', 'version = "4.8.2"')
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(self.read_file("pyproject.toml"), expected)

    def test_set_new_version_only_updates_project_version(self) -> None:
        content = (
            "[tool.foo]\n"
            'version = "9.9.9"\n\n'
            "[project]\n"
            'name = "TestProj"\n'
            'version = "1.2.3"\n\n'
            "[tool.bar]\n"
            'version = "8.8.8"\n'
        )
        expected = content.replace(
            '[project]\nname = "TestProj"\nversion = "1.2.3"',
            '[project]\nname = "TestProj"\nversion = "4.5.6"',
        )
        proj = self.create_static_project(content)

        proj.set_new_version("4.5.6")

        self.assertEqual(self.read_file("pyproject.toml"), expected)

    def test_set_new_version_preserves_single_quotes(self) -> None:
        content = "[project]\nname = 'TestProj'\nversion = '1.2.3'\n"
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(
            self.read_file("pyproject.toml"), content.replace("1.2.3", "4.8.2")
        )

    def test_set_new_version_preserves_crlf(self) -> None:
        content = STATIC_PYPROJECT.format("1.2.3").replace("\n", "\r\n")
        expected = STATIC_PYPROJECT.format("4.8.2").replace("\n", "\r\n")
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(self.read_file("pyproject.toml"), expected)

    def test_set_new_version_handles_multiline_arrays_and_inline_tables(self) -> None:
        content = (
            "[project]\n"
            'name = "TestProj"\n'
            "authors = [\n"
            '    ["offa"],\n'
            "]\n"
            "options = [\n"
            '    {key = "value"},\n'
            "]\n"
            'version = "1.2.3"\n'
        )
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(proj.version, "4.8.2")
        self.assertEqual(
            self.read_file("pyproject.toml"), content.replace("1.2.3", "4.8.2")
        )

    def test_set_new_version_supports_dotted_project_keys(self) -> None:
        content = 'project.name = "TestProj"\nproject.version = "1.2.3"\n'
        proj = self.create_static_project(content)

        proj.set_new_version("4.8.2")

        self.assertEqual(proj.version, "4.8.2")
        self.assertEqual(
            self.read_file("pyproject.toml"), content.replace("1.2.3", "4.8.2")
        )

    def test_set_new_version_raises_without_write_on_invalid_version_format(
        self,
    ) -> None:
        content = STATIC_PYPROJECT.format("1.2.3")
        proj = self.create_static_project(content)

        for version in ("", "v1.2.3", "1.2 3", '1.2"3'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                proj.set_new_version(version)
            self.assertEqual(proj.version, "1.2.3")
            self.assertEqual(self.read_file("pyproject.toml"), content)

    def test_set_new_version_keeps_version_if_write_fails(self) -> None:
        content = STATIC_PYPROJECT.format("0.1.2")
        proj = self.create_static_project(content)

        with (
            patch(
                "release_tool.project.write_file",
                side_effect=OSError("write failed"),
            ),
            self.assertRaises(OSError),
        ):
            proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "0.1.2")
        self.assertEqual(self.read_file("pyproject.toml"), content)

    def test_version_files_static_version(self) -> None:
        proj = self.create_static_project(STATIC_PYPROJECT.format("0.1.2"))

        self.assertEqual(proj.version_files, [self.project_path("pyproject.toml")])

    def test_parse_dynamic_version_resolves_module_paths(self) -> None:
        module_files = (
            "release_tool/version.py",
            "release_tool/version/__init__.py",
            "src/release_tool/version.py",
            "src/release_tool/version/__init__.py",
        )
        for index, module_file in enumerate(module_files):
            with self.subTest(module_file=module_file):
                project_dir = self.proj_dir / f"case-{index}"
                proj = self.create_dynamic_project(module_file, proj_dir=project_dir)

                self.assertEqual(proj.name, "release-tool")
                self.assertEqual(proj.version, "0.0.20.dev0")
                self.assertEqual(
                    proj.version_files,
                    [project_dir / module_file],
                )

    def test_parse_dynamic_version_raises_if_module_missing(self) -> None:
        self.write_file("pyproject.toml", DYNAMIC_PYPROJECT)

        with self.assertRaises(ValueError):
            PythonProject(self.proj_dir)

    def test_parse_dynamic_version_raises_if_module_ambiguous(self) -> None:
        self.write_file("pyproject.toml", DYNAMIC_PYPROJECT)
        self.write_file("release_tool/version.py", VERSION_FILE)
        self.write_file("release_tool/version/__init__.py", VERSION_FILE)

        with self.assertRaises(ValueError):
            PythonProject(self.proj_dir)

    def test_parse_dynamic_version_raises_if_attribute_missing(self) -> None:
        with self.assertRaises(ValueError):
            self.create_dynamic_project(
                "release_tool/version.py",
                version_content='VERSION = "0.0.20.dev0"\n',
            )

    def test_parse_dynamic_version_raises_on_multiple_assignments(self) -> None:
        with self.assertRaises(ValueError):
            self.create_dynamic_project(
                "release_tool/version.py",
                version_content='__version__ = "1.0"\n__version__ = "2.0"\n',
            )

    def test_parse_dynamic_version_raises_on_computed_assignment(self) -> None:
        with self.assertRaises(ValueError):
            self.create_dynamic_project(
                "release_tool/version.py",
                version_content='__version__ = "1.0" + suffix\n',
            )

    def test_parse_dynamic_version_supports_type_annotation(self) -> None:
        proj = self.create_dynamic_project(
            "release_tool/version.py",
            version_content='__version__: str = "1.2.3"\n',
        )

        self.assertEqual(proj.version, "1.2.3")

    def test_parse_dynamic_version_supports_single_quotes(self) -> None:
        proj = self.create_dynamic_project(
            "release_tool/version.py",
            version_content="__version__ = '1.2.3'\n",
        )

        self.assertEqual(proj.version, "1.2.3")

    def test_parse_dynamic_version_ignores_docstring_assignment(self) -> None:
        proj = self.create_dynamic_project(
            "release_tool/version.py",
            version_content=(
                '"""Example:\n\n__version__ = "9.9.9"\n"""\n__version__ = "1.2.3"\n'
            ),
        )

        self.assertEqual(proj.version, "1.2.3")

    def test_parse_dynamic_version_raises_for_docstring_only_assignment(self) -> None:
        with self.assertRaises(ValueError):
            self.create_dynamic_project(
                "release_tool/version.py",
                version_content=('"""Example:\n\n__version__ = "1.2.3"\n"""\n'),
            )

    def test_set_new_version_updates_version_module(self) -> None:
        proj = self.create_dynamic_project("release_tool/version.py")

        proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "1.9.10")
        self.assertEqual(
            self.read_file("release_tool/version.py"),
            '__version__ = "1.9.10"\n',
        )
        self.assertEqual(self.read_file("pyproject.toml"), DYNAMIC_PYPROJECT)

    def test_set_new_version_ignores_docstring_assignment(self) -> None:
        version_content = (
            '"""Example:\n\n'
            '__version__ = "0.0.20.dev0"\n'
            '"""\n'
            '__version__ = "0.0.20.dev0"\n'
        )
        expected = (
            '"""Example:\n\n__version__ = "0.0.20.dev0"\n"""\n__version__ = "1.9.10"\n'
        )
        proj = self.create_dynamic_project(
            "release_tool/version.py", version_content=version_content
        )

        proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "1.9.10")
        self.assertEqual(self.read_file("release_tool/version.py"), expected)

    def test_set_new_version_preserves_single_quotes_in_version_module(self) -> None:
        version_content = "__version__ = '0.0.20.dev0'\n"
        proj = self.create_dynamic_project(
            "release_tool/version.py", version_content=version_content
        )

        proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "1.9.10")
        self.assertEqual(
            self.read_file("release_tool/version.py"),
            "__version__ = '1.9.10'\n",
        )

    def test_set_new_version_preserves_crlf_in_version_module(self) -> None:
        version_content = '__version__ = "0.0.20.dev0"\r\n'
        proj = self.create_dynamic_project(
            "release_tool/version.py", version_content=version_content
        )

        proj.set_new_version("1.9.10")

        self.assertEqual(
            self.read_file("release_tool/version.py"),
            '__version__ = "1.9.10"\r\n',
        )

    def test_set_new_version_keeps_version_module_formatting(self) -> None:
        version_content = (
            "# project version\n"
            '__version__: str = "0.0.20.dev0"  # current\n'
            'OTHER = "keep"\n'
        )
        proj = self.create_dynamic_project(
            "release_tool/version.py", version_content=version_content
        )

        proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "1.9.10")
        self.assertEqual(
            self.read_file("release_tool/version.py"),
            version_content.replace("0.0.20.dev0", "1.9.10"),
        )

    def test_set_new_version_raises_without_write_on_invalid_dynamic_version(
        self,
    ) -> None:
        proj = self.create_dynamic_project("release_tool/version.py")

        for version in ("", "1.0\\", "1.0\\n"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                proj.set_new_version(version)
            self.assertEqual(proj.version, "0.0.20.dev0")
            self.assertEqual(self.read_file("release_tool/version.py"), VERSION_FILE)

    def test_set_new_version_raises_without_write_if_attribute_removed(self) -> None:
        proj = self.create_dynamic_project("release_tool/version.py")
        changed_content = 'VERSION = "0.0.20.dev0"\n'
        self.write_file("release_tool/version.py", changed_content)

        with self.assertRaises(ValueError):
            proj.set_new_version("1.9.10")

        self.assertEqual(proj.version, "0.0.20.dev0")
        self.assertEqual(self.read_file("release_tool/version.py"), changed_content)
