# ADR-0015: Private files in TOML, in conf/local

**Status:** Accepted · **Date:** 2026-12-18

## Context

The agents need three kinds of private data: a profile, a list of companies to watch, and tokens. None
of it may enter the repository ([ADR-0010](0010-public-apache-2-0-and-pypi.md)), and nothing said in
which format the first two are written, nor where they live.

The format was TOML or YAML. YAML reads well for lists inside lists, but needs a library and guesses
types: the country code `NO` becomes false, a version becomes a number. TOML is read by the standard
library and writes its types; its reader, like most, does not keep the line of a value.

The place was `conf/local/` inside the repository, which `.gitignore` already leaves out, or a folder
outside it, such as `~/.config/hustleops/`. Inside, everything is beside the code and found from where a
command is run; but the files are one forced `git add` away from a public repository, `git clean -x`
deletes them, and the folder is in the build context of an image. Outside, no mistake can commit them,
and there is one more place to know and to back up.

## Decision

- The watchlist and the profile are two TOML files, `watchlist.toml` and `profile.toml`, read with
  `tomllib` into typed objects of the domain.
- They live in `conf/local/` of the folder a command is run from. The variable `HUSTLEOPS_CONFIG_DIR`
  names another folder: a server gives it the one it mounts.
- The tokens come from the environment and never from these files. The package reads no `.env` file by
  itself: what starts it gives it its environment.
- The repository holds an invented example of each file in `conf/example/`, and the names of the
  variables in `.env.example`. The examples are read, in a test, by the functions that read a private
  file; another test asks git whether it leaves `conf/local/` and `.env` out.
- A file that does not fit is refused whole, with every problem found: the file, the line, the reason.
  The line is found again in the text: that of the key at fault, or that of its table when the key is
  missing.

## Consequences

- ✅ No dependency to read the files, and no type guessed: what is written is what is read.
- ✅ One folder to copy the examples into, beside the code; the same files on a server, through one
  variable.
- ✅ An example cannot drift from the code: it passes the validation of a real file, or a test fails.
- ⚠️ Private files sit in the folder of a public repository: `.gitignore` alone keeps them out of a
  commit, `git clean -x` deletes them, and an image built from the folder must leave `conf/local/` out.
- ⚠️ The folder is looked for from where a command is run: started elsewhere, it finds no file unless
  the variable is set.
- ⚠️ The line of a refusal comes from a second reading of the text: for an item of a list written over
  several lines, it is the line where the list starts.
