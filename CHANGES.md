# Changelog for Hatch Gettext

## 1.1.5 (2026-11-30)

- Reject a configuration that can never take effect. Enabling `identify-left-out`, `regenerate-template` or `show-report` in a plugin table that no sdist build uses now fails the build with a message naming those options and the tables that would act on them, where before such a build reported success and left the po directory untouched.
- Name every file that `POTFILES.in` omits or no longer needs, say whether to add it or remove it, and give the absolute path of the report each came from, all carried by the plugin's own error type, `GettextError`. Each path sits on its own line with nothing before it, so a block can be pasted straight into a command or appended to `POTFILES.in`. `intltool-update -m` writes two such reports, `missing` and `notexist`, and the earlier message named neither.
- Clear the `missing` and `notexist` reports before each check, so a build that passes leaves no stale list of problems behind. `intltool-update -m` exits with status 0 whether or not it found anything, which is why the two files rather than the exit status decide the outcome.
- Keep the existing .pot template when `intltool-update` fails to regenerate it. The utility deletes the template before it runs `xgettext`, so the plugin restores the previous contents, or removes a template that the failed run created, and leaves the po directory as it found it.
- Report a failing `intltool-update` for template regeneration and status reports through the plugin's own error, which names the utility and carries its diagnostics, as the plugin already does for `msgfmt` and `intltool-merge`.
- Ask `intltool-update` for its own progress in a build run with `hatch -vv`, and pass it on exactly as written, so the output shows what the utility did — `Building myproject.pot...`, the complete `Running xgettext ...` command, `Wrote myproject.pot` — rather than only the plugin's line for it. A build without `-vv` is as quiet as before.
- Report per-catalogue translation statistics from `msgfmt` in a `hatch -vv` build, so each compiled language prints a line such as `164 translated messages, 649 untranslated messages.` and a language that has fallen behind is visible without running the utility by hand. The `Merging translations into ...` line that `intltool-merge` writes for every output file is passed on too, since that utility offers only `-q` to say less and has no verbose option at all.
- Explain in the README and the man page why those three options are acted on only during an sdist build, how to configure the plugin so that they apply, what the two left-out reports mean, why the check comes before the template is regenerated, and what a verbose build reports.

## 1.1.4 (2026-11-24)

- Correct manpage name

## 1.1.3 (2026-11-23)

- Change Python compatibility to >=3.11, from >=3.10.
- Don't fail a build when the project path contains a space.
- Report the error output of a failing gettext utility.
- Add tests for supported versions of Python.
- Make code base compliant with `hatch check`.

## 1.1.2 (2026-08-17)

- Add skip-platforms configuration option.

## 1.1.1 (2026-02-19)

- Don't crash when doing quiet hatch build.

## 1.1.0 (2024-04-24)

- Add manpage markdown source file in `docs` directory, to be generated with `pandoc`.

## 1.0.0 (2024-04-12)

- Add options to use `intltool` to regenerate the .pot template, check for left out files, and display a status report.
- If LINGUAS file or environment variable is specified, only generate mo files for languages it specifies.

## 0.6.0 (2024-03-27)

- Use hyphens rather than underscores for TOML option names

## 0.5.0 (2024-03-26)

- Use Hatch's verbosity to determine console output
- Use rich for console output

## 0.0.2 (2024-03-22)

- Pass mypy validation

## 0.0.1 (2024-03-21)

- Initial release
