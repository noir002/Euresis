import difflib

from items.services import notify  # re-exported for convenience


def normalize(text):
    return ' '.join((text or '').strip().lower().split())


def answer_matches(expected, given):
    a, b = normalize(expected), normalize(given)
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def verify_answers(private_details, submitted):
    """private_details: list of PrivateDetail objects with decrypted answers already resolved.
    submitted: dict {private_detail_id: given_answer}
    Returns (passed: bool, correct_count: int, total: int, score: float).
    """
    total = len(private_details)
    correct = 0
    for detail, expected in private_details:
        given = submitted.get(str(detail.id), '')
        if answer_matches(expected, given):
            correct += 1
    score = correct / total if total else 0.0
    passed = correct >= 2 and score >= 0.6
    return passed, correct, total, score
