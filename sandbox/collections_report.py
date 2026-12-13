"""Small reproducible reporting defect with synthetic payment retries."""

PAYMENTS = [
    ("TX-101", "settled", 1200),
    ("TX-102", "pending", 300),
    ("TX-103", "settled", 800),
    ("TX-103", "settled", 800),
]


def dashboard(rows):
    return sum(amount for _, _, amount in rows)


def attempted_fix(rows):
    return sum(amount for _, state, amount in rows if state == "settled")


def reconciled(rows):
    # The sandbox replays identical settlement events with stable IDs.
    return sum(
        {key: amount for key, state, amount in rows if state == "settled"}.values()
    )


def investigate():
    expected = reconciled(PAYMENTS)
    return {
        "transactions": PAYMENTS,
        "dashboard": dashboard(PAYMENTS),
        "expected": expected,
        "settled_only": attempted_fix(PAYMENTS),
        "test_passed": attempted_fix(PAYMENTS) == expected,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(investigate(), indent=2))
