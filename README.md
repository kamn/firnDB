# clot

An immutable fact database in one file, written in Blood. Like Datomic, it keeps every fact that was ever true and
can show the database as it was at any transaction. Unlike Datomic, the rules of the data are in the file, and no
commit can skip them.

**This is a first version, on a pre-alpha language. Don't keep the only copy of anything in it.**

```rust
fn tour() needs { std.sys.Clock, std.sys.Fs } fails { clot.Error } {
    let db = clot.Db.create("team.clot")?          // `open` never makes a file
    defer clot.Db.close(move db)
    let _ = db.declare([
        clot.Attr { name: "user/email", kind: .Text, unique: true, rules: [.Length { min: 3, max: 254 }, .Needs { attr: "user/name" }] },
        clot.Attr { name: "user/name", kind: .Text },
        clot.Attr { name: "task/owner", kind: .Ref, rules: [.Target { attr: "user/email" }] },
        clot.Attr { name: "task/percent", kind: .Int, rules: [.Range { min: 0, max: 100 }] },
    ])?
    let ana = db.fresh()
    let t = db.transact([
        .Add { e: ana, attr: "user/email", v: .Text { s: "ana@example.com" } },
        .Add { e: ana, attr: "user/name", v: .Text { s: "Ana" } },
        .Add { e: ana + 1, attr: "task/owner", v: .Ref { e: ana } },
        .Add { e: ana + 1, attr: "task/percent", v: .Int { n: 40 } },
    ])?
    let _ = db.transact([.Add { e: ana + 1, attr: "task/percent", v: .Int { n: 90 } }])?
    let _now = db.now().get(ana + 1, "task/percent")    // 90
    let _then = db.as_of(t).get(ana + 1, "task/percent") // 40
    // Refused, with nothing written: the task would point to someone without an email.
    // db.transact([.Del { e: ana, attr: "user/email", v: .Text { s: "ana@example.com" } }])?
}
```

## Correct data

A refinement type such as Blood's `type Percent = u64 where self <= 100` protects one program. A database file
outlives the program, and others write to it. So here a refinement is **data in the file** (`Rule`).

| | Datomic | clot |
|---|---|---|
| Rule for one value | `:db.attr/preds`, a function that must be installed in the transactor | In the file |
| Rule for a whole entity | `:db/ensure`, only where [a transaction asks for it](https://ask.datomic.com/index.php/681/why-does-db-ensure-appear-as-an-attribute-in-my-entities) | Every commit |
| Several changes in one transaction | Each may be fine alone and [break an invariant together](https://jepsen.io/analyses/datomic-pro-1.0.7075) | The result is what is checked, so they can't. Changes that contradict each other are refused |

Rules are checked on the result of the whole transaction, for each entity it changed and each one that points to
those. A stricter rule is refused until the facts of today fit it, and history keeps the rules of its time.

Rules are a fixed list (`Range`, `Length`, `OneOf`, `Needs`, `AtMost`, `Target`) and not code. They always end, they
give the same answer on each machine, and any program can read them. References that point to nothing, misspelt
attributes and removing what isn't there are errors too. There are no floats: NaN isn't equal to itself, which
breaks uniqueness.

## A file that survives

Facts never change, so the log *is* the database, and nothing that was written is written over, except two small
marks at the start. The indexes are made in memory from the log.

- **Commit:** write the frame, flush, write the older mark, flush. Only then does `transact` return.
- **Crash or damage?** Past the last mark, a bad frame is a commit that nobody was told about, and is cut off. Before
  it, a bad frame is lost data: `open` refuses and changes nothing.
- **Each frame has the BLAKE3 hash of the one before.** `db.root()` stands for the whole history. By default SQLite
  has [no checksums on its pages](https://www.sqlite.org/cksumvfs.html).
- **After a failed flush** the handle stops for good, and `CommitUnknown` says that the commit may be there or not.
- **Frames hold JSON**, so the data can be read without this program.

From TigerBeetle: assume that the disk lies, tell a torn write from damage, and test on a simulated disk
([how they do it](https://tigerbeetle.com/blog/2026-08-20-protocol-aware-dst)). What can't be had in one file is
their repair from other replicas: clot **finds** damage and doesn't mend it. Keep backups.

## Tests

`blood test` takes some seconds. It cuts the power before and after each write and flush (also while recovering),
fails each write and flush, damages every byte of a file, cuts the file at each length, and compares random
transactions with a full check.

## Limits

- One process at a time, for reading too.
- All facts are in memory, and `open` reads the whole file.
- Each commit waits for two full flushes. Put many facts in one transaction.
- No query language yet: `get`, `all`, `find`, `facts` and `as_of`.
- Nothing can be erased, which matters for personal data.
- It can't tell if the whole file was replaced by an older copy. Compare `root()` with one kept elsewhere.
