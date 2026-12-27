---
title: Datalog Queries - Plan
type: feat
date: 2026-12-25
artifact_contract: ce-unified-plan/v1
artifact_readiness: implementation-ready
deepened: 2026-12-25
product_contract_source: ce-plan-bootstrap
execution: code
---

# Datalog Queries - Plan

## Goal Capsule

- **Objective:** A program can ask a firnDB database any question that Datomic's or Datahike's Datalog can express over the data firnDB holds, now or in the past, and gets either the right answer or an error, never a silently wrong or cut-off one.
- **Means:** An EDN text query, planned before any data is read and run over the in-memory state (KTD1, KTD3).
- **Authority:** Product Contract, then Planning Contract, then units. `README.md` states the product's stance: strict where Datomic is loose.
- **Stop conditions:** Stop if the file format would have to change, or if a crash or damage test in `src/firn_tests.blood` has to be weakened.
- **Execution profile:** One package, Blood 0.0.23, local repository without a remote.

---

## Product Contract

### Summary

Add `q` and `pull` to firnDB. Queries are written in the EDN syntax of Datomic and Datahike. They cover patterns over entity, attribute, value, transaction and operation, plus inputs, predicates, functions, negation, disjunction, recursive rules, aggregates, result shapes, ordering, and several databases in one query. A database can also be read as `since` and `history`, beside `as_of`.

### Problem Frame

firnDB stores facts and their history, but can only look up one entity or one exact value. Every join, count or walk through references is hand-written code over `facts` and `find`, and "who changed this, and when" can't be asked at all. The README lists the lack of a query language as a limit.

### Key Decisions

- **Datalog queries come before other features.** (session-settled: user-approved — chosen over deriving stored rules from Blood `where` types, or on-disk indexes, first: it was the recommended next step and the user chose it.) Governs R1.
- **Strict where Datomic is loose.** A question that can't be answered as asked is an error. This follows the README's stance on data. Governs R4, R5, R14, R17, R20.
- **Fixed built-in functions, no user code in queries.** It is the choice already made for data rules: queries end, and mean the same in each program. Governs R9.

### Requirements

**Language**

- R1. `q` takes a query as EDN text, in list form (`[:find ... :where ...]`) and map form (`{:find [...] :where [...]}`).
- R2. A data pattern has up to five positions, entity, attribute, value, transaction and operation, each a constant, a variable or `_`.
- R3. In the entity position, and in the value position of a reference attribute, a number or a lookup ref `[:attr value]` on a unique attribute names an entity. A lookup ref that matches nothing gives no rows.
- R4. A misspelt attribute, a constant of the wrong kind for its attribute, an unknown function or key, and a wrong number of arguments are errors, reported with the line of the query. So is a variable that must be of two different kinds, such as a transaction number used as an entity.
- R5. A variable that no clause can bind is an error, found before any data is read.
- R6. `:in` takes databases (`$`, `$name`), scalars, tuples, collections, relations, rule sets (`%`) and pull patterns. Values are passed as typed values and never become query text.
- R7. The order of clauses never changes an answer. An expression that can fail sees only rows that passed the clauses written before it, so a filter written first protects it.
- R8. The language has `not`, `not-join`, `or`, `or-join`, `and`.
- R9. Predicates: `=`, `!=`, `<`, `<=`, `>`, `>=`, `missing?`, `starts-with?`, `ends-with?`, `includes?`. Functions: `+`, `-`, `*`, `/` (as `quot`), `quot`, `rem`, `mod`, `inc`, `dec`, `str`, `lower-case`, `upper-case`, `ground`, `identity`, `tuple`, `untuple`, `get-else`, `get-some`.
- R10. Rules can have several definitions, call each other, recurse, and mark variables that must be bound.
- R11. A recursive rule over circular data ends with the complete answer.
- R12. A rule that depends on its own negation is an error.
- R13. `:max-rows` is one budget for the whole query, 5,000,000 if not given. Every row that a clause makes, every rule answer and every new rule call uses it, also inside `not` and nested queries. Going over it is an error, so no query runs without end.

**Results**

- R14. Find shapes: relation, `[?x ...]`, `[?x ?y]` and `?x .`. The last two are errors when more than one row matches, and are nil when none does.
- R15. `:keys`, `:strs` and `:syms` give maps. `:with` keeps rows apart for aggregates.
- R16. Aggregates: `count`, `count-distinct`, `sum`, `min`, `max`, `(min n ?x)`, `(max n ?x)`, `avg`, `median`, `variance`, `stddev`, `distinct`.
- R24. A query can run another one, `[(q [:find ...] $ ?x) [[?y]]]`, and so join or filter on an aggregate.
- R17. Integer overflow and division by zero are errors.
- R18. Results are sets in a fixed order, equal on each run. `:order-by`, `:offset` and `:limit` work as in Datahike, in that sequence.

