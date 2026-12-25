from collections import Counter, defaultdict


def verify(manifest, rows, copies=1, check_value=True):
    """Keep cardinality and content defects separate. One row can affect both."""
    expected = {item["id"]: item["value"] for item in manifest}
    if not expected or len(expected) != len(manifest):
        raise ValueError("Manifest identities must be unique.")
    counts = Counter()
    wrong = defaultdict(list)
    for row in rows:
        key = str(row[0])
        counts[key] += 1
        if (
            check_value
            and key in expected
            and (type(row[1]) is not int or row[1] != expected[key])
        ):
            wrong[key].append(str(row[1])[:60])
    missing = [k for k in expected if not counts[k]]
    unexpected = {k: n for k, n in counts.items() if k not in expected}
    duplicates = {k: counts[k] - copies for k in expected if counts[k] > copies}
    deficits = {k: copies - counts[k] for k in expected if counts[k] < copies}
    issues = []
    for key in sorted(set(unexpected) | set(duplicates) | set(deficits) | set(wrong)):
        issues.append(
            dict(
                id=key,
                expected=copies if key in expected else 0,
                actual=counts[key],
                wrong_values=wrong.get(key, []),
                expected_value=expected.get(key) if check_value else None,
            )
        )
    return dict(
        expected=len(expected) * copies,
        actual=sum(counts.values()),
        unique_observed=len(counts),
        unique_expected_seen=len(expected) - len(missing),
        duplicate_excess=sum(duplicates.values()),
        missing_events=len(missing),
        missing_effects=sum(deficits.values()),
        unexpected_effects=sum(unexpected.values()),
        wrong_values=sum(map(len, wrong.values())),
        issues=issues,
    )
