% hatch-gettext(3) | Hatch build hook plugin for GNU gettext

# NAME

hatch-gettext \- Hatch build hook plugin for GNU gettext

# SYNOPSIS

Modify `pyproject.toml`:

```
[build-system]
requires = ["hatchling", "hatch-gettext"]
build-backend = "hatchling.build"

[tool.hatch.build.hooks.gettext]
locale-directory = "RELATIVE MO FILE DIRECTORY"
i18n-name = "GETTEXT OUTPUT NAME"
po-directory = "RELATIVE PO FILE DIRECTORY"
skip-platforms = BOOLEAN
identify-left-out = BOOLEAN
regenerate-template = BOOLEAN
show-report = BOOLEAN

[tool.hatch.build.hooks.gettext.files]
"RELATIVE DIRECTORY" = ["RELATIVE FILE PATH", ...]
```

# DESCRIPTION

**Hatch-gettext** provides a build hook plugin for Hatch that compiles multi-lingual messages with GNU gettext's tools _msgfmt_.
It can also (optionally) use _intltool_ to:

- search for left out files
- regenerate the .pot template 
- display a status report for all translations
- translate .xml and .desktop files

## Directory layout
This plugin requires _mo_ files to be created. The directory storing them must be
within the project's base directory, and must not equal the project's base directory
or the directory in which _po_ files are sourced.

For example, for a project named _myproject_, and a src layout 
_src/myproject_, an acceptable directory in which to store the 
_LC_MESSAGES/myproject.mo_ files would be _src/myproject/locale_.

## Required key value

`locale-directory`

: The destination directory in which _mo_ files and their associated subdirectories will be generated into.

## Optional key values

`i18n-name`

: The gexttext output name. The default is *name* in *[project]* in the *pyproject.toml*.

`po-directory`

:  The source directory where po files are found. The default is *po*.

`skip-platforms`

: A list of values from _sys.platform_ on which the plugin does nothing at all, such as
_["win32", "cygwin"]_. Use it where the plugin makes less sense on some platforms.

`identify-left-out`

: Boolean specifying whether to use _intltool-update_ to search for left out files which should have been listed in _POTFILES.in_ or _POTFILES.skip_. The default is _false_.

: The utility writes two lists into the po directory: _missing_ for files containing
translatable strings that _POTFILES.in_ omits, and _notexist_ for entries in
_POTFILES.in_ whose file has gone. When either is written the build stops, and the error
names each file, says whether to add it to _POTFILES.in_ or remove it, and gives the
absolute path of the report it came from, because _intltool-update_ itself only says the
report was written "in the current directory". Both reports are removed before the check
runs, so a build that passes leaves nothing behind from an earlier one.
_intltool-update -m_ exits with status 0 whether or not it found anything and writes its
findings to standard error, so those files rather than the exit status or the output
decide the outcome.

: When either report is written the build stops there, so _regenerate-template_ does not
run in that build. That is deliberate: _xgettext_ assembles the template from
_POTFILES.in_, so a template rebuilt from a list that disagrees with the tree is
incomplete, and an incomplete template looks current to whoever translates against it.
Fix _POTFILES.in_ and rebuild.

`regenerate-template`

: Boolean specifying whether to use _intltool-update_ to regenerate the .pot template with every sdist build. The default is _false_.


`show-report`

: Boolean specifying whether to use _intltool-update_ to display a status report for all translations. The default is _false_.

## Options that apply only to source distribution builds

_identify-left-out_, _regenerate-template_ and _show-report_ are acted on only while
a source distribution is built, because they change or report on the files in the po
directory rather than contribute part of an artifact. A wheel is built by continuous
integration, by distribution packagers and by anyone installing the project from source,
and none of them should find a translation template rewritten in their tree, or their
build stopped over _POTFILES.in_ they had no hand in.

_Hatch_ instantiates a build hook only for the targets whose tables name it, so naming
this plugin in _\[tool.hatch.build.targets.wheel.hooks]_ leaves those three options with
nothing to act on. That is now reported as an error rather than ignored. Name the plugin in
_\[tool.hatch.build.hooks]_ for every target to see it, or in
_\[tool.hatch.build.targets.sdist.hooks]_ for the source distribution alone. A per-target
table replaces the global one rather than adding to it, so the options must be listed in
whichever table the source distribution build uses.

A failing _intltool-update_ run deletes the template it was regenerating. The previous
contents are restored when the utility fails, so the po directory is left as it was found.

## Translating files using intltool-merge

This plugin allows for but does not mandate translating _.xml_ and 
_.desktop_ files using _intltool-merge_. Using 
_\[tool.hatch.build.hooks.gettext.files]_ in _pyproject.toml_, specify the destination directories
for the translated files using keys, and arrays of source files as values. 

## Progress in a verbose build

A build run with _hatch -vv_ asks each gettext utility for what it knows and passes it
on unchanged, so the output shows what the utility did rather than only the plugin's
line for it.

For _intltool-update_ that means lines such as _Building myproject.pot..._, the complete
_Running xgettext ..._ command, and _Wrote myproject.pot_. The status report needs nothing
passed on, because its output goes straight to the build and is never captured.

_msgfmt_ is asked for `--statistics`, which reports per catalogue how many messages are
translated, fuzzy and untranslated, as _164 translated messages, 649 untranslated
messages._ That is the only place it appears without running the utility yourself, and it
is how a language that has fallen behind shows up.

_intltool-merge_ has no option to ask for more, only _-q_ to say less, so what it already
writes — _Merging translations into net.myproject.desktop._ — is passed on. The utilities
do not agree on the stream they use: _msgfmt_ reports on standard error while the other
two use standard output, so both are collected.

All of it appears at _-vv_, not at _-v_, because that is the level at which the plugin
reports its own progress. A build without _-vv_ stays as quiet as it was.

## Cleaning output files

The plugin includes logic to remove the files it outputs using hatch's
`clean` hook. As well as individual files, any output directories created 
will also be removed, as long as these directories do not contain files 
created by something other than this plugin.

# EXAMPLES

Compiling messages with msgfmt:
```toml
[tool.hatch.build.hooks.gettext]
locale-directory = "src/myproject/locale"
```

Skipping platforms:
```toml
[tool.hatch.build.hooks.gettext]
locale-directory = "src/myproject/locale"
skip-platforms = ["win32", "cygwin"]
```

Identifying left out files using intltool-update:
```toml
[tool.hatch.build.hooks.gettext]
locale-directory = "src/myproject/locale"
identify-left-out = true
```

Regenerating the .pot template using intltool-update:
```toml
[tool.hatch.build.hooks.gettext]
locale-directory = "src/myproject/locale"
regenerate-template = true
```

Displaying a status report using intltool-update:
```toml
[tool.hatch.build.hooks.gettext]
locale-directory = "src/myproject/locale"
show-report = true
```

Translating files using intltool-merge:
```toml
[tool.hatch.build.hooks.gettext.files]
"share/applications" = ["data/net.myproject.desktop.in"]
"share/solid/actions" = ["data/kde/net.myproject.desktop.in"]
"share/metainfo" = ["data/net.myproject.metainfo.xml.in"]
```

# AUTHOR

Damon Lynch <damonlynch@gmail.com>

# COPYRIGHT

Copyright 2024-2026 Damon Lynch.