**Pull**

- R19. `pull`, as a function and in `:find`, supports attributes, `*`, `:db/id`, reverse references, nested patterns, bounded and unbounded recursion, and the options `:as`, `:default` and `:limit`.
- R20. Pull returns every value unless the pattern has a `:limit`.

**Time**

- R21. `since(t)` holds the facts of now that began after `t`. `history()` holds each assertion and retraction. Both can be queried beside another database.
- R22. `[?tx :db/txInstant ?ms]` gives the time of a transaction.
- R23. `pull`, `get-else`, `get-some`, `missing?` and lookup refs on a history are errors, since "the value" and "the owner" have no meaning there. The direct lookups of `State` (`get`, `all`, `find`, `check_all`) can't be called on `since` or `history` at all.

### Acceptance Examples

- AE1. **Covers R4.** Given an attribute `user/name`, when a query uses `:user/nmae`, then `q` fails with the line and the name, and doesn't return an empty result.
- AE2. **Covers R11.** Given `a` manages `b` and `b` manages `a`, when a recursive rule asks for everyone under `a`, then the answer is `{a, b}` and the query ends.
- AE3. **Covers R7, R17.** Given `[?e :n ?n]`, `[?e :ok true]`, `[(/ 10 ?n) ?r]` in this order and an entity with `n = 0` that isn't `ok`, then the query succeeds.
- AE4. **Covers R21.** Given a name changed in transaction 3, when `[?e :user/name ?v ?tx ?op]` is asked of the history, then it has the old value as added in 2 and as removed in 3, and the new one as added in 3.
- AE5. **Covers R14.** Given two users, when `:find ?e .` matches both, then `q` fails.
- AE6. **Covers R15, R16.** Given two people of age 30, when `:find (sum ?age) .` runs without `:with`, then it is 30, and with `:with ?e` it is 60.

### Scope Boundaries

**Deferred to Follow-Up Work**

- `rand` and `sample`: they need a source of randomness and break R18.
- `:xform` in pull, and aggregates inside rule heads. R24 covers most uses of the latter.
- `fulltext`, `tx-ids` and `tx-data`. `history` answers what the last two do.
- A plan display such as Datahike's `explain`, and planning from data statistics.

**Outside this product**

- Calls to host code from a query (Java methods, Clojure functions).
- Component attributes and enum idents, which firnDB's schema doesn't have.

---

## Planning Contract

### Key Technical Decisions

- KTD1. **EDN text is the only query surface.** People and agents already know it from Datomic and Datahike, and examples carry over. A second surface of typed Blood values would double what has to be tested. R6 keeps it free of injection.
- KTD2. **One representation, `State`, for now, `as_of`, `since` and `history`.** `since` and `history` come wrapped in a public type without the direct lookups, so the compiler enforces that part of R23. `Fact` gains `t` and `add`; `State` gains transaction times, an index from attribute to entities, and a mark for history. The engine then has one source type. All of it is rebuilt from the log, so the file format stays the same.
- KTD3. **The query is planned before it runs, from which variables are bound.** The plan orders clauses by how many positions are bound, and nested clauses are planned with what is bound at their place. If no clause can go next, the query fails (R5). A rule is planned once for each pattern of bound and unbound arguments that calls can reach. A call whose pattern has no plan waits for other clauses to bind more. Without statistics a plan can be slow or go over R13's budget, but its answer is never wrong.
- KTD4. **A clause that can fail waits for every clause written before it.** Data patterns and tests that can't fail (`=`, `!=`, `missing?`) move freely. If an earlier clause still lacks a variable, the clauses that bind it run first. Only a clause that can't run without this one's own result is passed over. Rule calls, `not` and `or` that contain something that can fail, also through rules, wait in the same way. Otherwise the planner could move `/` ahead of the filter that protects it (R7).
- KTD5. **Rules are solved by tables of answers with resumed callers.** Each distinct call (rule plus its bound arguments) has a table. A caller stops at the call and is resumed there with each new answer once, so nothing is run twice. This ends on circular data (R11), and doesn't compute parts of a relation that nobody asked for. Running whole bodies again on each change would take cubic time on a chain. Bottom-up evaluation can't run rules that need an input.
- KTD6. **Negation is stratified.** A rule that reaches itself through `not` is refused when the query is planned (R12). A rule call inside `not` is solved to its end before its answer is used, and complete tables are kept for the rest of the query. Reading a half-filled table there would give wrong rows.
- KTD7. **What is local to `not` follows from the text, not from the order of evaluation.** A variable in `not` is shared if an input, `:find`, `:with`, the enclosing rule's head, or a clause outside any sibling `not` uses it. Otherwise it is local, even if a sibling `not` has the same name. A `not` runs once its shared variables are bound, and needs at least one. `or` requires the same variables in each branch.
- KTD8. **Results have one type, `Cell`:** nil, a stored value, a real number, a list or a map. Stored `Value` stays as it is. Real numbers come only from `avg`, `median`, `variance` and `stddev`, after the joins, so they never take part in equality.
- KTD9. **A keyword is its text without the colon.** firnDB has no keyword kind, so `:open` matches the stored text `open`, and a variable in the attribute position gets the attribute's name as text. Datahike binds the name as well.
- KTD10. **A transaction number is an integer and not a reference.** Entity and transaction numbers overlap in firnDB, so sharing one kind would join unrelated things. An entity given through `:in` is a `Ref`; an integer there is an error (R4). `:db/txInstant` is answered from the transaction times and isn't a stored attribute.
- KTD11. **`variance` and `stddev` are of the whole population.** The Datomic page doesn't define them; the README will.

