#  SPDX-FileCopyrightText: 2024-2026 Damon Lynch <damonlynch@gmail.com>
#  SPDX-License-Identifier: GPL-3.0-or-later

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, ClassVar

from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from rich.console import Console


class GettextError(Exception):
    """Raised when a GNU gettext utility invoked by the plug-in fails."""


class GettextBuildHook(BuildHookInterface):
    """
    Compile GNU gettext translation files from po-format into
    mo-format using the GNU gettext utility msgfmt, and optionally translate files
    using the GNU gettext utility intltool-merge.

    Cleans up any files that it creates, and any resulting directories, but
    only if the directories are empty.
    """

    PLUGIN_NAME = "gettext"

    GETTEXT_SWITCHES: ClassVar[dict[str, str]] = {
        ".xml": "-x",
        ".desktop": "-d",
    }

    # The verbosity at which the build asks to see progress, which is also the level
    # at which the gettext utilities are asked for their own
    PROGRESS_VERBOSITY: ClassVar[int] = 2

    # do_work() acts on these only for the sdist target, so a table that is not
    # configured for sdist enables them to no effect
    SDIST_ONLY_OPTIONS: ClassVar[tuple[str, ...]] = (
        "identify-left-out",
        "regenerate-template",
        "show-report",
    )

    _po_mo_pairs: list[tuple[Path, str]] | None = None
    _translated_file_pairs: list[tuple[Path, str]] | None = None

    def config_name(self) -> str:
        return f"[tool.hatch.build.hooks.{self.PLUGIN_NAME}]"

    @property
    def verbose(self) -> bool:
        """
        :return: whether the build is running at the verbosity at which this plug-in
         reports its own progress, which is also the verbosity at which the gettext
         utilities are asked for theirs and where that progress is passed on
        """

        return self.app.verbosity >= self.PROGRESS_VERBOSITY

    def intltool_update_command(self, *arguments: str) -> list[str]:
        """
        Assemble a command line for the GNU gettext utility intltool-update.

        :param arguments: the operation to run followed by its own options
        :return: the argv list, asking the utility for progress in a verbose build
        """

        progress = ["-x"] if self.verbose else []
        return ["intltool-update", *progress, *arguments]

    def pass_on_progress(self, process: subprocess.CompletedProcess[str]) -> None:
        """
        Show what a gettext utility reported while it worked.

        The utilities do not agree on the stream they use: intltool-update and
        intltool-merge write to standard output, while msgfmt puts both its statistics
        and its warnings on standard error. Both streams are passed on, except that a
        failed run reports its standard error through the error raised for it instead.

        This is shown at the same level at which intltool_update_command() asks that
        utility for progress, so one condition governs both.

        :param process: the completed run whose output to pass on
        """

        streams = [process.stdout, "" if process.returncode else process.stderr]
        for stream in streams:
            shown = (stream or "").strip()
            if shown:
                self.console_output(shown, level=self.PROGRESS_VERBOSITY, verbatim=True)

    @staticmethod
    def _failure_output(process: subprocess.CompletedProcess[str]) -> str:
        """
        The gettext utilities write their diagnostics to stderr, but some intltool
        messages only appear on stdout, so prefer stderr and fall back on stdout.

        :param process: the completed subprocess
        :return: whatever the utility reported
        """

        return (process.stderr or "").strip() or (process.stdout or "").strip()

    def _compile_po_to_mo(self, po_file: Path, mo_file: Path) -> None:
        """
        Compile po-file to mo-file using the GNU gettext utility msgfmt

        A verbose build asks for per-file statistics, which msgfmt writes to standard
        output in place of its usual silence, and that line is passed on.

        :param po_file: the full path to the po file
        :param mo_file: the full path to the mo file
        """

        statistics = ["--statistics"] if self.verbose else []
        cmd = ["msgfmt", *statistics, f"--output-file={mo_file}", str(po_file)]
        process = subprocess.run(cmd, check=False, text=True, capture_output=True)
        self.pass_on_progress(process)
        if process.returncode:
            message = f"Error while invoking msgfmt:\n{self._failure_output(process)}"
            raise GettextError(message)

    def _translate_file(
        self, po_dir: Path, in_file: Path, translated_file: Path
    ) -> None:
        """
        Translate a .desktop or .xml file using the GNU gettext utility intltool-merge

        The utility has no option to ask for more, only one to ask for less, so a
        verbose build passes on the line it already writes for every output file.

        :param po_dir: directory containing the po files
        :param in_file: the full path to the .desktop.in or .xml.in file
        :param translated_file: the full path to the output .desktop or .xml file
        """

        file_extension = in_file.suffixes[-2]
        switch = self.GETTEXT_SWITCHES[file_extension]
        cmd = [
            "intltool-merge",
            switch,
            str(po_dir),
            str(in_file),
            str(translated_file),
        ]
        process = subprocess.run(cmd, check=False, text=True, capture_output=True)
        self.pass_on_progress(process)
        if process.returncode:
            message = (
                f"Error while invoking intltool-merge:\n{self._failure_output(process)}"
            )
            raise GettextError(message)

    def _clean_files(self, relative_file_paths: list[str]) -> None:
        project_root: Path = Path(self.root)
        for p in relative_file_paths:
            full_path = project_root / p
            if full_path.exists():
                self.console_output(
                    f"Removing {full_path}", level=2, style=self._style_level_debug
                )
                full_path.unlink()

    def _has_only_subdirectories(self, path: Path) -> bool:
        """
        Checks if a directory has only subdirectories and no files.

        :param path: the full path to the directory to check
        :return: True if the directory has only subdirectories and no files
        """

        for entry in path.iterdir():
            if entry.is_file():
                return False
            # Recursively check subdirectories
            if entry.is_dir() and not self._has_only_subdirectories(entry):
                return False
        return True

    def _clean_directory_tree_only_if_has_empty_subdirectories(
        self, folder: Path
    ) -> None:
        """
        Removes a directory tree only if it contains no files and any of its
        subdirectories in its tree likewise contain no files

        :param folder: full path of the directory
        """

        if folder.is_dir() and self._has_only_subdirectories(folder):
            self.console_output(
                f"Removing {folder}", level=2, style=self._style_level_debug
            )
            shutil.rmtree(folder)

    def clean(self, versions: list[str]) -> None:  # noqa: ARG002
        """
        Remove all files created by this plug-in, if they exist.

        Remove all their directories only they contain no other files,
        with the same being true of their subdirectories.

        :param versions: see Hatch documentation for details
        """

        self.setup_console()
        self.console_output(
            "Cleaning gettext translations", level=1, style=self._style_level_waiting
        )

        self.load_gettextbuild_config()

        if self._locale_dir.is_dir():
            self._clean_files(self.mo_files_to_build)

        if self._gtb_files:
            self._clean_files(self.translate_files_to_build)

        self._clean_directory_tree_only_if_has_empty_subdirectories(self._locale_dir)

        project_root = Path(self.root)
        for translated_file in self.translate_files_to_build:
            folders = (project_root / p for p in Path(translated_file).parents)
            translated_subfolders = filter(lambda p: p != project_root, folders)
            for folder in translated_subfolders:
                self._clean_directory_tree_only_if_has_empty_subdirectories(folder)
        self.console_output(
            "Finished cleaning gettext translations",
            level=1,
            style=self._style_level_success,
        )

    def load_gettextbuild_config(self) -> None:
        """
        Load the gettextbuild config from pyproject.toml using hatch's interface
        and assign the values to private class variables.
        """

        self._i18n_name: str = self.config.get("i18n-name") or self.metadata.name
        self._identify_left_out: bool = self.config.get("identify-left-out", False)
        self._regenerate_template: bool = self.config.get("regenerate-template", False)
        self._show_report: bool = self.config.get("show-report", False)

        project_root = Path(self.root)

        self._po_dir = project_root / (self.config.get("po-directory", "po"))
        if not self._po_dir.is_dir():
            message = (
                f'Configure "po-directory" in "{self.config_name()}" in pyproject.toml '
                'to the project\'s po directory [default: "po"], and ensure the '
                "directory exists."
            )
            raise ValueError(message)

        locale_directory = self.config.get("locale-directory")
        if not locale_directory:
            message = (
                f'Configure "locale-directory" in "{self.config_name()}" in '
                "pyproject.toml to the directory in which compiled mo files will be "
                "written to."
            )
            raise ValueError(message)

        self._locale_dir = project_root / locale_directory
        if self._locale_dir == project_root:
            message = (
                "The locale directory must be different from the project's root "
                "directory."
            )
            raise ValueError(message)
        if self._po_dir == self._locale_dir:
            message = "The locale directory must be different from the po directory."
            raise ValueError(message)

        self._gtb_files = self.config.get("files")
        self.validate_sdist_only_options()

    def sdist_hook_config(self) -> dict[str, Any] | None:
        """
        The hook configuration table an sdist build of the project would use.

        Hatchling picks a hook's table by replacing rather than merging, so a
        per-target table hides the global one completely.

        :return: that table, or None if the plug-in is not configured for sdist
        :raises AttributeError: if the build configuration cannot be traversed
        """

        build: dict[str, Any] = self.metadata.hatch.build_config
        for target_table in (build.get("targets", {}).get("sdist", {}), build):
            config = target_table.get("hooks", {}).get(self.PLUGIN_NAME)
            if isinstance(config, dict):
                return config

        return None

    def validate_sdist_only_options(self) -> None:
        """
        Report a configuration that can never take effect.

        The intltool-update options are acted on only while building a source
        distribution, and Hatchling instantiates a build hook only for the targets
        whose tables name it. An sdist-only option in a table that no sdist build
        uses therefore has nothing to act on, and this check names it.

        Metadata that exposes no build configuration is left alone, so an
        unexpected layout cannot fail a build that works.

        :raises ValueError: if an sdist-only option is enabled with no sdist build
        """

        if self.target_name == "sdist":
            return

        enabled = [
            option for option in self.SDIST_ONLY_OPTIONS if self.config.get(option)
        ]
        if not enabled:
            return

        try:
            sdist_config = self.sdist_hook_config() or {}
        except AttributeError:
            return

        inert = [option for option in enabled if not sdist_config.get(option)]
        if not inert:
            return

        rendered = ", ".join(f'"{option}"' for option in inert)
        plural = "option" if len(inert) == 1 else "options"
        message = (
            f"The {plural} {rendered} cannot take effect: this plug-in acts on them "
            f"only while building a source distribution, and it is configured for the "
            f'"{self.target_name}" build but not for the sdist target. Name '
            '"gettext" in "[tool.hatch.build.hooks]" for it to apply to every '
            'target, or add a "gettext" table under '
            f'"[tool.hatch.build.targets.sdist.hooks]" listing {rendered}. A '
            "per-target table replaces the global one rather than adding to it."
        )
        raise ValueError(message)

    def po_mo_pairs(self) -> list[tuple[Path, str]]:
        """
        :return: a list of tuples containing po files, and their corresponding mo
         filenames that the build will create.

         Each po file will be a full Path, but the mo files' path will be a string
         whose path is relative to the project root.

         If a LINGUAS file is found in the po directory or as an environment variable,
         only specified po files will be included.
        """

        if self._po_mo_pairs is not None:
            return self._po_mo_pairs

        filter_languages: list[str] = []
        linguas_file = self._po_dir / "LINGUAS"
        if linguas_file.is_file():
            with open(linguas_file) as f:
                filter_languages = f.read().split()
        if "LINGUAS" in os.environ:
            filter_languages = os.environ["LINGUAS"].split()

        po_files = self._po_dir.glob("*.po")
        if filter_languages:
            po_files = (p for p in po_files if p.stem in filter_languages)

        po_files = list(po_files)
        po_files.sort()

        pairs = [
            (
                Path(po_file),
                str(
                    Path(self.config["locale-directory"])
                    / po_file.stem
                    / "LC_MESSAGES"
                    / f"{self._i18n_name}.mo"
                ),
            )
            for po_file in po_files
        ]
        self._po_mo_pairs = pairs
        return pairs

    def translate_file_pairs(self) -> list[tuple[Path, str]]:
        """
        :return: a list of tuples containing .in files, and their corresponding
         files to be translated by intltool-merge that the build will create.

         Each .in file will be a full Path, but the translated files' path will be a
         string whose path is relative to the project root.
        """

        if self._translated_file_pairs is not None:
            return self._translated_file_pairs

        pairs: list[tuple[Path, str]] = []
        if self._gtb_files is not None:
            project_root: Path = Path(self.root)
            for folder, files in self._gtb_files.items():
                for in_file in files:
                    translated_file = Path(folder) / Path(in_file).stem
                    pairs.append((project_root / in_file, str(translated_file)))

        self._translated_file_pairs = pairs
        return pairs

    @property
    def mo_files_to_build(self) -> list[str]:
        """
        :return: a list of mo filenames with relative paths that the build will create
        """

        return [pair[1] for pair in self.po_mo_pairs()]

    @property
    def translate_files_to_build(self) -> list[str]:
        """
        :return: a list of files translated by intltool-merge that the build will create

         Each file's path will be a string whose path is relative to the project root.
        """

        return [pair[1] for pair in self.translate_file_pairs()]

    def compile_mo_files(self) -> None:
        """
        Compile .po files into .mo files using msgfmt
        """

        project_root: Path = Path(self.root)

        for po_file, m in self.po_mo_pairs():
            self.console_output(f'Compiling "{po_file.name}"', level=2)
            mo_file = project_root / m
            mo_file.parent.mkdir(parents=True, exist_ok=True)
            self._compile_po_to_mo(po_file, mo_file)

    def translate_files(self) -> None:
        """
        Translate .desktop and .xml files using intltool-merge
        """

        project_root: Path = Path(self.root)
        for in_file, to_translate in self.translate_file_pairs():
            path_to_translate = project_root / to_translate
            path_to_translate.parent.mkdir(parents=True, exist_ok=True)
            self.console_output(f'Translating "{path_to_translate.stem}"', level=2)
            self._translate_file(self._po_dir, in_file, path_to_translate)

    def identify_left_out(self) -> None:
        """
        Search for translation sources that POTFILES.in omits, and for the entries it
        lists whose file has gone, using the GNU gettext utility intltool-update.

        The utility reports what it finds by writing a missing file and a notexist file
        into the po directory, and exits with status 0 whether or not it found anything,
        so those files are the only dependable signal. Both are removed before the
        utility runs, which is what lets their presence afterwards mean that this run
        found something. If the utility fails instead, the contents are put back, so the
        po directory is left as it was found.

        :raises GettextError: if intltool-update fails, or names files to correct
        """

        reports = (self._po_dir / "missing", self._po_dir / "notexist")
        previous = [
            report.read_bytes() if report.is_file() else None for report in reports
        ]
        for report in reports:
            report.unlink(missing_ok=True)

        cmd = self.intltool_update_command("-m")
        process = subprocess.run(
            cmd, check=False, text=True, capture_output=True, cwd=self._po_dir
        )
        self.pass_on_progress(process)
        if process.returncode:
            for report, contents in zip(reports, previous, strict=True):
                if contents is None:
                    report.unlink(missing_ok=True)
                else:
                    report.write_bytes(contents)
            message = (
                "Error while invoking intltool-update, and the po directory was left "
                f"as found:\n{self._failure_output(process)}"
            )
            raise GettextError(message)

        corrections = {
            "missing": "POTFILES.in does not list these files, which contain "
            "translatable strings, so add them:",
            "notexist": "POTFILES.in lists these files, which no longer exist, so "
            "remove them:",
        }
        findings: list[str] = []
        for report in reports:
            if not report.is_file():
                continue
            entries = [
                line.strip()
                for line in report.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            if not entries:
                continue
            # Paths stay flush left, without indentation, so a block can be copied
            # straight into a shell command or appended to POTFILES.in
            listed = "\n".join(entries)
            findings.append(f"{corrections[report.stem]}\n{listed}\nReport: {report}")

        if findings:
            message = "The translation template is out of date.\n\n" + "\n\n".join(
                findings
            )
            raise GettextError(message)

        self.console_output(
            "POTFILES.in lists every translatable file",
            level=2,
            style=self._style_level_debug,
        )

    def regenerate_template(self) -> None:
        """
        Regenerate the .pot template using the GNU gettext utility intltool-update.

        intltool-update deletes the template before it invokes xgettext, so the
        previous contents are restored whenever the utility reports a failure and
        the po directory is left as found. Those contents are held in memory
        rather than in a backup file, because intltool-update and msgfmt collect
        the templates they find in the po directory.

        :raises GettextError: if intltool-update reports a failure
        """

        cmd = self.intltool_update_command("-p", "-g", self._i18n_name)
        self.console_output(
            "Regenerating .pot template", level=2, style=self._style_level_debug
        )
        template = self._po_dir / f"{self._i18n_name}.pot"
        previous = template.read_bytes() if template.is_file() else None
        process = subprocess.run(
            cmd, check=False, text=True, capture_output=True, cwd=self._po_dir
        )
        self.pass_on_progress(process)
        if process.returncode:
            if previous is None:
                template.unlink(missing_ok=True)
            else:
                template.write_bytes(previous)
            message = (
                "Error while invoking intltool-update, and the po directory was left "
                f"as found:\n{self._failure_output(process)}"
            )
            raise GettextError(message)

    def show_report(self) -> None:
        """
        Display a status report for all translations using the GNU gettext utility
        intltool-update.

        The report is the whole point of the call, so it is left on the build's own
        standard output: capturing it and printing it through the console would
        reformat it, and gating it on verbosity would hide it. Nothing is captured, so
        the utility's own progress needs passing on here either. Only the exit status
        is examined.

        :raises GettextError: if intltool-update reports a failure
        """

        cmd = self.intltool_update_command("-r", "-g", self._i18n_name)
        self.console_output("Generating report", level=2, style=self._style_level_debug)
        process = subprocess.run(cmd, check=False, cwd=self._po_dir)
        if process.returncode:
            message = (
                "Error while invoking intltool-update, which reported exit status "
                f"{process.returncode} and wrote its diagnostics above"
            )
            raise GettextError(message)

    def do_work(self, build_data: dict[str, Any]) -> None:
        """
        Do the configured gettext work for the target being built.

        The left-out check runs before the template is regenerated, and that order is
        deliberate. The template is assembled from POTFILES.in, so regenerating it from
        a list that disagrees with the tree produces an incomplete template, and an
        incomplete template looks current to whoever translates against it. The build
        stops instead and leaves the existing template alone until the list is fixed.

        :param build_data: see Hatch documentation for details
        """

        self.load_gettextbuild_config()

        if self.target_name == "sdist":
            if self._identify_left_out:
                self.identify_left_out()
            if self._regenerate_template:
                self.regenerate_template()
            if self._show_report:
                self.show_report()

        build_data["artifacts"].extend(self.mo_files_to_build)
        self.compile_mo_files()

        if self._gtb_files:
            build_data["artifacts"].extend(self.translate_files_to_build)
            self.translate_files()

    def setup_console(self) -> None:
        self.console = Console(force_terminal=True, force_interactive=False)

        # Match default Hatch color config:
        self._style_level_success = "bold cyan"
        self._style_level_error = "bold red"
        self._style_level_warning = "bold yellow"
        self._style_level_waiting = "bold magenta"
        self._style_level_info = "bold"
        self._style_level_debug = "bold"

    def console_output(
        self, message: str, level: int = 0, style: str = "", *, verbatim: bool = False
    ) -> None:
        """
        :param message: the text to show
        :param level: the verbosity at which the build asks to see it
        :param style: the console style to apply
        :param verbatim: report text from a gettext utility exactly as it was written
        """

        if self.app.verbosity < level:
            return

        if verbatim:
            # The console interprets markup, highlights punctuation and wraps lines,
            # all of which would change what the utility actually said
            self.console.print(
                message, style=style, markup=False, highlight=False, soft_wrap=True
            )
            return

        self.console.print(message, style=style)

    def initialize(
        self,
        version: str,  # noqa: ARG002
        build_data: dict[str, Any],
    ) -> None:
        if self.target_name not in ["wheel", "sdist"]:
            return

        if (
            skip_platforms := self.config.get("skip-platforms", [])
        ) and sys.platform in skip_platforms:
            return

        self.setup_console()
        self.console_output(
            "Building gettext translations", level=1, style=self._style_level_waiting
        )
        self.do_work(build_data)
        self.console_output(
            "Finished building gettext translations",
            level=1,
            style=self._style_level_success,
        )
