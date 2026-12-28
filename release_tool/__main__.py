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

import argparse
import os
import sys
from argparse import Namespace

import git

from release_tool.release_cycle import (
    CommitAndTagStep,
    PreconditionStep,
    ReleaseCycle,
    SetNextVersionStep,
    Step,
    UpdateVersionStep,
)
from release_tool.release_exception import ReleaseException
from release_tool.version import __version__


def parse_args() -> Namespace:
    parser = argparse.ArgumentParser(
        prog="release-tool", description="Performs releases"
    )
    required = parser.add_argument_group("arguments")
    required.add_argument(
        "--release-version", "-r", type=str, required=True, help="Version to release"
    )
    parser.add_argument(
        "--version",
        "-v",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Shows the program version",
    )
    parser.add_argument("path", nargs="?", default=os.getcwd())
    parser.add_argument(
        "--message",
        "-m",
        type=str,
        help="Commit and Tag message (use '$v' for version)",
    )
    parser.add_argument("--next-version", "-n", type=str, help="Set next version")

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    new_version = args.release_version

    try:
        steps: list[Step] = [
            PreconditionStep(),
            UpdateVersionStep(),
            CommitAndTagStep(args.message),
        ]

        if args.next_version:
            steps.append(SetNextVersionStep(args.next_version))

        cycle = ReleaseCycle.from_path(args.path, steps)
        cycle.create_release(new_version)
    except (ReleaseException, git.GitError, ValueError, OSError) as ex:
        print(f"ERROR: {ex}")
        sys.exit(1)


if __name__ == "__main__":
    main()
