# Sessions

[Explained with a picture](docs/sessions.html).

A session is work beside the database, inside its file or in a small one of its own. It sees all that was true when it began and what it has
changed since, and answers every query, also about the past. Nothing is copied: it reads the rest in the main file.

| | Inside the file | In a file of its own |
|---|---|---|
| Name | `"#monday"` | `"monday.firn"` |
| Who can write | One handle for the whole file, so all take turns | Each session on its own, at the same time as the main database |
| What to carry around | One file | That one, and those it began on |
| For | Most work | Many that write at once |

Begin inside, and move a session out when it gets in the way of others. Nothing else changes: all else below holds for both.

```rust
fn inside() needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    {
        let s = firn.Db.start_session(["team.firn"], "#monday")?   // later `open_session`
        defer firn.Db.close(move s)
        let _ = s.transact([.Add { e: 1, attr: "user/name", v: .Text { s: "Anna" } }])?
        let plan = s.preview_land()?                 // it has the database with it
        for c in mut plan.clashes { c.pick = .Some(.Session) }
        let _ = s.land(plan)?
    }
    let db = firn.Db.open("team.firn")?
    defer firn.Db.close(move db)
    let _names = db.sessions()                       // each with the one that it began on
    db.split_off("#monday", "monday.firn")?          // out of the file, with all its history
    db.bring_in("monday.firn", "#monday")?           // and back
    db.drop_session("#monday")?                      // gone, with what wasn't merged
}
```

With a file of its own:

```rust
fn work() needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    let s = firn.Db.start_session(["team.firn"], "monday.firn")?   // later `open_session`
    defer firn.Db.close(move s)
    let _ = s.transact([.Add { e: 1, attr: "user/name", v: .Text { s: "Anna" } }])?

    let db = firn.Db.open("team.firn")?
    defer firn.Db.close(move db)
    let plan = db.preview(mut s)?                    // changes nothing
    for c in mut plan.clashes { c.pick = .Some(.Session) }   // each has `was`, `main`, `session`
    let t = db.merge(mut s, plan)?                   // one transaction, or nothing
    let _steps = db.tx(t)?                           // its `merged` has the session's own transactions
}
```

- **What only one side changed goes in.** If both changed the same value to something else, or one removed an entity that the
  other changed, that is a clash, and all of them are listed at once. `merge` refuses until each has a side. An attribute
  with many values is a set: what the session added or took out, whatever else is there.
- **The rules of the main database hold.** `plan.broken` says what they would refuse. Two sides that each kept a rule can break it together.
- **`plan.outdated` says what the session read and the main database changed meanwhile.** Say it read that a budget is 100 and planned for that, and
  now it is 50. Each has `e`, `attr`, `was`, `main`, and `t`, the first transaction that came after the read. It is only told: `merge` goes on. What was asked counts, not
  the answer, so "who has this email" is told if somebody has it now. A question about all values of an attribute is told each one that changed.
  What was read after the last `transact` isn't in it, since nothing rests on that, and neither is `as_of`. A session keeps up to 1,000 questions for each
  transaction, in `Tx.read`. With more it keeps only their attributes, and then tells too much rather than too little.
- **`Outdated`** if either side changed after the preview.
- **New entities stay apart.** If both sides made an entity 7, the session's gets another number, and what points to it follows. `plan.born` says which.
  Nobody guesses that two entities are the same: with a `unique` attribute that is refused.
- **A merge is one transaction**, with the session's own behind it, so the session can be deleted. Or it goes on, and the
  next merge brings only what is new.
- **A session can catch up** with what came into the main database since: `let plan = s.preview_catch_up()?`, picks as for a merge,
  `s.catch_up(plan)?`. It then begins on the main database as it is now, with its work so far as one transaction on top.
  The steps are in the `merged` of that one, with their times, but `as_of` shows none of those moments any more. After a power cut
  the session is the old one or the new one. The old version stays in the file, for sessions that began on it.
- **A session can `declare`.** A merge knows attributes by name. One that is new comes along, in the same transaction. If both sides changed one, that is
  in `plan.attr_clashes`, with a side to pick. If the kinds differ, only the main database's can stay: to keep the session's values,
  move them to another name there first. A stricter rule is checked on all facts of the main database.
- **A session can begin on a session**: `start_session(["team.firn", "monday.firn"], "try.firn")`. Merge it into that one, and that one into the
  database. It needs all the files under it. If the one under it catches up, it goes on as it was, but has to catch up too before
  it can be merged. Each level adds some 3% to a lookup. Opening takes 35 ms
  for each level with 5,000 changes, since they are read from its log. Once a
  later commit has written them as a run, five levels open in some 10 ms.
