# In a terminal

`firn --help` has all commands, and `firn add --help` says more about one.

- **Changes** are in the notation of Datomic: `[:db/add e :attr value]`, `[:db/retract e :attr value]`, `[:db/retract e :attr]` for all its values, `[:db/retractEntity e]`, or a map. `e` is
  a number, `[:user/name "Ana"]` with a unique attribute, or a text, which is the name of a new entity in this one text. All of it is saved, or nothing. What `show` gives can be changed and added again.
- **`declare` replaces all rules of an attribute that is there.** `firn schema` shows what there is, in the text that `declare` takes.
- **`firn compact team.firn`** makes the file as short as it gets. With `--at-most 200` it moves 200 MB at most, and with `--waste 10` it does nothing if less than 10% is gaps. `--upgrade` first makes a file
  from before 0.0.5 one that can do this, and then older versions can't read it. See [A small file](storage.md#a-small-file).
- **`firn erase team.firn 7 --yes`** takes entity 7 out of all history, and `--attribute user/email` only what it had there. [Nothing brings it back](storage.md#erasing-for-good).
- **For programs**: `--json` for one line of JSON, also for errors. The exit code is 0, 1 if it was refused or failed, and 2 if the command makes no sense. Decimals, times, uuids and bytes are texts in JSON.
- A text can also be the name of a file, or `-` for standard input. An input of a query is EDN: `"Ana"`, `5`, `{:db/id 7}` for an entity, and `@rules.edn` for `%`.
- A session needs `--on team.firn` whenever it is used by itself. What it read and nothing was saved after yet is in `monday.firn.asked` beside it, so that a preview can tell what is outdated.
- `query`, `show`, `schema` and `sessions` never wait for a command that writes a database. One that writes, or uses a session, waits for up to 5 seconds for the one before it.

In Blood the same texts are read by `db.read_changes(text)?`, `firn.read_attrs(text)?` and `firn.Cell.read(text)?`.
