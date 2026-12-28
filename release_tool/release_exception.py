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


class ReleaseException(Exception):
    pass


class ReleaseStepException(ReleaseException):
    """Report a failed release phase and the phases already completed."""

    def __init__(
        self, failed_phase: str, completed_phases: tuple[str, ...], cause: Exception
    ) -> None:
        self.failed_phase = failed_phase
        self.completed_phases = completed_phases
        completed = ", ".join(completed_phases) if completed_phases else "none"
        cause_text = str(cause).rstrip(".") or type(cause).__name__
        super().__init__(
            f"Release failed during phase '{failed_phase}' "
            f"(completed phases: {completed}): {cause_text}. "
            "No automatic rollback was attempted."
        )