### High-Level Technical Design

```mermaid
flowchart LR
  T[Query text] --> R[EDN reader<br/>src/edn.blood]
  R --> C[Compile: names, kinds,<br/>arity, variable slots]
  I[Databases and inputs] --> C
  C --> P[Plan: order clauses,<br/>find unbound variables,<br/>refuse unstratified rules]
  P --> E[Run clauses over rows]
  E <--> S[Rule tables and worklist]
  E <--> D[State indexes]
  E --> F[Group, aggregate, pull]
  F --> O[Shape, order, limit]
  O --> Q[Cell]
```

How a pattern reads the state, best first:

| Bound | Read |
|---|---|
| Entity | The facts of that entity |
| Attribute and value | The value index, then the facts of each entity |
| Attribute | The attribute index, then the facts of each entity |
| Nothing, or only value or transaction | Every fact |

How one rule call is solved (directional, not the implementation):

```text
run(body, step, rows):
  a pattern, test or function: rows = its result; go on with the next step
  a not:                       keep rows for which a complete solve of its body is empty
  a rule call k:               if tables[k] is new, start running the bodies of k
                               note the caller (body, next step, rows) on tables[k]
                               go on at the next step with rows joined to the answers so far
  the end:                     add rows to this call's table; for each new answer,
                               resume every noted caller with it
```

### Assumptions

- "Full" means the language of the Datomic query reference and pull pages, less the deferred list, plus `:order-by`, `:offset` and `:limit` from Datahike.
- Real queries are over data that fits in memory, as firnDB already requires.
- Several databases are given in a list apart from the other inputs, matched to the `$` names in the order of `:in`.

### Risks

| Risk | Answer |
|---|---|
| The planner or a join is subtly wrong | A brute-force evaluator in the tests, compared over random data, queries and rules (U7) |
| Blood 0.0.23 mishandles recursive enums as map keys | Tried first in U2 and U3; the fallback is a text key, as `State` has now |
| Deep nesting or a long recursive pull overflows the stack | A depth limit with an error in the reader (100) and in pull (1,000) |
| The new index slows commits | Sets changed in place, and a timing of 100,000 facts before and after (U1) |

### Sources

- Datomic query reference: https://docs.datomic.com/query/query-data-reference.html
- Datomic pull: https://docs.datomic.com/query/query-pull.html (the default limit of 1000 that R20 drops)
- Datomic filters: https://docs.datomic.com/time/filters.html
- Datahike documents: https://github.com/replikativ/datahike/tree/main/doc (rules that compute new values can run forever, hence R13)

---

## Implementation Units

### U1. Facts that know their transaction

- **Goal:** `State` can answer patterns over transaction and operation, for now, `as_of`, `since` and `history`.
- **Requirements:** R21, R22; KTD2.
- **Dependencies:** none.
- **Files:** `src/firn.blood`, `src/firn_tests.blood`.
- **Approach:** Add `t` and `add` to `Fact`. Keep entity sets in the value index and a new attribute index, changed in place. A history state only appends. Add `Db.since`, `Db.history`, and `Db.t_at(ms)` for the last transaction at or before a time, since Datomic's and Datahike's filters take a time as well. Undo of a refused transaction must bring back the old `t` of a fact.
- **Test scenarios:**
  - Covers AE4. A changed name shows three entries in the history, with the right transaction and operation.
  - A fact added again without change keeps its first transaction.
  - A refused transaction that removed a fact leaves it with its old `t`.
  - `since(t)` leaves out a fact from `t` and has one from `t + 1`; `since(0)` equals now.
  - `t_at` before the first transaction is 0, and at the exact time of one it includes that one.
  - After random transactions, the indexes equal those built again from the log.
