"""Offline paired analysis of cached trial results."""

import csv
import json
import random
from collections import defaultdict
from html import escape
from statistics import mean

from trial import OUT, SEED, D, exact_choices, read, save, words


def match(edges):
    by_word = defaultdict(list)
    for (i, w), rank in edges.items():
        by_word[w].append((rank, i))
    selected = {}
    for w in sorted(by_word, key=lambda w: (len(by_word[w]), min(by_word[w])[0], w)):
        for _, i in sorted(by_word[w]):
            if i not in selected:
                selected[i] = w
                break
    return selected


def interval(diff):
    rng = random.Random(SEED)
    boot = sorted(mean(rng.choices(diff, k=len(diff))) for _ in range(3000))
    return [round(v, 3) for v in (boot[75], boot[2924])]


def report():
    items = read(D / "panel.json")
    with OUT.with_name("pool.csv").open() as f:
        known = {r["lemma"] for r in csv.DictReader(f)}
    check = {}
    valid = {}
    malformed = []
    for i, r in enumerate(items):
        if not r["options"]:
            valid[i] = {}
            continue
        answer = read(D / f"W-{i:03}.json")
        check[i] = answer
        valid[i] = exact_choices(r, answer["answer"])
        if valid[i] is None:
            malformed.append(i)
            valid[i] = {}
    assignments = {}
    results = {}
    usable = {}
    for arm in "ABC":
        calls = [read(D / f"{arm}-{i:03}.json") for i in range(len(items))]
        edges = {
            (i, w): j for i, r in enumerate(items) for j, w in enumerate(r["arms"][arm])
        }
        passed = {k: v for k, v in edges.items() if k[1] in valid[k[0]]}
        initial = match(edges)
        final = match(passed)
        assignments[arm] = final
        usable[arm] = [
            int(any(w in valid[i] for w in r["arms"][arm])) for i, r in enumerate(items)
        ]
        metrics = {
            "requests": len(calls),
            "invalid": sum(words(c) is None for c in calls),
            "returned": sum(len(words(c) or []) for c in calls),
            "pairs": len(edges),
            "unique": len({w for _, w in edges}),
            "before": len(initial),
            "first_pass": sum(w in valid[i] for i, w in initial.items()),
            "confirmed_pairs": len(passed),
            "confirmed_words": len({w for _, w in passed}),
            "covered": sum(usable[arm]),
            "assigned": len(final),
            "novel": len(set(final.values()) - known),
            "cost": round(sum(c["cost"] for c in calls), 6),
            "seconds": round(mean(c["seconds"] for c in calls), 2),
        }
        print(arm, metrics)
        results[arm] = metrics
        with (D / f"final-{arm}.csv").open("w", encoding="utf8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["photo_id", "lemma", "gloss", "new_to_pool"])
            for i, w in sorted(final.items()):
                writer.writerow([items[i]["pid"], w, valid[i][w], int(w not in known)])
    for a, b in ("BA", "CA", "CB"):
        delta = [x - y for x, y in zip(usable[a], usable[b], strict=True)]
        results[a + b] = {
            "wins": delta.count(1),
            "losses": delta.count(-1),
            "coverage_delta_ci": interval(delta),
        }
        print(a + b, results[a + b])
    results["discarded_index_cost"] = round(
        sum(read(f)["cost"] for f in D.glob("V-*.json")), 6
    )
    results["verification"] = {
        "rejected_fields": sum(
            len(json.loads(v["answer"])) - len(valid[i])
            for i, v in check.items()
            if i not in malformed
        ),
        "requests": len(check),
        "invalid": malformed,
        "cost": round(sum(r["cost"] for r in check.values()), 6),
    }
    print(results["verification"])
    preview(items, valid, assignments)
    save(D / "summary.json", results)


def preview(items, valid, assignments):
    parts = [
        """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Lexiscape · 三组图词对照</title>
<style>
body{background:#171b1f;color:#f5f2ed;font:16px/1.5 system-ui;margin:3%}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:1em}
article{display:flex;padding:14px;background:#292f35;border-radius:12px;gap:16px}
img{width:34%;height:auto;align-self:start}b{color:#dabc88}small{color:#c3cbcc}
</style><h1>Lexiscape · 图词对照</h1>
<p>A 仅审核　B 自由生成　C 审核并补充</p>
<p>每行展示复核与组内去重后选中的词。横线表示未分配，括号内为复核前通过词典过滤的候选数。模型复核仍可能误判。</p><main>"""
    ]
    for i, item in enumerate(items):
        parts.append(
            f'<article><img loading="lazy" src="{escape(item["pid"])}.jpg"><div><small>#{i + 1:03}</small>'
        )
        for a in "ABC":
            word = assignments[a].get(i)
            label = escape(word + " · " + valid[i][word]) if word else "—"
            parts.append(
                f"<p><b>{a}</b> {label} <small>({len(item['arms'][a])})</small></p>"
            )
        parts.append("</div></article>")
    (D / "index.html").write_text("".join(parts) + "</main>", encoding="utf8")


if __name__ == "__main__":
    report()
