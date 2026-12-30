# firnDB

[![BloodPkg](https://bloodpkg.org/badge/kamn/firndb.svg)](https://bloodpkg.org/pkg/kamn/firndb/)

An immutable fact database in one file, written in Blood. Like Datomic, it keeps every fact that was ever true and
can show the database as it was at any transaction, and answers Datalog queries. Unlike Datomic, the rules of the data are in the file, and no
commit can skip them.

**This is version 0.0.x, on a pre-alpha language. Don't keep the only copy of anything in it.** Any version can change the code interface and the form of the file, and
nothing promises that it opens the files of the one before.

## Install

Each [release](https://github.com/kamn/firnDB/releases) has `firn` for Linux (x86-64), macOS (Apple silicon) and Windows (x86-64, the least tested). Or build it with
[Blood](https://blood-lang.org) 0.0.28:

```sh
blood build firn_cli.main --release -o ~/.local/bin/firn      # any folder that is in your PATH
```

## In a terminal

```sh
firn create team.firn
firn declare team.firn '[{:name :user/name, :kind :text, :unique true}
                         {:name :task/owner, :kind :ref}
                         {:name :task/percent, :kind :int, :rules [[:range 0 100]]}]'
firn add team.firn '[{:db/id "ana", :user/name "Ana"} {:db/id "job", :task/owner "ana", :task/percent 40}]'
firn query team.firn '[:find ?t ?n :where [?t :task/owner ?u] [?u :user/name ?n]]'
firn add team.firn '[{:db/id 2, :task/percent 90}]'
firn show team.firn 2 --as-of 2                               # 40, as it was. A time does too
firn backup team.firn copy.firn                               # also while others write
firn changes team.firn --after 1
```

## In Blood

```sh
blood pkg add github:kamn/firnDB@v0.0.5 --name firn --caps Clock,Fs
```

```rust
fn tour() needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    let db = firn.Db.create("team.firn")?          // `open` never makes a file
    defer firn.Db.close(move db)
    let _ = db.declare([
        firn.Attr { name: "user/email", kind: .Text, unique: true, rules: [.Length { min: 3, max: 254 }, .Needs { attr: "user/name" }] },
        firn.Attr { name: "user/name", kind: .Text },
        firn.Attr { name: "user/boss", kind: .Ref },
        firn.Attr { name: "task/owner", kind: .Ref, rules: [.Target { attr: "user/email" }] },
        firn.Attr { name: "task/percent", kind: .Int, rules: [.Range { min: 0, max: 100 }] },
    ])?
    let ana = db.fresh()
    let t = db.transact([
        .Add { e: ana, attr: "user/email", v: .Text { s: "ana@example.com" } },
        .Add { e: ana, attr: "user/name", v: .Text { s: "Ana" } },
        .Add { e: ana + 1, attr: "task/owner", v: .Ref { e: ana } },
        .Add { e: ana + 1, attr: "task/percent", v: .Int { n: 40 } },
    ])?
    let _ = db.transact([.Add { e: ana + 1, attr: "task/percent", v: .Int { n: 90 } }])?
    let _now = db.now().get(ana + 1, "task/percent")?     // 90
    let _then = db.as_of(t).get(ana + 1, "task/percent")? // 40
    // Refused, with nothing written: the task would point to someone without an email.
    // db.transact([.Del { e: ana, attr: "user/email", v: .Text { s: "ana@example.com" } }])?
}
```

## What it does

- **[Rules for the data](docs/rules.md)**, kept in the file: ranges, required attributes, unique values, totals. A commit that breaks one is refused as a whole.
- **[Datalog](docs/queries.md)** as in Datomic and Datahike, with rules, aggregates, `pull` and a search for words. It picks the order of the clauses by itself.
- **All of the past**: ask as of any transaction or time, or for everything that was ever true.
- **[A file that survives](docs/storage.md)** crashes, and finds damage. Copy it while others write, and follow what changed.
- **[Sessions](docs/sessions.md)**: work apart from the database, in it or in a small file beside it, and merge it back. Or take some entities along to another machine.
- **[The command `firn`](docs/terminal.md)** does all this too, with `--json` for programs.
- **[Limits](docs/limits.md)**, and how fast it is. Mostly: one writer at a time, and a transaction has to fit in memory.

## License

[MIT](LICENSE)
