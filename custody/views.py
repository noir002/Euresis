from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.decorators import security_required
from claims.models import Claim
from claims.services import notify
from core.services import log_action
from items.models import Item
from matching.models import MatchSuggestion

from .forms import CustodyLogForm, DisposalForm, HandoverCompleteForm
from .models import CustodyRecord, DisposalRecord, Handover
from .services import send_otp, verify_otp


@login_required
@security_required
def custody_list(request):
    items = Item.objects.filter(kind=Item.KIND_FOUND, status='REPORTED').select_related('category', 'location').order_by('created_at')
    return render(request, 'custody/custody_list.html', {'items': items})


@login_required
@security_required
def match_review(request):
    matches = (
        MatchSuggestion.objects.filter(dismissed=False, score__gte=settings.MATCH_THRESHOLD)
        .select_related('lost_item', 'found_item').order_by('-score')
    )
    return render(request, 'custody/match_review.html', {
        'matches': matches,
        'threshold_pct': round(settings.MATCH_THRESHOLD * 100),
    })


@login_required
@security_required
def custody_log(request, item_pk):
    item = get_object_or_404(Item, pk=item_pk, kind=Item.KIND_FOUND)
    if request.method == 'POST':
        form = CustodyLogForm(request.POST)
        if form.is_valid():
            CustodyRecord.objects.create(
                item=item,
                from_holder=item.reporter.get_username(),
                to_holder='Security custody',
                shelf_location=form.cleaned_data['shelf_location'],
                actor=request.user,
            )
            item.status = 'IN_CUSTODY'
            item.save(update_fields=['status'])
            log_action(request.user, 'custody_log', target_type='Item', target_id=item.item_code, details=f'Shelf: {form.cleaned_data["shelf_location"]}')
            messages.success(request, f'{item.item_code} logged into custody.')
            return redirect('custody:custody_list')
    else:
        form = CustodyLogForm()
    return render(request, 'custody/custody_log.html', {'item': item, 'form': form})


REVIEWABLE_Q = Q(status='PASSED') | Q(status='SUBMITTED', verify_in_person=True)


@login_required
@security_required
def claims_review(request):
    items_with_claims = (
        Item.objects.filter(kind=Item.KIND_FOUND)
        .filter(Q(claims__status='PASSED') | Q(claims__status='SUBMITTED', claims__verify_in_person=True))
        .distinct()
        .prefetch_related('claims')
    )
    groups = []
    for item in items_with_claims:
        claims = (
            item.claims.filter(REVIEWABLE_Q)
            .select_related('claimant')
            .prefetch_related('verification_answers__private_detail')
            .order_by('-score')
        )
        groups.append((item, claims))
    return render(request, 'custody/claims_review.html', {'groups': groups})


@login_required
@security_required
def claim_decide(request, claim_pk, decision):
    if request.method != 'POST' or decision not in ('approve', 'reject'):
        messages.error(request, 'Invalid request.')
        return redirect('custody:claims_review')
    claim = get_object_or_404(Claim, pk=claim_pk)
    reason = request.POST.get('reason', '').strip()
    now = timezone.now()

    if decision == 'approve':
        try:
            with transaction.atomic():
                # select_for_update() makes a concurrent approval wait here on Postgres; the
                # UniqueConstraint below is what actually guarantees correctness everywhere,
                # including SQLite, where select_for_update() is a documented no-op.
                item = Item.objects.select_for_update().get(pk=claim.found_item_id)
                updated = Claim.objects.filter(pk=claim.pk).filter(REVIEWABLE_Q).update(
                    status='APPROVED', decided_by=request.user, decided_at=now,
                )
                if not updated:
                    messages.error(request, 'This claim was already decided.')
                    return redirect('custody:claims_review')
                claim.refresh_from_db()

                siblings = list(Claim.objects.filter(found_item=item).filter(REVIEWABLE_Q).exclude(pk=claim.pk))
                for other in siblings:
                    other.status = 'REJECTED'
                    other.decided_by = request.user
                    other.decided_at = now
                    other.reject_reason = 'Another claim was approved.'
                    other.save(update_fields=['status', 'decided_by', 'decided_at', 'reject_reason'])
                    notify(other.claimant, f'Your claim on {item.item_code} was rejected by security.')
        except IntegrityError:
            messages.error(request, 'Another officer already approved a different claim on this item.')
            return redirect('custody:claims_review')

        notify(claim.claimant, f'Your claim on {item.item_code} was approved! Visit security for handover.')
        log_action(request.user, 'claim_approve', target_type='Item', target_id=item.item_code, details=f'Claim #{claim.pk}')
    else:
        with transaction.atomic():
            claim.status = 'REJECTED'
            claim.decided_by = request.user
            claim.decided_at = now
            claim.reject_reason = reason
            claim.save(update_fields=['status', 'decided_by', 'decided_at', 'reject_reason'])
        notify(claim.claimant, f'Your claim on {claim.found_item.item_code} was rejected by security.' + (f' Reason: {reason}' if reason else ''))
        log_action(request.user, 'claim_reject', target_type='Item', target_id=claim.found_item.item_code, details=f'Claim #{claim.pk} ({reason})')

    messages.success(request, f'Claim #{claim.pk} {decision}d.')
    return redirect('custody:claims_review')


