"""Score summaries and answer counts for a single, immutable assessment."""
from collections import Counter

from .schema import topic_label


def percentage(points, possible):
    if not possible:
        return "—"
    return f"{100 * points / possible:.1f}".removesuffix(".0") + "%"


def performance(correct, total):
    ratio = correct / total if total else None
    if ratio is None:
        status, tone = "No responses", "empty"
    elif ratio >= 0.8:
        status, tone = "Strong", "strong"
    elif ratio >= 0.5:
        status, tone = "Needs practice", "practice"
    else:
        status, tone = "Needs revision", "revise"
    return dict(correct=correct, total=total, incorrect=total - correct,
                accuracy=percentage(correct, total), ratio=ratio, status=status, tone=tone)


def has_answers(attempt, size):
    answers = attempt.answers
    return (size > 0 and isinstance(answers, list) and len(answers) == size
            and all(a in ("A", "B", "C", "D") for a in answers))


def class_report(questions, attempts):
    size = len(questions)
    scores = [a.score for a in attempts]
    counts = [Counter() for _ in questions]
    detailed = 0
    for attempt in attempts:
        if has_answers(attempt, size):
            detailed += 1
            for counter, answer in zip(counts, attempt.answers):
                counter[answer] += 1

    rows, groups = [], {}
    for q, counter in zip(questions, counts):
        label = topic_label(q.get("topic"))
        group = groups.setdefault(label.casefold(), dict(name=label, size=0, correct=0))
        key = q["correct"]
        correct = counter[key]
        group["size"] += 1
        group["correct"] += correct
        options = dict(zip("ABCD", q["options"]))
        del counter[key]
        peak = max(counter.values(), default=0)
        common = [(a, options[a]) for a in "ABCD" if peak and counter[a] == peak]
        rows.append(dict(prompt=q["prompt"], topic=group["name"], key=key,
                         answer=options[key], common=common, peak=peak,
                         **performance(correct, detailed)))

    topics = []
    for group in groups.values():
        group.update(performance(group["correct"], detailed * group["size"]))
        topics.append(group)
    topics.sort(key=lambda t: (t["ratio"], t["name"].casefold()))
    classified = [t for t in topics if detailed and t["name"] != "General"]
    priorities = [t for t in classified if t["tone"] != "strong"][:3]
    return dict(
        detailed=detailed, questions=rows, topics=topics, priorities=priorities,
        all_strong=bool(classified) and not priorities,
        average=percentage(sum(scores), size * len(scores)),
        highest=percentage(max(scores), size) if scores else "—",
        lowest=percentage(min(scores), size) if scores else "—",
    )


def feedback(questions, attempt):
    size = len(questions)
    practice = {}
    if has_answers(attempt, size):
        labels = {}
        for q, answer in zip(questions, attempt.answers):
            label = topic_label(q.get("topic"))
            label = labels.setdefault(label.casefold(), label)
            if answer != q["correct"] and label != "General":
                practice.setdefault(label.casefold(), label)
    return dict(accuracy=percentage(attempt.score, size), incorrect=size - attempt.score,
                practice=list(practice.values()))
