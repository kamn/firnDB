# Design: smaller files, and tidying as you go

**Status: built for 0.0.5, except `.Punch`. How it works now is in [storage.md](storage.md#a-small-file). This says why.** Numbers marked *measured* come from a 20.2 MB test file with 470,000 facts, on one Mac. *Simulated* means worked out from that file's real layout.

## Goal

A firnDB file should be small, and stay small, without making anybody wait for a long clean-up. What must stay true:

- A crash at any moment loses nothing that was saved.
- All history stays. Damage is still found.
- Reading while somebody writes still works, without locks.

## What you would see

| Setting | What it does |
|---|---|
| `.Off` | Leaves gaps, and uses them again later, as today |
| `.Punch` (not built) | Gives large gaps back to the disk. Nothing moves, and the file's listed length stays |
| `.Gradual { waste: 10, at_most: 1_000_000 }` (default) | After a save, if at least 10% of the file is gaps, moves up to 1 MB and shortens the file |

```rust
db.set_compact(.Gradual { waste: 10, at_most: 1_000_000 })
db.compact()?                            // until nothing is left to gain
db.compact(at_most: 200_000_000)?        // stops after 200 MB, and the next call goes on from there
```

```
firn compact team.firn
firn compact team.firn --at-most 200MB --waste 10
```

- **Not worth it means nothing happens**: below `waste`, or if less than 1 MB would be saved.
- **`at_most` counts bytes moved**, so a step takes about as long in a 5 GB file as in a 500 MB one. A piece can be cut anywhere, so the limit holds.
- `compact` says what it did: bytes moved, size before and after, and whether there is more to do.

## How it works

### 1. One table says where each piece of the file really is

Today an index says "this block is at byte 9,214,300 of the file". If the block moves, everything that points to it is wrong.

In the new format those positions stay as they are, but they no longer have to be places on the disk. One table for the whole file says "bytes 9,000,000 to 10,000,000 are really at 2,100,000". To move a piece: copy it, and change one line in the table. No index is rewritten, no hash changes, and the log needs no change of its own.

firnDB already reads sessions inside a file in this way (`File.parts` in `src/space.blood`). Three things need care:

- The last line of the table has no end, so an ordinary save adds to the file without touching the table. Only tidying writes it.
- A position that was given back is never used again. So it is neither log, nor index, nor free, and `verify` has to know that.
- The marks and the table itself have fixed places, which the table doesn't translate.

### 2. One step of tidying

1. Copy up to `at_most` bytes from the end of the file into gaps nearer the front, and write the new table there too.
2. Flush, so that all of that gets to the disk before a mark does.
3. Write both marks, one after the other, and flush.
4. Now nothing leads to the end of the file any more: cut it off. If the power fails before that, the table says how long the file was, so that who opens it knows what is left there.

Measured in firnDB: a save that also does this takes 8 to 11 ms, and one took 28. A plain one takes 3 to 4.

### 3. Compressed blocks

Each 4 KB block of an index is compressed with zstd before it is written, and kept unpacked in the cache. The hash is of what is on the disk. A block that doesn't get smaller is stored as it is.

Measured, with compressed blocks and `.Gradual` as the default:

| | 0.0.4 | 0.0.5 | SQLite |
|---|---|---|---|
| 470,000 facts | 20.2 MB | 6.8 MB | 7.8 MB with history |
| 9 million facts | 369 MB | 136 MB, and 232 right after loading | 128 MB without history |
| Loading the first, best of 3 | 1.43 s | 1.65 s | |
| Loading the second, once | 35 s | 42 s | |
| One city, 9 million facts, from the file | 14 ms | 24 ms | |
| Lookup, 9 million facts, from the file | 26 µs | 42 µs | |
| From memory | | the same | |

### 4. Punching holes

After an index was merged, gaps of 64 KB or more are given back to the disk: `F_PUNCHHOLE` on macOS, `fallocate` on Linux, `FSCTL_SET_ZERO_DATA` on Windows.

- Trial on the test file: 19.7 → 11.4 MB on disk in about 1 ms, no damage found, same answers *(measured, macOS only)*.
- Where the disk can't do it, firnDB goes on without it, and says nothing.
- It needs no new format, so it also works for files of today.
- Blood has no call for it that I found, so firnDB would call the system itself.
- Space that was given back can be gone when it is needed again, if the disk filled up meanwhile. Then a save fails cleanly, as on any full disk.

## What else has to change

| Part | Why |
|---|---|
| **Readers** (`open_to_read`) | Today the log never moves, so only indexes can give `Error.Moved`. Now reading history can too. Same remedy: `refresh`, and ask again |
| **`backup`** | It copies from front to back, and trusts that the log stays put. It has to notice a move and begin again. It should also write the copy without gaps |
| **`changes_in`** | Same as readers |
| **`verify`** | Checks the tables: no overlaps, nothing missing, nothing outside the file |
| **`reindex`, and opening a damaged file** | Next section |
| **Sessions inside** | Their pieces can move in the same way. Until that is built, tidying goes around them, and the file may stay longer |

### If the table is damaged

This is the main new risk. Today the log can be read from front to back even if everything else is lost.

1. The table is stored twice, apart from each other, as the list of sessions is today.
2. If both are lost, the file doesn't open, and it takes a backup. Both marks lead to the same table after a step, so the older one is no help. It is the same for the list of sessions.

## Old files

- Files of today open and work as before, and stay in their format. `punch` works on them.
- New files get the new format. Versions up to 0.0.4 refuse those, but the message is misleading: "not a firnDB file, or both of its marks are damaged". That can't be changed any more, so the release notes have to say it.
- `firn compact --upgrade` rewrites an old file into the new format: a new file is written beside it, checked, and then takes its place, as `erase` does. It needs room for both. It never happens by itself.

## Order of work

Each step is useful alone, and is checked before the next one begins.

1. **Compressed blocks (done), and the table.** One format change, not two: neither is released without the other. *Stop if* a lookup from the cache gets slower, or the test file doesn't come below 8 MB once the gaps are gone.
2. **`firn compact` and `db.compact`**, with `waste` and `at_most`.
3. **`.Gradual`** as the default: the same step, after a save. *Look again at the default if* loading many facts gets more than 10% slower. Tidying costs 3% there (9 million facts, 40.8 s and 39.8 without, side by side, once). The rest of the 15 to 20% is compression.
4. **`.Punch`**, for who wants the steadiest saves. It depends on nothing above.

How it is tested: the whole suite in all three modes; `crash.py`, with kills in the middle of moving, cutting and punching; readers and backups running while it tidies; damaged tables; the simulated disk with torn and lost writes; and the same questions, now and in the past, before and after.

## Left out on purpose

- Columns, history in time order, saves with their own date. Columns can come later as another kind of block. The other two would each change what is in the file, and deserve their own decision.
- Tidying in the background: firnDB has no thread of its own, and tidying after a save is easier to reason about.
- A setting for the 1 MB minimum.

## Decided

1. Tidying happens only after saves, or when somebody calls `compact`.
2. `.Gradual` is the default, so that the file itself gets shorter and not only what it takes on the disk. The price: a save that tidies takes about 11 ms and not 3.4.
3. Old files are upgraded only when asked. Until then `.Gradual` does nothing for them, since their log can't move.