- **What is inside never needs what is outside.** One outside can begin on one inside: `start_session(["team.firn", "#monday"], "try.firn")`. Not the other way round. And
  `#monday` can't go out, or be deleted, while another one inside is on it: the error names those. Merge them or move them out first.
- **A copy of a session file is the same session.** Once one copy is merged, another with some of the same steps is refused, since its new
  entities would come twice. The one that was merged can go on and be merged again.
- **A session inside can only reach its own part of the file.** It gets 64 KB at first, and twice as much when that is full. What a deleted one had is used again, but
  the file doesn't get shorter. If the power goes while one is moved, it is there, or here, or both: do it again and it ends well.
- The file has another format number (6) while a session is inside, and older versions of firnDB refuse it. After the last one is out they read it again.
- Others can write the main database while a session outside reads it. If they wrote over what a session was reading, the error is `Moved`:
  call `refresh`. No answer is ever wrong because of it.
- Reads are as quick as in the main database. With 2 million facts, a merge of 5,000 changed values takes 0.07 s, as a plain transaction
  does, and its preview 0.17 s. Catching up takes 0.1 s, and its preview 0.25 s. The session's file has 34 KB then. A preview also reads each transaction since the session began.
- A session can't be opened without what it began on. If that is lost, so is what the session read there.
- It can't merge a pair of rules that only a person knows, such as "one of these two is on call". Make it a `Rule`.

## Taking a part along

A session needs what it began on. A part doesn't: it has some entities of the database in a file of its own, for work on a machine
where the database isn't. Later it comes back as a session, and is merged like any other.

```rust
fn send() needs { std.sys.Fs } fails { firn.Error } {
    let db = firn.Db.open("team.firn")?
    defer firn.Db.close(move db)
    db.copy_out([1, 3], "ana.firn")?                 // without the past. This changes nothing in `db`
    // With all of it: `db.copy_out([1, 3], "ana.firn", .All)`. With what was true from Monday on: `.From { t: db.t_at(monday)? }`
}

fn away() needs { std.sys.Clock, std.sys.Fs, std.sys.Stdio } fails { firn.Error } {
    let p = firn.Db.open_part("ana.firn")?           // no other file is needed
    defer firn.Db.close(move p)
    let _ = p.transact([.Add { e: 3, attr: "task/percent", v: .Int { n: 90 } }])?
    try { let _ = p.now().get(2, "user/name")? } catch {
        firn.Error.NotHere { e, attr, why } => std.sys.Stdio.eprintln("$e $attr: $why"),   // not "none": it doesn't know
        e => fail e,
    }
    // Of all tasks it knows only some. `here` asks about those.
    let _mine = p.now().here().q("[:find ?t ?p :where [?t :task/percent ?p]]", [])?
}

fn home() needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    firn.Db.take_back(["team.firn"], "ana.firn", "back.firn")?
    let s = firn.Db.open_session(["team.firn"], "back.firn")?
    defer firn.Db.close(move s)
    let db = firn.Db.open("team.firn")?
    defer firn.Db.close(move db)
    let plan = db.preview(mut s)?
    for c in mut plan.clashes { c.pick = .Some(.Session) }
    let _ = db.merge(mut s, plan)?
}
```

- **An answer is what the whole database would have said when the part was copied, or `NotHere`.** That goes for every question: `get`, `find`, `pull`,
  queries, the past, and the times of transactions. A part knows its entities, everything that is made in it, who has a unique value if that one came along,
  and who points to one of its entities if all of those came along too. For all else it needs `here()`.
- **The past is as long as you asked for**: none, all, or from a transaction on. A time before that is `NotHere`, and so is `history()` if it doesn't
  go back to the beginning. `history().here()` is the past that there is.
- **The database isn't locked, and doesn't know of the part.** It goes on, and a part may never come back. If both changed a value, that is a clash in the preview.
- **What a part can't check, the merge does**: whether a unique value is taken elsewhere, whether an entity that isn't here still is there, and a `Total` or `Count` over
  entities that aren't here. A preview has those in `plan.broken`. What the part read and the database changed is in `plan.outdated`. For a question with `here()` that is only about entities of the
  part, if it has no more than 1,000.
- In a part an entity that isn't in it can't be changed, but pointed to. New attributes can be declared, and those that came along can't be changed.
- **`take_back` takes only the log of the part, and checks every transaction of it.** If what came along was damaged, the work isn't lost. A transaction with more than
  256 MB of JSON is refused, and a part doesn't write one.
- A part that was merged can go on and come back again. As for sessions, an older copy of it is refused.
- A part has format 7, which older versions refuse. The database and the session that comes back are as always.
- 100,000 entities with 200,000 facts are copied in 0.4 s and take 13 MB. If 10,000 of them changed, `take_back` takes 0.05 to 0.3 s, and the preview 0.1 to 0.2 s.
