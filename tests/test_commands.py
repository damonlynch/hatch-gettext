#  SPDX-FileCopyrightText: 2024-2026 Damon Lynch <damonlynch@gmail.com>
#  SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path

import pytest

from hatch_gettext.plugin import GettextBuildHook, GettextError


def configured(
    make_hook, root: Path, verbosity: int = 0, **config: object
) -> GettextBuildHook:
    """A hook with its configuration loaded, ready for command-level tests."""

    hook = make_hook(
        {"locale-directory": "locale", **config}, root=root, verbosity=verbosity
    )
    hook.load_gettextbuild_config()
    return hook


def test_msgfmt_is_invoked_with_an_argv_list(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    po_file = project / "po" / "es.po"
    mo_file = project / "locale" / "es" / "LC_MESSAGES" / "myapp.mo"
    hook._compile_po_to_mo(po_file, mo_file)

    assert fake_run.cmd == ["msgfmt", f"--output-file={mo_file}", str(po_file)]


def test_msgfmt_options(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    hook._compile_po_to_mo(project / "po" / "es.po", project / "es.mo")

    assert fake_run.kwargs["check"] is False
    assert fake_run.kwargs["capture_output"] is True
    assert fake_run.kwargs["text"] is True


@pytest.mark.parametrize(
    ("in_file", "switch"),
    [("myapp.desktop.in", "-d"), ("myapp.xml.in", "-x")],
)
def test_intltool_merge_uses_the_switch_for_the_file_type(
    make_hook, project, fake_run, in_file: str, switch: str
) -> None:
    hook = configured(make_hook, project)
    hook._translate_file(
        project / "po", project / "data" / in_file, project / "data" / "myapp"
    )

    assert fake_run.cmd == [
        "intltool-merge",
        switch,
        str(project / "po"),
        str(project / "data" / in_file),
        str(project / "data" / "myapp"),
    ]


def test_unknown_translatable_file_type_is_rejected(
    make_hook, project, fake_run
) -> None:
    hook = configured(make_hook, project)
    with pytest.raises(KeyError, match=r"\.bad"):
        hook._translate_file(
            project / "po",
            project / "data" / "myapp.bad.in",
            project / "data" / "myapp",
        )
    assert fake_run.calls == []


def test_paths_containing_a_space_stay_whole(
    make_hook, spaced_project, fake_run
) -> None:
    root = spaced_project
    assert " " in str(root)
    hook = configured(make_hook, root)
    po_file = root / "po" / "es.po"
    mo_file = root / "locale" / "es" / "LC_MESSAGES" / "my app.mo"
    hook._compile_po_to_mo(po_file, mo_file)

    cmd = fake_run.cmd
    assert isinstance(cmd, list)
    assert cmd[1:] == [f"--output-file={mo_file}", str(po_file)]


def test_intltool_merge_paths_with_a_space_stay_whole(
    make_hook, spaced_project, fake_run
) -> None:
    root = spaced_project
    hook = configured(make_hook, root)
    in_file = root / "data" / "my app.desktop.in"
    out_file = root / "data" / "my app.desktop"
    hook._translate_file(root / "po", in_file, out_file)

    assert fake_run.cmd[-3:] == [str(root / "po"), str(in_file), str(out_file)]


def test_a_failing_utility_raises_with_its_diagnostics(
    make_hook, project, fake_run
) -> None:
    hook = configured(make_hook, project)
    fake_run.fail(stderr="msgfmt: cannot open input file")

    with pytest.raises(GettextError, match="Error while invoking msgfmt") as exc_info:
        hook._compile_po_to_mo(project / "missing.po", project / "es.mo")

    assert "cannot open input file" in str(exc_info.value)


def test_stderr_is_preferred_over_stdout(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    fake_run.fail(stdout="noise", stderr="the real problem")

    with pytest.raises(GettextError, match="the real problem") as exc_info:
        hook._compile_po_to_mo(project / "es.po", project / "es.mo")

    assert "noise" not in str(exc_info.value)


def test_stdout_is_used_when_stderr_is_empty(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    fake_run.fail(stdout="intltool complained here", stderr="   ")

    with pytest.raises(GettextError, match="intltool complained here"):
        hook._translate_file(
            project / "po", project / "data" / "myapp.desktop.in", project / "x.desktop"
        )


def test_intltool_merge_failure_names_the_utility(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    fake_run.fail(stderr="bad xml")

    with pytest.raises(GettextError, match="Error while invoking intltool-merge"):
        hook._translate_file(
            project / "po", project / "data" / "myapp.xml.in", project / "x.xml"
        )


def test_identify_left_out_command(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    hook.identify_left_out()

    assert fake_run.cmd == ["intltool-update", "-m"]
    assert fake_run.kwargs["cwd"] == project / "po"
    assert fake_run.kwargs["capture_output"] is True
    assert fake_run.kwargs["check"] is False


def test_the_previous_reports_are_cleared_before_the_utility_runs(
    make_hook, project, fake_run
) -> None:
    # intltool-update exits 0 when it finds nothing and deletes nothing, so the
    # plug-in has to clear the reports for their presence to mean anything
    po = project / "po"
    (po / "missing").write_text("raphodo/old.py\n", encoding="utf-8")
    (po / "notexist").write_text("raphodo/gone.py\n", encoding="utf-8")
    hook = configured(make_hook, project)
    present: list[tuple[bool, bool]] = []
    fake_run.on_call = lambda: present.append(
        ((po / "missing").exists(), (po / "notexist").exists())
    )

    hook.identify_left_out()

    assert present == [(False, False)]
    assert not (po / "missing").exists()
    assert not (po / "notexist").exists()


def test_left_out_files_are_reported_from_the_missing_file(
    make_hook, project, fake_run
) -> None:
    po = project / "po"
    hook = configured(make_hook, project)
    # The utility writes the report and exits 0, printing nothing the plug-in needs
    fake_run.on_call = lambda: (po / "missing").write_text(
        "raphodo/namegeneration/config.py\n", encoding="utf-8"
    )

    with pytest.raises(GettextError, match="out of date") as exc_info:
        hook.identify_left_out()

    reported = str(exc_info.value)
    assert "raphodo/namegeneration/config.py" in reported
    assert "does not list these files" in reported
    assert str(po / "missing") in reported


def test_absent_files_are_reported_from_the_notexist_file(
    make_hook, project, fake_run
) -> None:
    po = project / "po"
    hook = configured(make_hook, project)
    fake_run.on_call = lambda: (po / "notexist").write_text(
        "raphodo/devices.py\n", encoding="utf-8"
    )

    with pytest.raises(GettextError, match="out of date") as exc_info:
        hook.identify_left_out()

    reported = str(exc_info.value)
    assert "raphodo/devices.py" in reported
    assert "no longer exist" in reported
    assert str(po / "notexist") in reported


def test_both_reports_are_named_in_one_failure(make_hook, project, fake_run) -> None:
    po = project / "po"
    hook = configured(make_hook, project)

    def write_both() -> None:
        (po / "missing").write_text(
            "raphodo/ui/capturetimesource.py\n", encoding="utf-8"
        )
        (po / "notexist").write_text(
            "raphodo/generatenameconfig.py\n", encoding="utf-8"
        )

    fake_run.on_call = write_both

    with pytest.raises(GettextError) as exc_info:
        hook.identify_left_out()

    reported = str(exc_info.value)
    assert "capturetimesource.py" in reported
    assert "generatenameconfig.py" in reported
    assert reported.count("Report: ") == 2


def test_reported_paths_start_at_the_left_margin(make_hook, project, fake_run) -> None:
    # The blocks are meant to be pasted into a command or appended to POTFILES.in, so
    # nothing may precede a path on its line
    po = project / "po"
    hook = configured(make_hook, project)

    def write_reports() -> None:
        (po / "missing").write_text("raphodo/new.py\n", encoding="utf-8")
        (po / "notexist").write_text("raphodo/gone.py\n", encoding="utf-8")

    fake_run.on_call = write_reports

    with pytest.raises(GettextError) as exc_info:
        hook.identify_left_out()

    paths = [line for line in str(exc_info.value).splitlines() if line.endswith(".py")]
    assert paths == ["raphodo/new.py", "raphodo/gone.py"]


def test_unrelated_tool_output_alone_does_not_stop_the_build(
    make_hook, project, fake_run
) -> None:
    # The old check treated any output as a finding, so a warning about an unrelated
    # deprecated file aborted the build as though strings were missing
    hook = configured(make_hook, project)
    fake_run.stdout = "The usage of POTFILES.ignore is deprecated."
    hook.identify_left_out()

    assert len(fake_run.calls) == 1


def test_empty_reports_do_not_stop_the_build(make_hook, project, fake_run) -> None:
    po = project / "po"
    hook = configured(make_hook, project)
    fake_run.on_call = lambda: (po / "missing").write_text("\n", encoding="utf-8")
    hook.identify_left_out()


def test_a_failing_intltool_update_keeps_the_previous_reports(
    make_hook, project, fake_run
) -> None:
    po = project / "po"
    (po / "missing").write_text("raphodo/old.py\n", encoding="utf-8")
    hook = configured(make_hook, project)
    fake_run.fail(stderr="intltool-update: there's no POTFILES.in!")

    with pytest.raises(
        GettextError, match="Error while invoking intltool-update"
    ) as exc_info:
        hook.identify_left_out()

    assert "no POTFILES.in" in str(exc_info.value)
    assert (po / "missing").read_text(encoding="utf-8") == "raphodo/old.py\n"


def test_a_failing_intltool_update_removes_a_report_it_wrote(
    make_hook, project, fake_run
) -> None:
    po = project / "po"
    hook = configured(make_hook, project)
    fake_run.fail(stderr="intltool-update died")
    fake_run.on_call = lambda: (po / "notexist").write_text(
        "raphodo/gone.py\n", encoding="utf-8"
    )

    with pytest.raises(GettextError, match="Error while invoking intltool-update"):
        hook.identify_left_out()

    assert not (po / "notexist").exists()


@pytest.mark.parametrize(
    ("method", "flag"), [("regenerate_template", "-p"), ("show_report", "-r")]
)
def test_intltool_update_invocations(
    make_hook, project, fake_run, method: str, flag: str
) -> None:
    hook = configured(make_hook, project, **{"i18n-name": "photo-tool"})
    getattr(hook, method)()

    assert fake_run.cmd == ["intltool-update", flag, "-g", "photo-tool"]
    assert fake_run.kwargs["check"] is False
    assert fake_run.kwargs["cwd"] == project / "po"


@pytest.mark.parametrize("method", ["regenerate_template", "show_report"])
def test_a_failing_intltool_update_names_the_utility(
    make_hook, project, fake_run, method: str
) -> None:
    # Both report GettextError like the other utilities rather than surfacing a
    # CalledProcessError traceback that never says which program failed
    hook = configured(make_hook, project)
    fake_run.fail(stderr="intltool-update: no such file")

    with pytest.raises(GettextError, match="Error while invoking intltool-update"):
        getattr(hook, method)()


def test_regeneration_captures_the_tool_output(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    hook.regenerate_template()

    assert fake_run.kwargs["capture_output"] is True


def test_show_report_leaves_its_output_on_the_build(
    make_hook, project, fake_run
) -> None:
    # The report is the deliverable, so it must not be swallowed by a capture
    hook = configured(make_hook, project)
    hook.show_report()

    assert "capture_output" not in fake_run.kwargs


def test_a_failed_regeneration_keeps_the_previous_template(
    make_hook, project, fake_run
) -> None:
    template = project / "po" / "myapp.pot"
    template.write_bytes(b"ORIGINAL\n")
    hook = configured(make_hook, project)
    fake_run.fail(stderr="xgettext: error while opening ../raphodo/devices.py")
    # intltool-update deletes the template before it runs xgettext
    fake_run.on_call = lambda: template.unlink()

    with pytest.raises(GettextError, match="left as found"):
        hook.regenerate_template()

    assert template.read_bytes() == b"ORIGINAL\n"


def test_a_failed_regeneration_removes_a_template_it_created(
    make_hook, project, fake_run
) -> None:
    template = project / "po" / "myapp.pot"
    hook = configured(make_hook, project)
    fake_run.fail(stderr="xgettext failed")
    fake_run.on_call = lambda: template.write_bytes(b"TRUNCATED\n")

    with pytest.raises(GettextError, match="left as found"):
        hook.regenerate_template()

    # The project had no template to lose, so the tree is left as it was found
    assert not template.exists()


def test_a_successful_regeneration_keeps_the_new_template(
    make_hook, project, fake_run
) -> None:
    template = project / "po" / "myapp.pot"
    template.write_bytes(b"OLD\n")
    hook = configured(make_hook, project)
    fake_run.on_call = lambda: template.write_bytes(b"NEW\n")

    hook.regenerate_template()

    assert template.read_bytes() == b"NEW\n"


INTLTOOL_UPDATE_CALLS = [
    ("identify_left_out", ["-m"]),
    ("regenerate_template", ["-p", "-g", "myapp"]),
    ("show_report", ["-r", "-g", "myapp"]),
]


@pytest.mark.parametrize(("method", "arguments"), INTLTOOL_UPDATE_CALLS)
def test_a_verbose_build_asks_intltool_update_for_progress(
    make_hook, project, fake_run, method: str, arguments: list[str]
) -> None:
    hook = configured(make_hook, project, verbosity=2)
    getattr(hook, method)()

    assert fake_run.cmd == ["intltool-update", "-x", *arguments]


@pytest.mark.parametrize(("method", "arguments"), INTLTOOL_UPDATE_CALLS)
def test_a_quiet_build_leaves_intltool_update_quiet(
    make_hook, project, fake_run, method: str, arguments: list[str]
) -> None:
    hook = configured(make_hook, project)
    getattr(hook, method)()

    assert fake_run.cmd == ["intltool-update", *arguments]


def test_a_verbose_build_passes_on_the_utility_progress(
    make_hook, project, fake_run, capsys
) -> None:
    hook = configured(make_hook, project, verbosity=2)
    fake_run.stdout = "Building myapp.pot...\nWrote myapp.pot\n"

    hook.regenerate_template()

    printed = capsys.readouterr().out
    assert "Building myapp.pot..." in printed
    assert "Wrote myapp.pot" in printed


def test_a_quiet_build_echoes_no_progress_captured_from_the_tool(
    make_hook, project, fake_run, capsys
) -> None:
    # Nothing asks for this output in a quiet build, so capturing it stays silent
    hook = configured(make_hook, project)
    fake_run.stdout = "Building myapp.pot...\n"

    hook.regenerate_template()

    assert "Building myapp.pot" not in capsys.readouterr().out


def test_passed_on_tool_progress_is_reproduced_exactly(
    make_hook, project, fake_run, capsys
) -> None:
    # The console reads square brackets as markup and highlights the ellipsis, which
    # would change what the utility reported
    hook = configured(make_hook, project, verbosity=2)
    fake_run.stdout = "Found [POTFILES.skip]: ignoring...\n"

    hook.regenerate_template()

    printed = capsys.readouterr().out
    assert "Found [POTFILES.skip]: ignoring..." in printed
    assert "\x1b" not in printed.split("Found")[1]


def test_intltool_update_command_adds_progress_once_only(make_hook) -> None:
    hook = make_hook({"locale-directory": "locale"}, verbosity=2)

    assert hook.intltool_update_command("-m") == ["intltool-update", "-x", "-m"]
    assert hook.verbose is True
    hook.app.verbosity = 1
    assert hook.verbose is False
    assert hook.intltool_update_command("-m") == ["intltool-update", "-m"]


def test_a_verbose_build_asks_msgfmt_for_statistics(
    make_hook, project, fake_run
) -> None:
    hook = configured(make_hook, project, verbosity=2)
    hook._compile_po_to_mo(project / "po" / "es.po", project / "es.mo")

    assert fake_run.cmd == [
        "msgfmt",
        "--statistics",
        f"--output-file={project / 'es.mo'}",
        str(project / "po" / "es.po"),
    ]


def test_a_quiet_build_leaves_msgfmt_quiet(make_hook, project, fake_run) -> None:
    hook = configured(make_hook, project)
    hook._compile_po_to_mo(project / "po" / "es.po", project / "es.mo")

    assert "--statistics" not in fake_run.cmd


def test_a_verbose_build_passes_on_the_msgfmt_statistics(
    make_hook, project, fake_run, capsys
) -> None:
    # msgfmt writes its statistics to standard error, not standard output
    hook = configured(make_hook, project, verbosity=2)
    fake_run.stderr = "2431 translated messages, 12 untranslated messages.\n"

    hook._compile_po_to_mo(project / "po" / "es.po", project / "es.mo")

    assert "2431 translated messages" in capsys.readouterr().out


def test_a_quiet_build_passes_on_no_msgfmt_output(
    make_hook, project, fake_run, capsys
) -> None:
    hook = configured(make_hook, project)
    fake_run.stderr = "2431 translated messages.\n"

    hook._compile_po_to_mo(project / "po" / "es.po", project / "es.mo")

    assert "2431 translated messages" not in capsys.readouterr().out


def test_a_failed_utility_does_not_report_its_error_text_twice(
    make_hook, project, fake_run, capsys
) -> None:
    # The raised error already carries the diagnostics, so they are not echoed as well
    hook = configured(make_hook, project, verbosity=2)
    fake_run.fail(stderr="msgfmt: cannot open input file")

    with pytest.raises(GettextError, match="cannot open input file"):
        hook._compile_po_to_mo(project / "po" / "es.po", project / "es.mo")

    assert "cannot open input file" not in capsys.readouterr().out


def test_a_verbose_build_passes_on_the_intltool_merge_line(
    make_hook, project, fake_run, capsys
) -> None:
    # intltool-merge cannot be asked for more, so this passes on what it already says
    hook = configured(make_hook, project, verbosity=2)
    fake_run.stdout = "Merging translations into myapp.desktop.\n"

    hook._translate_file(
        project / "po",
        project / "data" / "myapp.desktop.in",
        project / "myapp.desktop",
    )

    assert "Merging translations into myapp.desktop." in capsys.readouterr().out


def test_intltool_merge_is_given_no_option_it_lacks(
    make_hook, project, fake_run
) -> None:
    # The utility offers -q to say less and nothing at all to say more
    hook = configured(make_hook, project, verbosity=2)

    hook._translate_file(
        project / "po",
        project / "data" / "myapp.desktop.in",
        project / "myapp.desktop",
    )

    assert fake_run.cmd == [
        "intltool-merge",
        "-d",
        str(project / "po"),
        str(project / "data" / "myapp.desktop.in"),
        str(project / "myapp.desktop"),
    ]
