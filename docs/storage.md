# A file that survives

Facts never change, so the log *is* the database, and it is never written over. Only two small marks at the start are, and
indexes that nobody needs any more.

Facts are not all in memory. The last 10,000 are, and each commit that finds more than that (or 4 MB of values) there first
moves them to a **run**: sorted keys in the same file, by entity, by attribute and by transaction. A run takes in the ones
before it that are no larger, so there are few. A large merge is spread over several commits. The space of what a run took
in is free for later ones, but only when both marks at the start lead to the new list of runs, so after a crash the older
one still works. What stays free at the end of the file goes: see [A small file](#a-small-file). The blocks are compressed. Reads go through a cache of 16 MB at most, which `db.set_cache(bytes)` changes. It has blocks
unpacked, each checked when it came from there. What is true now is apart from what ended, so a value that changed a million times is as quick to read as another one.

An attribute that queries look up again and again also stays **unpacked in memory**: all its facts as columns of numbers, linked by entity and by value. It comes
in when the lookups have cost about as much as it takes to read all of it, and each commit changes it in place. All of them together take 32 MB at most, which
`db.set_memory(bytes)` changes, and 0 turns it off. If there is no room, the one that saved the least goes, and what isn't there is read from the file. Answers are the same either way.

- **Commit:** write the frame, flush, write the older mark, flush. Only then does `transact` return. The first flush only has to keep the
  order: no mark gets to the disk before its frame (`F_BARRIERFSYNC` on macOS, `fdatasync` on Linux, a full flush on Windows). The second is a full one, for
  both. A run is written the same way before the frame, but with two full flushes. If that fails, the commit isn't there, and the error is `Io`.
- **Close:** if the handle saved something and there are 2,000 facts or more in memory, `close` writes them as a run, and its mark twice. So the next
  `open` doesn't read them from the log again. Nobody hears of it if that fails: all of it is in the log, and the file opens as after a crash. A session, a part
  and a file of format 1 don't do this, nor does who only reads.
- **Crash or damage?** Past the last mark, a bad frame is a commit that nobody was told about, and is cut off. Before
  it, a bad frame is lost data: `open` refuses and changes nothing.
- **`open` doesn't check old history.** It checks the marks, the list of runs, and what was written after the last run. That
  takes from some milliseconds to half a second, whatever the size of the file. Damage further back is an `Error.Corrupt` for
  who reads it, since each block of a run and each frame has its hash: never a wrong answer. But nobody hears of it until then.
- **`db.verify()` reads the whole file** and lists what is wrong and where: each damaged mark, transaction and block, and each
  difference between the log and the runs, or byte that belongs to nothing or to two things, which would be a mistake of
  firnDB. It changes nothing. Run it before you throw an
  older backup away: that the file opens is not enough. What is free is not checked, since nobody reads it.
- **`Db.reindex(path)` repairs runs.** It makes all of them again from the log, for a file that doesn't open because its list of
  runs is damaged, or where `verify` found damage in a run. Facts and `root()` stay the same, and after a crash it can be done
  again. It can't repair the log: if a transaction is damaged it refuses, changes nothing, and you need a backup. The old
  runs stay until the new ones are whole, so the file can grow. Then their space is free.

```rust
fn check_file(path: str) -> bool needs { std.sys.Fs } fails { firn.Error } {
    let sound = try {
        let db = firn.Db.open(path)?
        defer firn.Db.close(move db)
        db.verify()?.is_empty()          // else a list of `Damage { at, why }`
    } catch { firn.Error.Corrupt { .. } => false, e => fail e }
    if !sound { firn.Db.reindex(path)? } // fails with `Corrupt` if only a backup can help
    sound
}
```

- **`Db.backup("team.firn", "copy.firn")` copies the file while others write it**, in this program or another one. It takes no lock and nobody waits. The copy has
  all history up to one transaction, the same `root()`, and the sessions inside. It is read and checked as `verify` does before it gets its name, so
  `copy.firn` is a whole one or isn't there. If an index of the original is damaged, the copy has a new one, and `mended` says so. If a transaction is, it fails, as
  it does if the file doesn't open: then `reindex` comes first. A session in its own file is copied by itself: give what it began on as the third argument. A part has no
  history to check against, so copy its file while nobody has it open. Don't copy a database with `cp` while somebody writes.
- **Each frame has the BLAKE3 hash of the one before.** `db.root()` stands for the whole history. By default SQLite
  has [no checksums on its pages](https://www.sqlite.org/cksumvfs.html).
- **After a failed flush** the handle stops for good, and `CommitUnknown` says that the commit may be there or not.
- **Frames hold JSON, compressed with zstd**, so the data can be read without this program: a frame is its length (8 bytes), the
  hash of the one before (32), a file of zstd, and its own hash (32). That hash is checked before anything is unpacked.
- **A file from before runs** (format 1) opens and works as it did: `open` reads and checks all of it, all its facts are in
  memory, and older versions can still read it. It isn't converted. Formats 2 and 3 were trials, and are refused.
- **A file from before 0.0.5** (format 4) works as it did too, and older versions can go on with it. Its blocks aren't compressed and it doesn't get shorter, until you
  [upgrade](#a-small-file) it. Versions before 0.0.5 can't read a new file. They say "not a firnDB file, or both of its marks are damaged", and nothing is wrong with it. The file says so itself: `head -c 620 team.firn` shows which version opens it.
  The JSON in it isn't compressed, so `root()` isn't the same as in a new file with the same facts. `verify` reads such a file once more, and `reindex` leaves it as it is.

From TigerBeetle: assume that the disk lies, tell a torn write from damage, and test on a simulated disk
([how they do it](https://tigerbeetle.com/blog/2026-08-20-protocol-aware-dst)). What can't be had in one file is
their repair from other replicas: firnDB **finds** damage, and mends only what it can make again from the log. Keep backups.

## A small file

The indexes are merged again and again, and each merge leaves gaps. So after a commit, if 10% of the file or more is gaps, what is at its end moves into them and the
file gets shorter: at most 1 MB each time, however large the file is. Such a commit takes longer, for one more flush. In between, gaps are used by what comes next.

```rust
fn tidy(path: str) needs { std.sys.Fs, std.sys.Stdio } fails { firn.Error } {
    let db = firn.Db.open(path)?
    defer firn.Db.close(move db)
    db.set_compact(.Gradual { waste: 25, at_most: 4_000_000 })   // later, and more at once. Or .Off
    let c = db.compact(200_000_000, 10)?                         // now: at most 200 MB, and nothing if less than 10% is gaps
    std.sys.Stdio.eprintln("${c.before} -> ${c.after}${if c.more { ", and there may be more to do" } else { "" }}")
}
```

- `db.compact()` goes on until there is nothing to gain. In a terminal: `firn compact team.firn --at-most 200 --waste 10`.
- **It can be cut off at any time.** All facts, the history and `root()` stay the same. What `set_compact` says isn't kept in the file. By itself nothing happens for less than 1 MB.
- **How it works:** a table says where on the disk each stretch of the file is, so something can move and nothing that points to it changes. A step writes to gaps only,
  then a new table, then both marks. Then nothing needs the end of the file any more, and it is cut off. The table is there twice. If both are damaged the file doesn't open, and you need a backup.
- **`Db.upgrade(path)`** makes a file of an older version one of this version, also as `firn compact team.firn --upgrade`. It never happens by itself, since older versions can't read the file
  then. The new file is written beside the old one, checked as `verify` does, and takes its place in one step, so there must be room for both.
- **Not for** sessions, parts, and a file while it has sessions inside.

## What changed since

`db.changes(after)` gives the transactions after one, in order, with the attributes they declared and each fact that began (`add`) or ended. So an app, a search engine or another
database can stay in step without asking for everything again. `Db.changes_in(path, after)` does the same for a file that somebody else is writing, without a lock.

```rust
fn follow(path: str, mut t: u64, mut root: str) needs { std.sys.Fs, std.sys.Stdio } fails { firn.Error } {
    for c in firn.Db.changes_in(path, t, root)? {
        for x in c.changes { std.sys.Stdio.eprintln("${if x.add { "+" } else { "-" }} ${x.e} ${x.attr}") }
        t = c.t         // keep both together with what you made of it
        root = c.root.clone()
    }
}
```

- **Nothing is missed and nothing comes twice**, if you keep `t` and `root` in the same step as your own data. A transaction comes whole. With `changes_in` it can come a moment
  before the writer's last flush is done: if the power fails right then and it is lost, `root` tells you.
- **`root` tells whether it is still the same history.** If somebody put an older copy in place of the file and went on from there, numbers come again with other facts. With `root` that is an
  error, and you begin again from 0. Without it you hear of it only if there are fewer transactions.
- It gives at most 1,000 transactions at a time, or as many as the last argument says. An empty list: that is all for now.
- What was merged from a session comes as one transaction. A session gives those of the database below it first, and then its own. A part has no history to give.
- In a terminal: `firn changes team.firn --after 500`. It ends with a line `next 512:9f…`, for `--after` the next time. `--wait 30` waits up to 30 seconds if there is nothing new.

## Many readers

`Db.open` is for one that writes, and a second one gets `Error.Locked`. `Db.open_to_read(path)` takes no lock: any number of programs can read the file while one writes it, and nobody waits.

```rust
fn follow() needs { std.sys.Fs } fails { firn.Error } {
    let db = firn.Db.open_to_read("team.firn")?
    defer firn.Db.close(move db)
    loop {
        let done = try { let _names = db.now().q("[:find [?n ...] :where [_ :user/name ?n]]", [])?; true }
            catch { firn.Error.Moved => false, e => fail e }
        db.refresh()?                    // goes to what the file has now
        if done { break }
    }
}
```

- **A reader shows one moment**: when it was opened, or the last `refresh`. All that is asked in between fits together.
- **`Error.Moved` means that this moment is gone.** The history never changes, but it can move when the file gets shorter, and an index that was merged leaves its space to later ones. Each block is checked
  when it is read, so a reader that is too old for that is told, and never gets a wrong answer. `refresh` and ask again. The commands of `firn` do that by themselves.
- If a writer died in the middle of saving, the first one who opens the file, to read too, decides if that transaction is there. All others see the same.
- A reader can't change or `verify` anything. For a session give what it began on as the second argument. What a reader asks there isn't in `plan.outdated`.

## Erasing for good

A fact that is taken out is still in the history. `Db.erase("team.firn", [7])` takes all that was ever true of entity 7 out of the history too, and `Db.erase("team.firn", [7], "user/email")`
only what it had under one attribute. Nothing brings it back.

- **It is one step.** A new file is written beside the old one, checked as `verify` does, and then takes its place. After a crash it is the old one or the new one. The file has to be closed.
- **The transactions stay**, with their numbers and times. `db.tx(t)` has `erased` where something went, and says when but not what. The number of the entity isn't given again.
- It also goes from the records of merges, and from the lists of what sessions had read. There the whole entity goes, also if you asked for one attribute.
- **Refused, with nothing changed**, if a rule would be broken, or something still points to the entity: take that out first. Sessions inside have to be merged and dropped, or split off.
- **`root()` changes.** So merge your sessions first: one that began after the first erased fact doesn't fit any more. Who follows `changes` is told that this isn't the same history, and begins again.
- **Other files still have it**: backups, sessions, parts, exports. And in texts of others, only you know who is meant. The bytes of the old file are free on the disk, but the disk may keep
  them until something else is written there.

## Tests

`blood test` takes about a minute. It cuts the power before and after each write and flush (also while recovering or closing, and with a first flush that only keeps the order),
fails each write, flush and read, also where the space of old runs is used again, damages every byte of a file, writes indexes with mistakes in them, cuts the file at each length, and compares random
transactions, their refusals and every moment of the past with a simpler model, with room for so little in memory that nearly
each commit writes a run. Random queries, over facts and rows, with rules, `not` and aggregates, are compared with a second way of answering
that tries every value for every variable. Counts that need no rows are compared with the same counts from rows, and with a list of all facts.
Searches for words are compared with a look at all facts, in all views. Random sessions are compared with full copies, and merges with sets of facts. Sessions that go in and out of the file are compared with ones that never do. Parts are asked the same as the whole database, and may only say the same or that they don't know.

`python3 tools/crash.py path/to/firn 60` does the same with a real file: it kills the command at random moments while it saves, merges, erases and backs up, some 60 times a second, reads the file meanwhile, and looks for what
was said to be saved. The system still has the bytes then, so this isn't about the power.