@login_required
@security_required
def handover_list(request):
    claims = Claim.objects.filter(status='APPROVED').select_related('found_item', 'claimant')
    return render(request, 'custody/handover_list.html', {'claims': claims})


@login_required
@security_required
def handover_detail(request, claim_pk):
    claim = get_object_or_404(Claim, pk=claim_pk, status='APPROVED')
    handover, _ = Handover.objects.get_or_create(claim=claim, defaults={'officer': request.user})

    if request.method == 'POST':
        if 'send_otp' in request.POST:
            send_otp(handover, claim.claimant.email)
            messages.success(request, 'OTP sent to the claimant (check console log in dev).')
            return redirect('custody:handover_detail', claim_pk=claim.pk)

        form = HandoverCompleteForm(request.POST, request.FILES)
        if form.is_valid():
            if not verify_otp(handover, form.cleaned_data['otp']):
                messages.error(request, 'Invalid or expired OTP.')
            else:
                handover.officer = request.user
                handover.id_checked = form.cleaned_data['id_checked']
                handover.proof_photo = form.cleaned_data['proof_photo']
                handover.completed_at = timezone.now()
                handover.save()

                item = claim.found_item
                item.status = 'HANDED_OVER'
                item.save(update_fields=['status'])
                claim.status = 'COMPLETED'
                claim.save(update_fields=['status'])
                if claim.lost_item_id:
                    claim.lost_item.status = 'RESOLVED'
                    claim.lost_item.save(update_fields=['status'])

                CustodyRecord.objects.create(
                    item=item,
                    from_holder='Security custody',
                    to_holder=claim.claimant.get_username(),
                    shelf_location='',
                    actor=request.user,
                )
                log_action(request.user, 'handover_complete', target_type='Item', target_id=item.item_code, details=f'Claim #{claim.pk}')
                notify(claim.claimant, f'Handover for {item.item_code} is complete. Thank you!')
                messages.success(request, 'Handover completed.')
                return redirect('custody:handover_receipt', claim_pk=claim.pk)
    else:
        form = HandoverCompleteForm()

    return render(request, 'custody/handover_detail.html', {'claim': claim, 'handover': handover, 'form': form})


@login_required
@security_required
def handover_receipt(request, claim_pk):
    claim = get_object_or_404(Claim, pk=claim_pk, status='COMPLETED')
    handover = get_object_or_404(Handover, claim=claim)
    return render(request, 'custody/handover_receipt.html', {'claim': claim, 'handover': handover})


@login_required
@security_required
def disposal_list(request):
    now = timezone.now()
    open_claim_q = Q(claims__status__in=['SUBMITTED', 'PASSED', 'APPROVED'])
    candidates = (
        Item.objects.filter(kind=Item.KIND_FOUND)
        .exclude(status__in=['HANDED_OVER', 'DISPOSED'])
        .exclude(open_claim_q)
        .select_related('category')
        .distinct()
    )
    due = [item for item in candidates if item.category and (now - item.created_at).days >= item.category.retention_days]
    return render(request, 'custody/disposal_list.html', {'items': due})


@login_required
@security_required
def disposal_record(request, item_pk):
    item = get_object_or_404(Item, pk=item_pk, kind=Item.KIND_FOUND)
    if request.method == 'POST':
        form = DisposalForm(request.POST)
        if form.is_valid():
            DisposalRecord.objects.create(item=item, method=form.cleaned_data['method'], approved_by=request.user)
            item.status = 'DISPOSED'
            item.save(update_fields=['status'])
            log_action(request.user, 'disposal', target_type='Item', target_id=item.item_code, details=form.cleaned_data['method'])
            messages.success(request, f'{item.item_code} marked disposed ({form.cleaned_data["method"]}).')
            return redirect('custody:disposal_list')
    else:
        form = DisposalForm()
    return render(request, 'custody/disposal_record.html', {'item': item, 'form': form})
