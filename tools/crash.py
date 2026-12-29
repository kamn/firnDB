"""Kills `firn` while it writes, again and again, and looks at what is left.

    python3 tools/crash.py path/to/firn [seconds] [seed]

What a command said it saved must be there. What it didn't get to say is there as a whole, or not at all. This is about a program that dies: when the
power goes, the disk can lose more, and the tests in src/ do that with a disk that isn't real.
"""
import json, os, random, statistics, subprocess, sys, tempfile, threading, time

FIRN = os.path.abspath(sys.argv[1])
SECONDS = float(sys.argv[2]) if len(sys.argv) > 2 else 60
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else random.randrange(10**6)
ATTRS = "[{:name :batch, :kind :int} {:name :size, :kind :int} {:name :text, :kind :text}]"
total = dict(kills=0, died=0, saved=0, kept=0, merged=0, copied=0, checks=0, read=0, erased=0, compacted=0)
wrong, lock = [], threading.Lock()


def firn(*args):
    r = subprocess.run([FIRN, *args], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise AssertionError(f"firn {' '.join(a[:80] for a in args)}: exit {r.returncode}: {r.stdout[-300:]}{r.stderr[-300:]}")
    return r.stdout


def killed(after, *args):
    """Whether it said that it was done before it was killed, and how long it ran."""
    began = time.perf_counter()
    p = subprocess.Popen([FIRN, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    try:
        out, err = p.communicate(timeout=after)
        if p.returncode != 0:
            raise AssertionError(f"firn {args[0]} failed by itself: {err[-300:]}")
        return True, time.perf_counter() - began
    except subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
        # The answer comes after the save, so who has it can rely on it.
        return out.endswith(b"\n"), None


def batches(file, on=()):
    """Which batches are there. Each has as many facts as it says, or it is half of one."""
    rows = json.loads(firn("query", file, "[:find ?b ?n (count ?t) :where [?h :size ?n] [?h :batch ?b] [?e :batch ?b] [?e :text ?t]]", "--json", *on))
    lone = json.loads(firn("query", file, "[:find [?b ...] :where [?e :batch ?b] (not-join [?b] [?h :batch ?b] [?h :size _])]", "--json", *on))
    for b, n, found in rows:
        assert n == found, f"batch {b} has {found} of its {n} texts"
    assert not lone, f"half of batch {lone}"
    return {r[0] for r in rows}


class Reader(threading.Thread):
    """Reads `file` all the time while something writes it, or dies there. Nobody waits, and each answer is one moment."""
    def __init__(self, file, must, new):
        super().__init__()
        self.file, self.must, self.new, self.stop, self.wrong, self.n = file, must, new, False, None, 0

    def run(self):
        try:
            while not self.stop:
                there = batches(self.file)
                assert self.must <= there <= self.must | {self.new}, f"a reader saw {sorted(there ^ self.must)} too much or too little"
                self.n += 1
        except Exception as e:
            self.wrong = e

    def done(self):
        self.stop = True
        self.join()
        if self.wrong:
            raise self.wrong
        return self.n


def work(me, until):
    r = random.Random(f"{SEED} {me}")
    with tempfile.TemporaryDirectory() as d:
        round_, n_batch = 0, 0
        while time.time() < until and not wrong:
            round_ += 1
            main = os.path.join(d, f"{round_}.firn")
            firn("create", main)
            firn("declare", main, ATTRS)
            must, took = set(), {}
            for step in range(60):
                if time.time() >= until:
                    break
                n_batch += 1
                # Small ones are quick, and large ones make the runs of the index and merge them.
                n = r.choice([1, 3, 20, 400, 3000])
                changes = os.path.join(d, "changes.edn")
                pad = "x" * r.choice([5, 60])
                with open(changes, "w") as f:
                    f.write(f'[{{:db/id "h", :batch {n_batch}, :size {n}}}' + "".join(f' {{:db/id "e{i}", :batch {n_batch}, :text "{pad} {n_batch} {i}"}}' for i in range(n)) + "]")
                usual = took.setdefault(n, [])
                after = r.uniform(0, 1.15 * statistics.median(usual)) if len(usual) > 1 else None
                reader = Reader(main, must, n_batch) if step % 3 == 0 else None
                if reader:
                    reader.start()
                said, ran = killed(after, "add", main, changes)
                read = reader.done() if reader else 0
                if ran:
                    usual.append(ran)
                there = batches(main)
                lost = must - there
                assert not lost, f"batches {sorted(lost)} were saved and are gone"
                assert not said or n_batch in there, f"batch {n_batch} was said to be saved and isn't there"
                assert there <= must | {n_batch}, f"batches {sorted(there - must)} came from nowhere"
                with lock:
                    total["read"] += read
                    total["kills"] += after is not None
                    total["died"] += ran is None
                    total["saved"] += said
                    total["kept"] += n_batch in there and not said
                must = there
                if step % 4 == 3:
                    # Everything moves while somebody reads, and that can be cut off at any time.
                    reader = Reader(main, must, n_batch)
                    reader.start()
                    done, _ = killed(r.choice([r.uniform(0, 0.03), 60]), "compact", main)
                    read = reader.done()
                    assert batches(main) == must, "a compact changed what is there"
                    firn("check", main)
                    with lock:
                        total["read"] += read
                        total["compacted"] += done
                if step % 10 == 9:
                    copy = os.path.join(d, "copy.firn")
                    if os.path.exists(copy):
                        os.remove(copy)
                    done, _ = killed(r.uniform(0, 0.06), "backup", main, copy)
                    if os.path.exists(copy):
                        assert batches(copy) == must, "a backup that is there is not a whole one"
                    assert not done or os.path.exists(copy), "a backup was said to be made and isn't there"
                    firn("check", main)
                    with lock:
                        total["copied"] += 1
                        total["checks"] += 1
                if step % 6 == 5:
                    # One goes for good, and may be killed, while others save. A save into the file that was replaced would be lost.
                    gone = r.choice(sorted(must))
                    who = json.loads(firn("query", main, f"[:find [?e ...] :where [?e :batch {gone}]]", "--json"))
                    if len(who) < 500:
                        more = [n_batch + 1, n_batch + 2, n_batch + 3]
                        n_batch += 3
                        failed = []

                        def save(b):
                            try:
                                firn("add", main, f'[{{:db/id "h", :batch {b}, :size 1}} {{:db/id "e", :batch {b}, :text "s"}}]')
                            except AssertionError as e:
                                failed.append(e)
                        savers = [threading.Thread(target=save, args=(b,)) for b in more]
                        for s in savers: s.start()
                        done, _ = killed(r.choice([r.uniform(0, 0.15), 60]), "erase", main, *map(str, who), "--yes")
                        for s in savers: s.join()
                        assert not failed, failed[0]
                        there = batches(main)
                        assert there - {gone} == (must | set(more)) - {gone}, f"after an erase {sorted((must | set(more)) ^ there)} differ, and {gone} should go"
                        assert not done or gone not in there, "what was said to be erased is there"
                        firn("check", main)
                        must = there
                        with lock:
                            total["erased"] += gone not in there
                if step % 15 == 14:
                    # Work in a session, and a merge that is killed. Then the merge once more.
                    name = os.path.join(d, f"{round_}-{step}.firn")
                    firn("start", name, "--on", main)
                    n_batch += 1
                    firn("add", name, f'[{{:db/id "h", :batch {n_batch}, :size 1}} {{:db/id "e", :batch {n_batch}, :text "s"}}]', "--on", main)
                    done, _ = killed(r.uniform(0, 0.06), "merge", main, name)
                    there = batches(main)
                    assert there - {n_batch} == must and (not done or n_batch in there), "a merge that was killed left something else"
                    if n_batch not in there:
                        firn("merge", main, name)
                        assert batches(main) == must | {n_batch}, "a merge after one that was killed didn't bring all"
                    must.add(n_batch)
                    with lock:
                        total["merged"] += 1
            firn("check", main)


def guarded(me, until):
    try:
        work(me, until)
    except Exception as e:
        with lock:
            wrong.append(f"worker {me}: {type(e).__name__}: {e}")


print(f"seed {SEED}")
threads = [threading.Thread(target=guarded, args=(i, time.time() + SECONDS)) for i in range(max(2, (os.cpu_count() or 2) * 2 // 3))]
for t in threads: t.start()
for t in threads: t.join()
print(", ".join(f"{k} {v}" for k, v in total.items()))
if wrong:
    sys.exit("\n".join(wrong))
# A run that hits nothing proves nothing.
if total["died"] < 10 or total["kept"] < 1:
    sys.exit("too few of them died at the right time")
