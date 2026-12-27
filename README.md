# firnDB

An immutable fact database in one file, written in Blood. Like Datomic, it keeps every fact that was ever true and
can show the database as it was at any transaction, and answers Datalog queries. Unlike Datomic, the rules of the data are in the file, and no
commit can skip them.

**This is version 0.0.x, on a pre-alpha language. Don't keep the only copy of anything in it.** Any version can change the code interface and the form of the file, and
nothing promises that it opens the files of the one before.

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

## In a terminal

Each release has `firn` for Linux (x86-64), macOS (Apple silicon) and Windows (x86-64, the least tested). To build it, take Blood 0.0.25:

```sh
blood build firn_cli.main --release -o ~/.local/bin/firn      # any folder that is in your PATH
firn create team.firn
firn declare team.firn '[{:name :user/name, :kind :text, :unique true}
                         {:name :task/owner, :kind :ref}
                         {:name :task/percent, :kind :int, :rules [[:range 0 100]]}]'
firn add team.firn '[{:db/id "ana", :user/name "Ana"} {:db/id "job", :task/owner "ana", :task/percent 40}]'
firn query team.firn '[:find ?t ?n :where [?t :task/owner ?u] [?u :user/name ?n]]'
firn show team.firn 2 --as-of 2026-12-25
firn backup team.firn copy.firn                               # also while others write
firn changes team.firn --after 1
```

