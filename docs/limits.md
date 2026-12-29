# Limits

- One writer at a time for each file. Any number can read it meanwhile: see [Many readers](storage.md#many-readers). In a terminal, a query in a session waits for its turn too.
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
- 9 million small and regular facts take 136 MB, and took 369 MB before 0.0.5. After much was saved at once the file can be longer for a while: right after those 9 million it had 232 MB, and
  each commit after that made it up to 1 MB shorter. See [A small file](storage.md#a-small-file).
- **What comes from the file has to be unpacked.** With 9 million facts, too many for memory, a question for some 100 entities takes 24 ms, and took 14 ms before 0.0.5. A lookup takes 42 µs, and took 26.
  What is in memory is as quick as before. Many facts are saved some 10 to 20% slower.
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
- **A query with many rows takes some more memory.** From 64 rows on, what it reads goes into tables of numbers: up to 500,000 facts, some 14 MB, and with more
  each row is looked up. It is freed when the query ends. A rule that calls itself keeps all goals of a round together. Sessions, parts, `history()` and rows that are given go one by one.
- **Attributes in memory are there as a whole.** A fact takes some 15 bytes if its value is a number or an entity, and some 40 with a text of ten letters. So with 32 MB, an attribute with more than
  some 2 million facts stays in the file, or 800,000 if its values are texts. The query that brings an attribute in waits for it: 3 to 9 ms with 50,000 entities, and some 60 to 150 ms with a million facts.
  While it comes in the process can take some 15 MB more than the limit. Sessions, parts and `history()` always read the file, and a reader starts anew after each `refresh` that found something.
- **Adding up millions of facts is slow.** A total per city that joins 200,000 tasks to their people takes some 6 ms. With 2 million tasks it takes some 10 s, and with 20 million minutes, because the tables above are
  full and each row is looked up. It also makes more than the 5 million rows that a query may have, so it ends with an error until you give it a higher `:max-rows`. Small questions stay quick: with 90 million facts a lookup takes
  below 0.1 ms, and the tasks of one city some 20 ms.
- **You needn't put the lines of a query in a good order.** Before a query runs, firnDB estimates from a few blocks of the index how many facts each line has, and begins with
  the one that has the fewest. With 300,000 entities a query that took 315 ms with its lines in the wrong order takes 0.1 ms in any order. The estimate takes some
  0.02 to 0.05 ms, and nothing if a line names one entity. It can be wrong: it doesn't know what a rule will find, or which values come together. What can end a query
  with an error, such as a division, keeps its place, and so do the lines that run before it: whether there is an error never depends on how many facts there are.
- **A range reads only that part of the index**: `[?e :task/due ?d] [(< ?d ?until)]`, also with `<=`, `>`, `>=`, `=` and `starts-with?`. And `:order-by` with a `:limit`, `(max ?x)` or
  `(min ?x)` begins at the end of the index where the answer is, and stops when it has enough. With 300,000 entities the 10 last ones take 0.1 ms (95 ms if all are read), and 1% of a
  number's range 1 ms (64 ms). It works for whole numbers, instants and texts, in any order of the lines. Decimals aren't in the order of their size in the index, so all of them are read, as they
  are for the first or last ones if a line can end the query with an error. If the rows that fit are rare, firnDB gives up after a while and goes the usual way.
- `erase` writes the whole file again: 3.5 s and 140 MB of memory with 900,000 facts. Nobody else can write it meanwhile. See [Erasing for good](storage.md#erasing-for-good).
- It can't tell if the whole file was replaced by an older copy. Compare `root()` with one kept elsewhere.
