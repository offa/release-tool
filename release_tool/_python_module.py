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

import ast
import tokenize
from typing import NamedTuple

import asttokens


class VersionAssignment(NamedTuple):
    value: str
    start: int
    end: int


def find_version_assignment(content: str, attribute: str) -> VersionAssignment:
    try:
        tokens = asttokens.ASTTokens(content, parse=True)
    except (SyntaxError, ValueError, tokenize.TokenError) as ex:
        raise ValueError(f"Invalid Python version module: {ex}") from ex

    module = tokens.tree
    if not isinstance(module, ast.Module):
        raise ValueError(  # noqa: TRY004
            "Invalid Python version module: no syntax tree"
        )

    values = _module_level_assignment_values(module, attribute)
    if not values:
        raise ValueError(f"No module-level assignment for '{attribute}' found")
    if len(values) > 1:
        raise ValueError(f"Multiple module-level assignments for '{attribute}' found")

    value_node = values[0]
    if not isinstance(value_node, ast.Constant) or not isinstance(
        value_node.value, str
    ):
        raise ValueError(  # noqa: TRY004
            f"Unsupported version assignment for '{attribute}'; "
            "expected a string literal"
        )

    try:
        start, end = tokens.get_text_range(value_node)
    except (ValueError, IndexError, KeyError) as ex:
        raise ValueError("Unable to locate version assignment") from ex

    literal = content[start:end]
    if (
        len(literal) < 2
        or literal[0] not in ("'", '"')
        or literal[-1] != literal[0]
        or literal[1:-1] != value_node.value
    ):
        raise ValueError(
            f"Unsupported version assignment for '{attribute}'; "
            "expected a single-line string literal"
        )
    return VersionAssignment(value_node.value, start + 1, end - 1)


def _is_named_target(target: ast.expr, attribute: str) -> bool:
    return isinstance(target, ast.Name) and target.id == attribute


def _is_str_annotation(annotation: ast.expr) -> bool:
    return isinstance(annotation, ast.Name) and annotation.id == "str"


def _module_level_assignment_values(
    module: ast.Module, attribute: str
) -> list[ast.expr]:
    values: list[ast.expr] = []
    for statement in module.body:
        if isinstance(statement, ast.Assign):
            if len(statement.targets) == 1 and _is_named_target(
                statement.targets[0], attribute
            ):
                values.append(statement.value)
        elif (
            isinstance(statement, ast.AnnAssign)
            and _is_named_target(statement.target, attribute)
            and statement.value is not None
            and _is_str_annotation(statement.annotation)
        ):
            values.append(statement.value)
    return values
