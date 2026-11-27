import random

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from items.crypto import decrypt_answer
from items.models import Item, PrivateDetail

from .models import Claim
from .services import notify, verify_answers


@login_required
def claim_item(request, item_pk):
    found_item = get_object_or_404(Item, pk=item_pk, kind=Item.KIND_FOUND)
    if found_item.reporter_id == request.user.id:
        raise PermissionDenied('You cannot claim an item you reported as found.')

    claim = Claim.objects.filter(found_item=found_item, claimant=request.user).order_by('-id').first()
    if claim and claim.is_locked():
        messages.error(request, 'You have used all 3 verification attempts for this item.')
        return render(request, 'claims/claim_locked.html', {'item': found_item})
    if claim and claim.status in ('PASSED', 'APPROVED', 'COMPLETED'):
        return render(request, 'claims/claim_status.html', {'item': found_item, 'claim': claim})

    details = list(found_item.private_details.all())
    labels = [(d.id, d.question_label) for d in details]
    random.shuffle(labels)

    lost_item_id = request.GET.get('lost_item') or request.POST.get('lost_item')
    lost_item = Item.objects.filter(pk=lost_item_id, kind=Item.KIND_LOST, reporter=request.user).first() if lost_item_id else None

    if request.method == 'POST':
        submitted = {str(d.id): request.POST.get(f'answer_{d.id}', '') for d in details}
        pairs = [(d, decrypt_answer(d.answer_encrypted)) for d in details]
        passed, correct, total, score = verify_answers(pairs, submitted)

        claim = claim or Claim.objects.create(found_item=found_item, claimant=request.user, lost_item=lost_item)
        claim.attempts += 1
        claim.score = score
        if passed:
            claim.status = 'PASSED'
            found_item.status = 'CLAIM_PENDING'
            found_item.save(update_fields=['status'])
            notify(found_item.reporter, f'A claim on {found_item.item_code} passed verification and awaits your review.')
        elif claim.attempts >= 3:
            claim.status = 'FAILED'
            notify(found_item.reporter, f'A claimant failed verification 3 times on {found_item.item_code}.')
        else:
            claim.status = 'SUBMITTED'
        claim.save()

        if passed:
            messages.success(request, f'Verified! {correct}/{total} answers matched. Security will review your claim.')
            return render(request, 'claims/claim_status.html', {'item': found_item, 'claim': claim})
        elif claim.status == 'FAILED':
            messages.error(request, 'Verification failed 3 times. This claim is now locked.')
            return render(request, 'claims/claim_locked.html', {'item': found_item})
        else:
            messages.warning(request, f'Only {correct}/{total} matched. Attempt {claim.attempts}/3. Try again.')

    return render(request, 'claims/claim_form.html', {
        'item': found_item,
        'labels': labels,
        'lost_item': lost_item,
        'attempts_left': 3 - (claim.attempts if claim else 0),
    })