- **Verification:** All earlier tests pass unweakened, and 100,000 facts load no slower than before within noise.

### U2. EDN reader

- **Goal:** Text becomes a tree with line numbers.
- **Requirements:** R1, R4; KTD1.
- **Dependencies:** none.
- **Files:** `src/edn.blood`, `src/query_tests.blood`.
- **Approach:** Read lists, vectors, maps, keywords, symbols, strings with escapes, integers, booleans, nil, comments and commas. Fractions, decimal numbers, sets and tagged values are errors that say so.
- **Test scenarios:**
  - Nested forms, comments and commas read as expected.
  - The least and greatest 64-bit integers read exactly, and one beyond is an error.
  - An unclosed bracket, a wrong closing bracket, an unclosed string and text after the end each give an error with the right line.
  - 10,000 opening brackets give an error and not a crash.
  - Random bytes never crash the reader.
- **Verification:** Every input gives a tree or an error.

### U3. Patterns, inputs and expressions

- **Goal:** Conjunctive queries with inputs, predicates and functions work over one or several databases.
- **Requirements:** R1 to R7 (without rule sets and pull patterns as inputs), R9, R13, R17, R22, R23; KTD3, KTD4, KTD8, KTD9, KTD10.
- **Dependencies:** U1, U2.
- **Files:** `src/query.blood`, `src/query_tests.blood`.
- **Approach:**
  1. Compile clauses to slots, checking names, kinds and arity.
  2. Plan the order.
  3. Run each clause over the rows so far.
  4. Return the rows of a plain `:find` in a fixed order.
- **Test scenarios:**
  - A join over a reference finds the tasks of a user by email.
  - The same variable twice in one pattern matches only equal values.
  - Covers AE1. A misspelt attribute fails with its line.
  - `[?e :task/percent "5"]` fails, because the attribute is an integer.
  - Covers AE3. A filter written before a division protects it, also when the filter needs a variable that a later pattern binds.
  - A transaction variable used as an entity is an error, and so is an integer input used as an entity.
  - An attribute name given through `:in` that isn't declared is an error.
  - `get-else`, `get-some`, `missing?` and a lookup ref on a history are errors.
  - `[(< ?a ?b)]` with `?b` never bound fails before any data is read.
  - Each input form binds; a tuple of the wrong length is an error; an input text with quotes and brackets matches as plain text.
  - A lookup ref finds its entity, one without a match gives no rows, and one on an attribute that isn't unique is an error.
  - One query joins now with `since`.
  - `:max-rows` stops a cross product with an error.
  - Each function and predicate has a case, and comparing a text with an integer by `<` is an error.
- **Verification:** The scenarios pass, and each permutation of a four-clause query without expressions that can fail gives the same answer.

### U4. Negation, disjunction and rules

- **Goal:** `not`, `not-join`, `or`, `or-join`, `and` and recursive rules work.
- **Requirements:** R6 (rule sets), R8, R10, R11, R12, R13; KTD3 to KTD7.
- **Dependencies:** U3.
- **Files:** `src/query.blood`, `src/query_tests.blood`.
- **Approach:** Nested clauses use the planner of U3 with the variables bound at their place. Rule bodies have their own slots.
- **Test scenarios:**
  - `not` removes rows, and a variable used only inside it is local.
  - Two sibling `not` clauses can use the same local name, and a `not` written before the clause that binds its shared variable waits for it.
  - A division inside a rule, and inside an `or`, is protected by a filter written before the call.
  - A rule whose body is only `[(< ?x ?y)]` can be called before the clause that binds `?y`.
  - A rule set passed through `:in %` is used; one with a mistake in a rule that isn't called is still an error.
  - `not` with no shared variable is an error; so are `or` branches with different variables.
  - `or-join` and `not-join` keep other variables local, even when an outer one has the same name.
  - Covers AE2. A circular chain ends with everyone in it.
  - Left-recursive, right-recursive and doubly recursive forms of one rule agree with a separate closure computation on random graphs.
  - Two rules that call each other give the right answer.
  - A rule that negates itself, also through another rule, is an error.
  - A rule that negates a different recursive rule uses that rule's complete answer.
  - A rule that counts up without end stops at `:max-rows`, also when it never gives an answer.
  - A rule with a required variable that isn't bound is an error, and so is an unknown rule or a wrong number of arguments.
