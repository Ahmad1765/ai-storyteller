"""Parser attribution tests. Run: python webapp/test_parse.py"""
import core


def check(name, got, want):
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if not ok:
        print(f"      got : {got}")
        print(f"      want: {want}")
    return ok


def main():
    results = []

    # Bug #2: a thought tagged with "thought X" must be attributed to X, not narrator/Unknown.
    lines = core.parse_heuristic('"Very uncomfortable for the Dormouse," thought Alice.')
    speakers = [l.speaker for l in lines]
    results.append(check("thought attributes to thinker",
                         "Alice" in speakers and "Unknown" not in speakers, True))

    # other cognition verbs
    for verb in ("wondered", "mused", "realised", "realized", "remembered", "decided"):
        lines = core.parse_heuristic(f'"What now," {verb} Tom.')
        results.append(check(f"cognition verb: {verb}",
                             any(l.speaker == "Tom" for l in lines), True))

    # regression: ordinary speech attribution still works
    lines = core.parse_heuristic('"Hello there," said Mary.')
    results.append(check("said still works",
                         any(l.speaker == "Mary" for l in lines), True))

    # regression: pure narration stays narration
    lines = core.parse_heuristic("The sun set slowly over the hills.")
    results.append(check("narration stays narration",
                         all(l.speaker is None for l in lines), True))

    print(f"\n{sum(results)}/{len(results)} passed")
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
