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

from release_tool._python_module import find_version_assignment


class TestFindVersionAssignment(unittest.TestCase):
    def test_finds_value_and_source_offsets(self) -> None:
        content = '"""ü"""\n__version__ = "1.2.3"\n'

        assignment = find_version_assignment(content, "__version__")

        self.assertEqual(assignment.value, "1.2.3")
        self.assertEqual(content[assignment.start : assignment.end], "1.2.3")

    def test_finds_value_after_unicode_line_separator(self) -> None:
        content = '# \u2028\n__version__ = "1.2.3"\n'

        assignment = find_version_assignment(content, "__version__")

        self.assertEqual(assignment.value, "1.2.3")
        self.assertEqual(content[assignment.start : assignment.end], "1.2.3")

    def test_supports_parenthesized_literal(self) -> None:
        content = '__version__ = ("1.2.3")\n'

        assignment = find_version_assignment(content, "__version__")

        self.assertEqual(assignment.value, "1.2.3")
        self.assertEqual(content[assignment.start : assignment.end], "1.2.3")

    def test_raises_on_unsupported_string_literal_forms(self) -> None:
        literals = (
            'u"1.2.3"',
            'r"1.2.3"',
            '"""1.2.3"""',
            '"1.2.\\x33"',
            '"1." "2.3"',
            'b"1.2.3"',
        )

        for literal in literals:
            with (
                self.subTest(literal=literal),
                self.assertRaises(ValueError),
            ):
                find_version_assignment(f"__version__ = {literal}\n", "__version__")
