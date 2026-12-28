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

import unittest

from release_tool._toml_editor import replace_project_version


class TestReplaceProjectVersionErrors(unittest.TestCase):
    def test_raises_if_project_table_is_missing(self) -> None:
        with self.assertRaises(ValueError) as context:
            replace_project_version('[tool.foo]\nversion = "1.2.3"\n', "4.5.6")

        self.assertIn("[project]' table", str(context.exception))

    def test_raises_if_supported_version_is_missing(self) -> None:
        with self.assertRaises(ValueError) as context:
            replace_project_version('[project]\nname = "TestProj"\n', "4.5.6")

        self.assertIn("supported '[project].version'", str(context.exception))
