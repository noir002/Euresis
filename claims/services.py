"""Claim lifecycle and verification rules.

Verification never stores the raw submitted answer — only whether each question was
answered correctly (VerificationAnswer) — and the view layer never sees the decrypted
finder answers either; everything funnels through verify_and_record().
"""

import difflib

from django.utils import timezone

from core.crypto import decrypt_answer
from notifications.services import notify

from .models import Claim, VerificationAnswer

MAX_ATTEMPTS = 3
MIN_CORRECT = 2
MIN_RATIO = 0.6
ANSWER_MATCH_RATIO = 0.8
MIN_HIDDEN_DETAILS_FOR_AUTO_VERIFY = 2


def normalize(text):
    """Lowercase, strip, collapse whitespace, and drop punctuation."""
    cleaned = ''.join(ch for ch in (text or '').lower() if ch.isalnum() or ch.isspace())
    return ' '.join(cleaned.split())


def answer_matches(expected, given):
    a, b = normalize(expected), normalize(given)
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= ANSWER_MATCH_RATIO


def can_claim(user, found_item):
    if not user.is_authenticated:
        return False
    if found_item.reporter_id == user.id:
        return False
    return found_item.status in ('REPORTED', 'IN_CUSTODY', 'CLAIM_PENDING')


def get_active_claim(found_item, user):
    """The claimant's most recent claim on this item, if it's still "in play"
    (i.e. not one they already withdrew or that security already closed out)."""
    claim = Claim.objects.filter(found_item=found_item, claimant=user).order_by('-id').first()
    if claim and claim.status in ('WITHDRAWN',):
        return None
    return claim


def start_claim(found_item, user, lost_item=None, note=''):
    claim = Claim.objects.create(found_item=found_item, claimant=user, lost_item=lost_item, note=note)
    if found_item.private_details.count() < MIN_HIDDEN_DETAILS_FOR_AUTO_VERIFY:
        claim.verify_in_person = True
        claim.save(update_fields=['verify_in_person'])
        found_item.status = 'CLAIM_PENDING'
        found_item.save(update_fields=['status'])
        notify(
            found_item.reporter, f'A claim on {found_item.item_code} needs in-person verification by security.',
            subject=f'A claim on {found_item.item_code} needs your attention', template='new_claim',
        )
    return claim


def verify_and_record(claim, submitted):
    """Scores one verification attempt, records per-question correctness, and updates the
    claim's status. `submitted` is {private_detail_id: given_answer}. Returns (passed, correct, total).
    """
    found_item = claim.found_item
    details = list(found_item.private_details.all())
    total = len(details)
    correct = 0

    claim.verification_answers.all().delete()  # keep only the latest attempt's breakdown
    for detail in details:
        given = submitted.get(str(detail.id), '')
        expected = decrypt_answer(detail.answer_encrypted)
        is_correct = answer_matches(expected, given)
        VerificationAnswer.objects.create(claim=claim, private_detail=detail, is_correct=is_correct)
        if is_correct:
            correct += 1

    score = correct / total if total else 0.0
    passed = correct >= MIN_CORRECT and score >= MIN_RATIO

    claim.attempts += 1
    claim.score = score
    if passed:
        claim.status = 'PASSED'
        found_item.status = 'CLAIM_PENDING'
        found_item.save(update_fields=['status'])
        notify(
            found_item.reporter, f'A claim on {found_item.item_code} passed verification and awaits your review.',
            subject=f'A claim on {found_item.item_code} is ready for your review', template='new_claim',
        )
    elif claim.attempts >= MAX_ATTEMPTS:
        claim.status = 'LOCKED'
        notify(
            found_item.reporter, f'A claimant failed verification {MAX_ATTEMPTS} times on {found_item.item_code}.',
            subject=f'A claim on {found_item.item_code} is locked', template='new_claim',
        )
        _notify_security(found_item, 'A claim was locked after 3 failed verification attempts.')
    else:
        claim.status = 'FAILED'
    claim.save()
    return passed, correct, total


def _notify_security(found_item, message):
    from accounts.models import User
    for officer in User.objects.filter(groups__name='Security').distinct():
        notify(
            officer, f'{found_item.item_code}: {message}',
            subject=f'{found_item.item_code}: security attention needed', template='new_claim',
        )


def withdraw_claim(claim):
    if not claim.is_withdrawable():
        return False
    claim.status = 'WITHDRAWN'
    claim.save(update_fields=['status'])
    return True
