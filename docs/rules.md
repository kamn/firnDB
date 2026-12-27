# Correct data

A refinement type such as Blood's `type Percent = u64 where self <= 100` protects one program. A database file
outlives the program, and others write to it. So here a refinement is **data in the file** (`Rule`).

| | Datomic | firnDB |
|---|---|---|
| Rule for one value | `:db.attr/preds`, a function that must be installed in the transactor | In the file |
| Rule for a whole entity | `:db/ensure`, only where [a transaction asks for it](https://ask.datomic.com/index.php/681/why-does-db-ensure-appear-as-an-attribute-in-my-entities) | Every commit |
| Several changes in one transaction | Each may be fine alone and [break an invariant together](https://jepsen.io/analyses/datomic-pro-1.0.7075) | The result is what is checked, so they can't. Changes that contradict each other are refused |

Rules are checked on the result of the whole transaction, for each entity it changed, each one that points to
those and each one they point to. A stricter rule is refused until the facts of today fit it, and history keeps the rules of its time.

Rules are a fixed list (`Range`, `Between`, `Length`, `OneOf`, `Needs`, `AtMost`, `Target`, `Total`, `Count`) and not code. They always end, they
give the same answer on each machine, and any program can read them. References that point to nothing, misspelt
attributes and removing what isn't there are errors too. There are no floats: NaN isn't equal to itself, which
breaks uniqueness.

Money and times have kinds of their own:

```rust
fn priced(mut db: firn.Db, e: u64) needs { std.sys.Clock, std.sys.Fs } fails { firn.Error, std.Malformed, std.Overflow } {
    let zero = firn.Decimal.new(0, 0)?
    let _ = db.declare([
        firn.Attr { name: "item/price", kind: .Decimal, rules: [.Between { min: .Some(.Decimal { d: zero }), max: .None }] },
        firn.Attr { name: "item/from", kind: .Instant, rules: [.AtMost { attr: "item/until" }] },
        firn.Attr { name: "item/until", kind: .Instant },
    ])?
    let _ = db.transact([.Add { e, attr: "item/price", v: .Decimal { d: firn.Decimal.parse("12.50")? } }])?
}
```

- A **decimal** is exact: 64 bits of digits, at most 18 of them after the point. 1.50 and 1.5 are one value. What doesn't
  fit is an error, never rounded.
- An **instant** is a number of milliseconds since 1970 in UTC.
- `Between` is the `Range` for both, and `AtMost` works for both. A version of firnDB from before them refuses a file
  that has them. Files from before open as they are.
- A **uuid** (`.Uuid`, from `firn.Uuid.parse("...")?`) can be unique, and is in the order of its text. **Bytes** (`.Bytes`,
  from `firn.Bytes.new(b)`) are for small things such as hashes: each byte takes two characters in the log and in each index.
  `Length` counts bytes. The other rules with an order are for neither, and older versions refuse a file that has them.

## Rules over several facts

A ledger where a transfer gives what it takes, and no account falls below zero:

```rust
fn ledger() needs { std.sys.Clock, std.sys.Fs, std.sys.Stdio } fails { firn.Error, std.Malformed, std.Overflow } {
    let db = firn.Db.create("ledger.firn")?
    defer firn.Db.close(move db)
    let zero: firn.Value = .Decimal { d: firn.Decimal.parse("0")? }
    let ten: firn.Value = .Decimal { d: firn.Decimal.parse("10")? }
    let less: firn.Value = .Decimal { d: firn.Decimal.parse("-10")? }
    let _ = db.declare([
        // Exactly what the entries of the account add up to.
        firn.Attr { name: "account/balance", kind: .Decimal, rules: [.Total { of: "entry/amount", by: "entry/account" }] },
        // Who has a floor of 0 is never below it. The bank has none.
        firn.Attr { name: "account/floor", kind: .Decimal, rules: [.AtMost { attr: "account/balance" }] },
        // The entries of a transfer add up to 0, and there are two or more.
        firn.Attr { name: "transfer/sum", kind: .Decimal, rules: [
            .Total { of: "entry/amount", by: "entry/transfer" },
            .Between { min: .Some(zero.clone()), max: .Some(zero.clone()) },
            .Count { by: "entry/transfer", min: 2, max: .None },
        ] },
        firn.Attr { name: "entry/amount", kind: .Decimal, rules: [.Needs { attr: "entry/account" }, .Needs { attr: "entry/transfer" }] },
        firn.Attr { name: "entry/account", kind: .Ref, rules: [.Target { attr: "account/balance" }] },
        firn.Attr { name: "entry/transfer", kind: .Ref, rules: [.Target { attr: "transfer/sum" }] },
    ])?
    let (bank, ana, pay, out, into): (u64, u64, u64, u64, u64) = (1, 2, 3, 4, 5)
    let _ = db.transact([
        .Add { e: bank, attr: "account/balance", v: zero.clone() },
        .Add { e: ana, attr: "account/balance", v: zero.clone() },
        .Add { e: ana, attr: "account/floor", v: zero.clone() },
    ])?
    let one_side: Vec<firn.Op> = [
        .Add { e: pay, attr: "transfer/sum", v: zero.clone() },
        .Add { e: out, attr: "entry/transfer", v: .Ref { e: pay } },
        .Add { e: out, attr: "entry/account", v: .Ref { e: bank } },
        .Add { e: out, attr: "entry/amount", v: less.clone() },
        .Add { e: bank, attr: "account/balance", v: less.clone() },
    ]
    try { let _ = db.transact(one_side)? } catch {
        // Refused, with nothing written:
        //   entity 3, transfer/sum: breaks Count: at least 2 must point here with entry/transfer, and 1 does
        //   entity 3, transfer/sum: 0 breaks Total: entry/amount of all that point here with entry/transfer adds up to -10
        firn.Error.Rejected { broken } => for b in broken { std.sys.Stdio.eprintln("entity ${b.e}, ${b.attr}: ${b.why}") },
        e => fail e,
    }
    one_side.append_move([
        .Add { e: into, attr: "entry/transfer", v: .Ref { e: pay } },
        .Add { e: into, attr: "entry/account", v: .Ref { e: ana } },
        .Add { e: into, attr: "entry/amount", v: ten.clone() },
        .Add { e: ana, attr: "account/balance", v: ten.clone() },
    ])
    let _ = db.transact(one_side)?   // Now it is taken.
}
```

| | Holds | A commit reads | `declare` reads |
|---|---|---|---|
| `Total { of, by }` | The value is what `of` adds up to for all who point here with `by`, and 0 if there are none | What it changes, and one total for each entity that this moves. A million old entries cost nothing | All that point to each entity with the total, a lookup for each |
| `Count { by, min, max }` | From `min` to `max` entities point here with `by` | For each entity whose pointers changed, `min` of them, or one more than `max` if it is given | The same, for all with the attribute |

- **You write the total, and firnDB refuses a wrong one.** Compute it from `db.now()`. It is a fact, so it can be read at once, has a past, and other rules
  can use it: `Range`, `Between` and `AtMost` make limits of it, and two `Total` on one value say that two sums are the same.
- **`by` must have the rule `Target` for the total,** and `declare` says so. Else somebody could point to an entity without a total, which nobody would check.
- An entity that points nowhere, or has no `of`, adds nothing. Use `Needs` if that is a mistake, as for `entry/amount` above.
- Sums are exact and have no largest number on the way. If the result doesn't fit a value, no value can be right, and the change is refused.
- That a project has at least one owner is `Needs { attr: "project/owner" }` if the project points to its owners, and `Count` if they point to it.
- A version of firnDB from before these rules refuses a file that has them.