- **Verification:** The scenarios pass, and a chain of 1,000 links is walked from one end in under two seconds, with the rule in left-recursive and in right-recursive form.

### U5. Aggregates and result shapes

- **Goal:** All find shapes, grouping, maps, ordering and paging.
- **Requirements:** R14 to R18, R24; KTD8, KTD11.
- **Dependencies:** U4.
- **Files:** `src/query.blood`, `src/query_tests.blood`.
- **Approach:** Take distinct rows over the find and `:with` variables, group by the plain variables, aggregate, then order, offset, limit and shape.
- **Test scenarios:**
  - Covers AE6. `sum` with and without `:with`.
  - Covers AE5. A scalar with two matches is an error, and with none is nil.
  - `min` and `max` of texts; `(max 2 ?x)` in falling order; `median` of an even count; `variance` of known numbers.
  - A sum beyond 64 bits is an error.
  - `:keys` with the wrong number of names is an error.
  - A nested query finds the users with more than three tasks.
  - `:order-by` two columns, one falling, then `:offset` and `:limit`; ordering by an aggregate through its column number.
- **Verification:** The scenarios pass and two runs give equal results.

### U6. Pull

- **Goal:** `State.pull` and `(pull ?e pattern)` in `:find`.
- **Requirements:** R6 (pull patterns), R19, R20, R23.
- **Dependencies:** U2, U5.
- **Files:** `src/pull.blood`, `src/query.blood`, `src/query_tests.blood`.
- **Approach:** Check the pattern against the schema first, then walk. An entity already on the path gives only its `:db/id`. A path longer than the depth limit is an error. A pattern can come from `:in`.
- **Test scenarios:**
  - `*`, a nested pattern, a reverse reference, `:as`, `:default` and `:limit` each have a case.
  - An attribute that the entity lacks is left out.
  - 1,500 values of one attribute all come back.
  - `{:person/friend 2}` stops after two steps; `{:person/friend ...}` ends on a circle, and is an error on a chain beyond the depth limit.
  - A misspelt attribute in a nested pattern is an error, even when no entity reaches it.
  - Pull on a history, and on a variable that isn't an entity, are errors.
- **Verification:** The scenarios pass.

### U7. Proof and guide

- **Goal:** Evidence that the engine is right, and a guide to use it.
- **Requirements:** R7, R10, R11, R12, R18.
- **Dependencies:** U4, U5, U6.
- **Files:** `src/query_tests.blood`, `README.md`.
- **Approach:** Write a brute-force evaluator in the tests that tries every assignment of the values present, and shares no code with the planner or the joins. Compare it with `q` on random small databases and random queries made of patterns, predicates, `not`, `or` and rules, with rules solved by naive repetition until nothing changes. In the README, replace the "no query language" limit with a guide, a table of differences from Datomic, and the limits that remain. These include that a lookup ref on `since` only finds an owner recorded after `t`, and that a query on `as_of` knows only the attributes declared by then.
- **Execution note:** Plant one bug at a time in throwaway copies (planner order, unification, stratification, table wake-up, `:with`, undo of `t`) and confirm that a test fails for each.
- **Test scenarios:**
  - Random queries agree with the brute-force evaluator, on now and on history.
  - Shuffled clauses of random queries give equal answers, for queries without expressions that can fail.
  - The README's query example compiles and gives the shown result.
- **Verification:** Each planted bug is caught.

---

## Verification Contract

| Gate | Command | Passes when |
|---|---|---|
| Tests | `blood test --engine native` | All pass, with the crash and damage tests unweakened |
| Types and ownership | `blood check` | `ok` |
| Lint | `blood lint` | No findings |
| Planted bugs | U7 execution note | Each one fails a test |
| Speed | A timing program outside the repository | Loading 100,000 facts isn't slower beyond noise; a lookup by unique value doesn't grow with the database |

`blood` isn't on the PATH of this machine. The binary is in the project `blood-money`, two folders above this repository's root and not beside it, under `.tools/blood/bin`.

---

## Definition of Done

- R1 to R24 each have a test that fails without them.
- All gates of the Verification Contract pass.
- The README has the guide, the differences from Datomic and the remaining limits.
- The file format is unchanged: a file made by the version before opens.
- No code of abandoned attempts, debug output or unused function is left.