`firn --help` has all commands, for [sessions](#sessions) and [parts](#taking-a-part-along) too.

- **Changes** are in the notation of Datomic: `[:db/add e :attr value]`, `[:db/retract e :attr value]`, `[:db/retract e :attr]` for all its values, `[:db/retractEntity e]`, or a map. `e` is
  a number, `[:user/name "Ana"]` with a unique attribute, or a text, which is the name of a new entity in this one text. All of it is saved, or nothing. What `show` gives can be changed and added again.
- **`declare` replaces all rules of an attribute that is there.** `firn schema` shows what there is, in the text that `declare` takes.
- **For programs**: `--json` for one line of JSON, also for errors. The exit code is 0, 1 if it was refused or failed, and 2 if the command makes no sense. Decimals, times, uuids and bytes are texts in JSON.
- A text can also be the name of a file, or `-` for standard input. An input of a query is EDN: `"Ana"`, `5`, `{:db/id 7}` for an entity, and `@rules.edn` for `%`.
- A session needs `--on team.firn` whenever it is used by itself. What it read and nothing was saved after yet is in `monday.firn.asked` beside it, so that a preview can tell what is outdated.
- If another command has the file, a command waits for up to 5 seconds.

In Blood the same texts are read by `db.read_changes(text)?`, `firn.read_attrs(text)?` and `firn.Cell.read(text)?`.

## Correct data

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

### Rules over several facts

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

## Queries

Datalog, in the notation of [Datomic](https://docs.datomic.com/query/query-data-reference.html) and
[Datahike](https://github.com/replikativ/datahike). `q` returns a `Cell`: nil, a value, a list or a map.

```rust
fn questions(db: firn.Db) needs { std.sys.Fs } fails { firn.Error } {
    let s = db.now()
    // Who has a task that is more than half done?
    let _names = s.q("[:find [?n ...] :in $ ?min :where [?t :task/percent ?p] [(> ?p ?min)] [?t :task/owner ?u] [?u :user/name ?n]]", [.Int { n: 50 }])?   // ["Ana"]
    // The history of one value: what, when, and whether it began or ended.
    let _log = db.history().q("[:find ?p ?when ?began :where [_ :task/percent ?p ?tx ?began] [?tx :db/txInstant ?when]]", [])?
    // Everyone above entity 3, with rules. A circle in the data is no problem.
    let up = "[[(up ?a ?b) [?a :user/boss ?b]] [(up ?a ?b) [?a :user/boss ?c] (up ?c ?b)]]"
    let _above = s.q("[:find [?b ...] :in $ % ?a :where (up ?a ?b)]", [.Text { s: up }, .Ref { e: 3 }])?
    // Your own rows as a second source, matched by position.
    let cities: firn.Cell = .List { items: [.List { items: [.Text { s: "Ana" }, .Text { s: "Rome" }] }] }
    let _where = s.q("[:find ?e ?city :in $ $$cities :where [?e :user/name ?n] [$$cities ?n ?city]]", [cities])?   // [[1 "Rome"]]
    // One entity as a map, and the tasks that point to it.
    let _ana = s.pull("[:user/name {:task/_owner [:task/percent]}]", 1)?   // {:user/name "Ana", :task/_owner [{:task/percent 90}]}
}
```

| Part | What there is |
|---|---|
| Clauses | `[e a v tx op]`, `[$rows ?x ?y ...]`, `not`, `not-join`, `or`, `or-join`, `and`, rules with recursion and required variables `[?x]`, `[?tx :db/txInstant ?when]` |
| Tests | `= != < <= > >=`, `even? odd? zero? pos? neg?`, `string? int? number? boolean? inst? uuid? bytes?`, `starts-with? ends-with? includes? blank?`, `re-find re-matches`, `missing?` |
| Functions | `+ - * / quot rem mod inc dec abs min max str count subs trim join split replace index-of lower-case upper-case name namespace parse-long parse-uuid first last nth re-find re-matches re-seq re-pattern ground identity tuple untuple get-else get-some`, `q` for a query in a query, and [functions of your own](#functions-of-your-own) |
| The schema | `[?a :db/ident ?name]`, `:db/valueType`, `:db/cardinality`, `:db/unique`, with the words of Datomic: `:db.type/long`, `:db.cardinality/many`, `:db.unique/value` |
| Words | `[(fulltext $ :a/b ?words) [[?e ?v ?tx ?score]]]`, for an attribute that [has them in its index](#searching-for-words) |
| Transactions | `[(tx-ids $ from to) [?tx ...]]`, `[(tx-data $ ?tx) [[?e ?a ?v ?tx ?began]]]`, from the database and not from a log |
| `:find` | `?x ?y`, `[?x ...]`, `[?x ?y]`, `?x .`, `(pull ?e [...])`, `count count-distinct sum min max avg median variance stddev distinct`, `(min n ?x)`, `(max n ?x)`, `(rand ?x)`, `(rand n ?x)`, `(sample n ?x)` |
| Other parts | `:in` with `$`, `$name`, `%`, values, `[?x ...]`, `[?x ?y]`, `[[?x ?y]]` and pull patterns; `:with`, `:keys`, `:strs`, `:syms`, `:order-by`, `:offset`, `:limit`, `:max-rows`, `:seed` |
| Pull | `*`, `:db/id`, `:a/_b` (backwards), nesting, `...` or a number for recursion, `:as`, `:default`, `:limit`, `:xform` |
| Time | `now()`, `as_of(t)`, `since(t)`, `history()`. `firn.q` asks several at once, and rows without a database |

Inputs never become query text, so an input can't change the query. In a Blood string, write `$$name` for `$name`.

`now()`, `as_of(t)`, `since(t)` and `history()` are views. They copy nothing and cost nothing to make, however old `t` is. The
compiler refuses to change the database while one is still used: keep `db.t()`, and ask for `as_of` of it afterwards.

A read needs the disk and can fail, so each one has `needs { std.sys.Fs } fails { firn.Error }`: a read that fails is an error
and never an empty answer, and the next one can work. `db.tx(t)` is what one transaction changed, read from its place in the file.

```rust
fn change(mut db: firn.Db, e: u64) -> bool needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    let t = db.t()
    let _ = db.transact([.Add { e, attr: "task/percent", v: .Int { n: 95 } }])?
    db.as_of(t).get(e, "task/percent")? == db.now().get(e, "task/percent")?   // false, if it was not 95 before
}
```

### Functions of your own

```rust
fn fifth(xs: [firn.Cell]) -> std.Result<firn.Cell, str> {
    if xs.len != 1 { return .Err { error: "takes one number" } }
    let .Int { n } = xs[0] else { return .Err { error: "takes a whole number, and got ${xs[0]}" } }
    .Ok { value: .Int { n: n / 5 } }
}

fn fifths(s: firn.State) -> firn.Cell needs { std.sys.Fs } fails { firn.Error } {
    let mine: Vec<firn.Func> = [firn.Func { name: "fifth", run: fifth }]
    let _one = s.pull("[[:task/percent :xform fifth]]", 1, mine)?
    s.q("[:find ?t ?v :where [?t :task/percent ?p] [(fifth ?p) ?v]]", [], mine)?
}
```

It gives a value, or `.Nil`, which drops the row, or says why it can't, which is an error with the line of the call. As a test,
`[(big? ?p)]`, it must give true or false. The same arguments must always give the same: how often it is called isn't fixed.
Each call counts for `:max-rows`, but one call that never ends isn't stopped. The names of firnDB's own functions are taken.
Blood has no functions with captures in a struct yet, so what it needs has to be an argument: `(tax ?price ?rate)`.
`:xform` gets the whole value: a list for an attribute with many, a map for a nested pull, and isn't called without a value.

### Searching for words

```rust
fn search(mut db: firn.Db) -> firn.Cell needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    let _ = db.declare([firn.Attr { name: "note/text", kind: .Text, fulltext: true }])?
    let _ = db.transact([
        .Add { e: 1, attr: "note/text", v: .Text { s: "Invoice for tea" } },
        .Add { e: 2, attr: "note/text", v: .Text { s: "The invoice of May, and the invoice of June" } },
        .Add { e: 3, attr: "note/text", v: .Text { s: "Tea" } },
    ])?
    // [[1 "Invoice for tea" 0.5773502691896257] [2 "The invoice of May, and the invoice of June" 0.4714045207910317]]
    db.now().q("[:find ?e ?v ?score :in $ ?words :where [(fulltext $ :note/text ?words) [[?e ?v ?tx ?score]]] :order-by [?score :desc] :limit 10]", [.Text { s: "invoice" }])?
}
```

`[[?e ?v ?tx ?score]]` can be shorter, and have `_`. It works in each view: `as_of(t)` finds what was there then, also from before the flag.

- **A text is found if it has all the words**, in any order. In Datomic, which gives the text to Lucene, one of them is enough: for that, write
  `(or-join [?e] [(fulltext $ :note/text "tea") [[?e]]] [(fulltext $ :note/text "coffee") [[?e]]])`.
- A word is a run of letters and digits, in lower case, in any script: `it's` is two words, and a Chinese or Japanese sentence without spaces is one.
  An accent counts, and one that is a character of its own splits the word. There are no word stems, no stop words and no search for a part of a word or for words next
  to each other. `*`, `"`, `AND` and `OR` in the question mean nothing special. A question without a word, or with more than 32 different ones, is an error.
- **The score** is the root of the word's share of the text, `sqrt(times it is there / words in the text)`, added up for all words
  asked. So 1.0 for one word is a text that is only that word. It depends on nothing but the text and the question: not on other texts, so a rare word doesn't count more than a
  common one. Equal scores come in the order of the rows.
- **The flag can come later.** `declare` then writes the words of all texts that are there, in the same little memory. It can't be taken
  back, and a file of format 1 can't have it. An older version of firnDB refuses a file with such an attribute, and
  calls it damaged, since it doesn't know better.
- The words are in the index by attribute, behind the facts, so what is said below about runs, crashes, `verify` and `reindex` is true for them too.

**What is stricter than in Datomic**

| | Datomic | firnDB |
|---|---|---|
| A value of the wrong kind | An empty answer, or in a `not` every row | An error with its line, also through rules, inputs and results of functions. A misspelt attribute too |
| A transaction number used as an entity | Fits | An error |
| Order of the clauses | Changes the speed, and what `/` sees | A plan picks the order, by how many facts there are. A filter written before a division protects it |
| nil as an input | Refused, or matches nothing | An error |
| `?x .` or `[?x ?y]` with several answers | Takes one of them | An error |
| A recursive rule or a cross product without end | Runs until a timeout or the memory is full | An error after `:max-rows` rows, 5,000,000 if not given. Each step counts the rows it finds, and then each answer, or if groups are counted on the way each row that brings a new group or a new value for `count-distinct` and the like. What a query with a single pattern only counts or adds up is free, however many facts that are, and only what it keeps counts. A rule that has to start again gets back what it spent, up to the limit once in all. Only the outer query can set it |
| `pull` | At most 1,000 values for each attribute | All, unless you give a `:limit` |
| The same query twice | Rows in any order | The same rows in the same order |

**What to know**

- An entity comes in as `.Ref`, not `.Int`. A keyword such as `:open` is the text `open`.
- `1.5`, `1.5M` and `10M` are decimals, and `#inst "2026-12-25"` or `#inst "2026-12-25T10:00:00.000Z"` is an instant.
  Answers show them as `1.5M` and `#inst "..."`.
- A whole number becomes a decimal where it stands in the query for the value of a decimal attribute, in arithmetic and in
  comparisons: `[?e :item/price 10]`, `(* ?price 3)`, `(> ?price 10)`. An input doesn't. 10 and 10M are still two values, so
  one variable can't be both.
- `/` of whole numbers is `quot`. `/` with a decimal is exact, or an error when it can't be: `(/ 1M 3)`.
- `(- ?t1 ?t2)` of two instants gives milliseconds, and `(+ ?t n)` and `(- ?t n)` give an instant.
- `sum` is exact. `avg`, `median`, `variance` and `stddev` give real numbers, the last two of the
  whole population.
- `+ - * /`, `min`, `max` and the comparisons take several arguments, as in Clojure: `(< 1 ?x 10)`, and
  `(!= ?a ?b ?c)` is true if they are not all equal. `(/ 5)` is an error.
- A pattern is `#"..."` or any text, also from an input. Patterns mean what they mean in Java: classes, `\d \w \s \b`,
  `^ $`, groups, `|`, repeats (greedy and lazy) and `(?i)`. What is left out, such as `\1` and `(?=...)`, is an error. The
  time grows with pattern times text and never explodes, and counts for `:max-rows`. A pattern has at most 10,000 steps, and
  `a{500}` has 500.
- `re-find` and `re-matches` alone are tests. With a variable after them they give the match, or a list with the groups,
  as `re-seq` does for each match. No match is nil, which drops the row. So does a variable for a group that took no part.
- `count` and `subs` count characters, which are Unicode code points: `(count "😀")` is 1, and 2 in Clojure. `subs` out of
  range is an error. `replace` takes a text to look for and no pattern.
- `split` is that of Java, for a text or a pattern: `(split "a,b,," ",")` is `["a" "b"]`, and a limit of -1 as the third argument
  keeps the empty ones. A pattern is only what is written as `#"..."`. A variable is a text.
- `parse-long`, `parse-uuid`, `index-of` and `namespace` give nil for none, which drops the row. `name` and `namespace` split the text of a
  keyword, such as an attribute `?a`, at its `/`.
- `rand` and `sample` take the same for the same query and facts, since the same query gives the same answer. For another choice, change
  `:seed 7`, a number in the query. `(rand n ?x)` can take one twice, and `(sample n ?x)` takes different ones.
- `#uuid "..."` is a uuid. `#bytes "00ff"` is bytes, which is not in Datomic's notation.
- An attribute is its name, as in `[?e ?a ?v]`, and not an entity. All that is unique is `:db.unique/value`. An attribute that you
  declare as `db/ident` comes before the one of the schema.
- `from` and `to` of `tx-ids` are numbers, instants or nil, and `to` isn't part of it. `tx-data` reads one transaction from its place in
  the file. It doesn't have its time, which is `:db/txInstant`, nor the attributes that it declared.
- An aggregate over no rows gives no row, so `(count ?x) .` is nil and not 0. Without an aggregate, `:with` keeps
  rows that look the same.
- Aggregates see each different row once: use `:with ?e` to add up the ages of people of the same age.
- `pull`, `get-else`, `missing?` and `[:user/email "..."]` need one value for each attribute, so on `history()` they
  are errors. On `since(t)`, `[:user/email "..."]` finds only an email that was recorded after `t`.
- In `s.q` the first `$` name is the database, and each other one takes a list of rows from the inputs. In `firn.q`
  a source is `.Now`, `.Past` or `.Rows`. A pattern can be shorter than the rows, but not longer than any of them.
- If all rows have one kind in a place, a value of another kind there is an error. Otherwise it matches by value, so
  there the number 5 is not entity 5. A list without rows matches nothing, whatever is asked.
- Rows have no attributes: `[$rows ?e :user/name ?n]`, lookup refs, `pull`, `get-else`, `get-some` and `missing?` on them are
  errors. For a value in the second place write the text `"open"`, not `:open`.
- `as_of(t)` knows only the attributes that were declared by then.
- A variable whose attribute is a variable too, as in `[?e ?a ?v]`, can have any kind, so there a value of another kind
  matches nothing.
- A name can stand only once in `:keys` and in a pull: use `:as` for the second one.
- `...` in a pull stops at an entity that is already on the path to it, and gives only its `:db/id`.
- A value that `str`, `tuple`, `join`, `replace` or a pattern makes has at most 1,000,000 bytes and parts.
- A pull stops with an error at a path of more than 1,000 entities.

## A file that survives

Facts never change, so the log *is* the database, and it is never written over. Only two small marks at the start are, and
indexes that nobody needs any more.

Facts are not all in memory. The last 10,000 are, and each commit that finds more than that (or 4 MB of values) there first
moves them to a **run**: sorted keys in the same file, by entity, by attribute and by transaction. A run takes in the ones
before it that are no larger, so there are few. A large merge is spread over several commits. The space of what a run took
in is free for later ones, but only when both marks at the start lead to the new list of runs, so after a crash the older
one still works. Reads go through a cache of 16 MB at most, which `db.set_cache(bytes)` changes. It has blocks as they are
in the file, each checked when it came from there. What is true now is apart from what ended, so a value that changed a million times is as quick to read as another one.

- **Commit:** write the frame, flush, write the older mark, flush. Only then does `transact` return. A run is written the same
  way, before the frame. If that fails, the commit isn't there, and the error is `Io`.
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
  memory, and older versions can still read it. It isn't converted. A new file is format 4, which older versions refuse. Formats 2 and 3 were trials, and are refused.
  The JSON in it isn't compressed, so `root()` isn't the same as in a new file with the same facts. `verify` reads such a file once more, and `reindex` leaves it as it is.

From TigerBeetle: assume that the disk lies, tell a torn write from damage, and test on a simulated disk
([how they do it](https://tigerbeetle.com/blog/2026-08-20-protocol-aware-dst)). What can't be had in one file is
their repair from other replicas: firnDB **finds** damage, and mends only what it can make again from the log. Keep backups.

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

## Tests

`blood test` takes about a minute. It cuts the power before and after each write and flush (also while recovering),
fails each write, flush and read, also where the space of old runs is used again, damages every byte of a file, writes indexes with mistakes in them, cuts the file at each length, and compares random
transactions, their refusals and every moment of the past with a simpler model, with room for so little in memory that nearly
each commit writes a run. Random queries, over facts and rows, with rules, `not` and aggregates, are compared with a second way of answering
that tries every value for every variable. Counts that need no rows are compared with the same counts from rows, and with a list of all facts.
Searches for words are compared with a look at all facts, in all views. Random sessions are compared with full copies, and merges with sets of facts. Sessions that go in and out of the file are compared with ones that never do. Parts are asked the same as the whole database, and may only say the same or that they don't know.

## Sessions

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

### Taking a part along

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

## Limits

- One process at a time, for reading too, except for `backup`, `changes_in`, and what sessions in files of their own read.
- A transaction has to fit in memory, and so does the answer of a query. Groups are counted while the facts are read if
  no row can come twice, so a million facts take no more than their groups. If one could, or for `median`, `variance` and
  `stddev`, the rows are kept: some 200 MB for a million. A `count` with one pattern, such as
  `[:find ?g (count ?e) :where [?e :a ?g]]`, makes no rows at all: it reads a million facts in some 15 ms, and only those of one
  value if that is given. With a `:limit` only the rows that it can leave are kept, if no row can come twice, there is
  no `pull`, and nothing is added up. The rest takes some 10 MB, for any number of facts.
- Each commit waits for two full flushes. Put many facts in one transaction. The commit that writes a run takes
  longer: mostly some 10 ms, and when it merges large runs up to about 0.2 s. From some 13 million facts on, a large merge
  does a twentieth in each of these commits, which takes longer.
- A lookup takes 5 to 25 microseconds with 2 million facts. In memory, as in format 1, it was 1 to 8.
- With 2 million facts `verify` takes 2 s and `reindex` 11 s, in some 15 MB of memory.
- 2 million small and regular facts take 68 MB, and took 118 MB in format 1. The log is 3 MB of that, and more if the facts
  are less alike. The rest stays below two and a half times what is in runs. A file never gets shorter.
- A commit of one fact has little to compress: it takes some 170 bytes in the log.
- A damaged run also stops the commits that would merge it, until `reindex`.
- `declare` checks all facts of the attributes that change, 0.3 s for a million. A `Total` takes longer, some 9 s if a million
  entities point to those that have one, in 8 MB of memory: declare it before the data. It takes at most 1,000 reasons to refuse.
- **Words cost.** Each different word of a text is one more key, and counts as a fact for what is in memory. A million titles of ten words take 385 MB, and 303 MB
  if they can't be searched. They load in 30 s instead of 12, in batches of 1,000. A commit of one title takes no longer. A flag that comes after the million takes
  22 s, in 10 MB of memory, and makes the file 2.4 times as long.
- **A search is quick if one of its words is rare**: below 0.1 ms for a word that 23 of a million titles have, and 1 ms or less if a
  common word is added. A word in 600,000 titles takes 1 s to count, since each text is read. The best ten of those take 1 s and 8 MB.
- A search reads all texts that an entity has or had under the attribute, not only those with the words.
- Should a later version know more letters than this one, `reindex` makes the words again.
- **You needn't put the lines of a query in a good order.** Before a query runs, firnDB estimates from a few blocks of the index how many facts each line has, and begins with
  the one that has the fewest. With 300,000 entities a query that took 315 ms with its lines in the wrong order takes 0.1 ms in any order. The estimate takes some
  0.02 to 0.05 ms, and nothing if a line names one entity. It can be wrong: it doesn't know what a rule will find, or which values come together. What can end a query
  with an error, such as a division, keeps its place, and so do the lines that run before it: whether there is an error never depends on how many facts there are.
- **A range reads only that part of the index**: `[?e :task/due ?d] [(< ?d ?until)]`, also with `<=`, `>`, `>=`, `=` and `starts-with?`. And `:order-by` with a `:limit`, `(max ?x)` or
  `(min ?x)` begins at the end of the index where the answer is, and stops when it has enough. With 300,000 entities the 10 last ones take 0.1 ms (95 ms if all are read), and 1% of a
  number's range 1 ms (64 ms). It works for whole numbers, instants and texts, in any order of the lines. Decimals aren't in the order of their size in the index, so all of them are read, as they
  are for the first or last ones if a line can end the query with an error. If the rows that fit are rare, firnDB gives up after a while and goes the usual way.
- Nothing can be erased, which matters for personal data.
- It can't tell if the whole file was replaced by an older copy. Compare `root()` with one kept elsewhere.

## License

[MIT](LICENSE)
