import random

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import verified_account_required
from items.models import Item

from .models import Claim
from .services import (
    MIN_HIDDEN_DETAILS_FOR_AUTO_VERIFY,
    can_claim,
    get_active_claim,
    start_claim,
    verify_and_record,
    withdraw_claim,
)


@login_required
@verified_account_required
def claim_item(request, item_code):
    found_item = get_object_or_404(Item, item_code=item_code, kind=Item.KIND_FOUND)
    if found_item.reporter_id == request.user.id:
        raise PermissionDenied("You cannot claim an item you reported as found.")

    claim = get_active_claim(found_item, request.user)
    if claim and claim.status == 'LOCKED':
        return render(request, 'claims/claim_locked.html', {'item': found_item})
    if claim and claim.status in ('PASSED', 'APPROVED', 'COMPLETED', 'REJECTED'):
        return render(request, 'claims/claim_status.html', {'item': found_item, 'claim': claim})

    if not can_claim(request.user, found_item):
        raise PermissionDenied('This item is no longer open to claims.')

    lost_item_id = request.GET.get('lost_item') or request.POST.get('lost_item')
    lost_item = Item.objects.filter(pk=lost_item_id, kind=Item.KIND_LOST, reporter=request.user).first() if lost_item_id else None

    if claim is None and found_item.private_details.count() < MIN_HIDDEN_DETAILS_FOR_AUTO_VERIFY:
        # No automated Q&A possible — hand straight to Security for an in-person check.
        claim = start_claim(found_item, request.user, lost_item=lost_item, note=request.POST.get('note', '')[:300])
        messages.info(request, "This item doesn't have enough hidden details for automatic verification — security will verify you in person.")
        return render(request, 'claims/claim_status.html', {'item': found_item, 'claim': claim})

    details = list(found_item.private_details.all())
    labels = [(d.id, d.question_label) for d in details]
    random.shuffle(labels)

    if request.method == 'POST':
        if claim is None:
            claim = start_claim(found_item, request.user, lost_item=lost_item, note=request.POST.get('note', '')[:300])

        submitted = {str(d.id): request.POST.get(f'answer_{d.id}', '') for d in details}
        passed, correct, total = verify_and_record(claim, submitted)

        if passed:
            messages.success(request, f'Verified! {correct}/{total} answers matched. Security will review your claim.')
            return render(request, 'claims/claim_status.html', {'item': found_item, 'claim': claim})
        elif claim.status == 'LOCKED':
            messages.error(request, 'Verification failed 3 times. This claim is now locked.')
            return render(request, 'claims/claim_locked.html', {'item': found_item})
        else:
            messages.warning(request, f'Only {correct}/{total} matched. Attempt {claim.attempts}/3. Try again.')

    return render(request, 'claims/claim_form.html', {
        'item': found_item,
        'claim': claim,
        'labels': labels,
        'lost_item': lost_item,
        'attempts_left': 3 - (claim.attempts if claim else 0),
    })


@login_required
def my_claims(request):
    claims = Claim.objects.filter(claimant=request.user).select_related('found_item').order_by('-created_at')
    return render(request, 'claims/my_claims.html', {'claims': claims})


@login_required
def withdraw(request, pk):
    claim = get_object_or_404(Claim, pk=pk, claimant=request.user)
    if request.method == 'POST':
        if withdraw_claim(claim):
            messages.success(request, 'Claim withdrawn.')
        else:
            messages.error(request, 'This claim can no longer be withdrawn.')
    return redirect('my_claims')
