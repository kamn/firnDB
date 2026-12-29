# Queries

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

## The same query many times

```rust
fn rename(mut db: firn.Db, names: Vec<str>) needs { std.sys.Clock, std.sys.Fs } fails { firn.Error } {
    let find = db.now().prepare("[:find ?u . :in $ ?n :where [?u :user/name ?n]]")?
    for n in names {
        let .Ref { e } = db.now().run(mut find, [.Text { s: n.clone() }])? else { continue }
        let _ = db.transact([.Add { e, attr: "user/name", v: .Text { s: "$n (old)" } }])?
    }
}
```

`run` answers as `q` does, but the query is read and checked only once. `q` does nearly the same by itself: it keeps the last 16 queries that a database was asked, by their exact text, so the
second time one lookup takes 2 microseconds and not 10. Put what changes into `:in` and not into the text, or it is another query each time. `prepare` is for more queries than that, and it saves
finding the text. Functions of your own go to `prepare`, as its second argument.

- It holds nothing of a database, so there can be changes between two runs, and `as_of(t)`, `since(t)`, `history()` or another database can run it too.
- If the schema, the kind of view or the rules in `%` are others than in the run before, it is checked and planned again.
- Where the best order of the lines depends on how many facts there are, that is estimated for each run, so a rare value doesn't decide how a frequent one is looked up.
- With `[:attribute value]` for an entity or a query in the query, only the reading is saved.
- A mistake is an error of `prepare`, at the same line. With `%`, a pattern or rows in `:in` it can be found only by `run`.

## Functions of your own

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

## Searching for words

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
