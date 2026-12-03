from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.decorators import admin_required, security_or_admin_required, security_required
from catalog.models import Category
from claims.models import Claim
from core.services import log_action
from items.forms import ItemForm, PRIVATE_DETAIL_PAIRS
from items.models import Item, ItemPhoto
from items.services import PhotoValidationError, process_photo, save_private_details
from matching.models import MatchSuggestion
from matching.services import run_matching_for
from notifications.services import notify

from .forms import CustodyLogForm, DisposalForm, HandoverCompleteForm, IntakeSearchForm
from .models import CustodyRecord, DisposalRecord, Handover
from .services import can_resend_otp, send_otp, verify_otp

REVIEWABLE_Q = Q(status='PASSED') | Q(status='SUBMITTED', verify_in_person=True)


@login_required
@security_required
def security_dashboard(request):
    in_custody_count = Item.objects.filter(kind=Item.KIND_FOUND, status__in=['IN_CUSTODY', 'CLAIM_PENDING']).count()
    pending_claims_count = Claim.objects.filter(REVIEWABLE_Q).count()
    locked_claims_count = Claim.objects.filter(status='LOCKED').count()
    handovers_today_count = Handover.objects.filter(completed_at__date=timezone.localdate()).count()

    now = timezone.now()
    near_disposal_count = 0
    candidates = (
        Item.objects.filter(kind=Item.KIND_FOUND, category__isnull=False)
        .exclude(status__in=['HANDED_OVER', 'DISPOSAL_LIST', 'DISPOSED'])
        .exclude(claims__status__in=Item.ACTIVE_CLAIM_STATUSES)
        .select_related('category').distinct()
    )
    for item in candidates:
        days_left = item.category.retention_days - (now - item.custody_since()).days
        if 0 < days_left <= settings.DISPOSAL_WARNING_WINDOW_DAYS:
            near_disposal_count += 1

    return render(request, 'custody/security_dashboard.html', {
        'in_custody_count': in_custody_count,
        'pending_claims_count': pending_claims_count,
        'locked_claims_count': locked_claims_count,
        'handovers_today_count': handovers_today_count,
        'near_disposal_count': near_disposal_count,
    })


@login_required
@security_required
def custody_list(request):
    """Intake queue: found items reported but not yet physically logged into custody."""
    items = Item.objects.filter(kind=Item.KIND_FOUND, status='REPORTED').select_related('category', 'location').order_by('created_at')
    search_form = IntakeSearchForm(request.GET or None)
    searched_item = None
    if request.GET.get('item_code'):
        if search_form.is_valid():
            code = search_form.cleaned_data['item_code'].strip().upper()
            searched_item = Item.objects.filter(item_code=code, kind=Item.KIND_FOUND).first()
            if searched_item is None:
                messages.error(request, f'No found item with code "{code}". You can create one on their behalf below.')
            elif searched_item.status != 'REPORTED':
                messages.info(request, f'{searched_item.item_code} is already {searched_item.get_status_display()}.')
    return render(request, 'custody/custody_list.html', {
        'items': items, 'search_form': search_form, 'searched_item': searched_item,
    })


@login_required
@security_required
def intake_create(request):
    """Security logs a found item on behalf of a walk-in finder who isn't using the portal."""
    if request.method == 'POST':
        form = ItemForm(request.POST)
        labels = [request.POST.get(f'question_{i}', '').strip() for i in range(1, PRIVATE_DETAIL_PAIRS + 1)]
        answers = [request.POST.get(f'answer_{i}', '').strip() for i in range(1, PRIVATE_DETAIL_PAIRS + 1)]
        pairs = [(label, answer) for label, answer in zip(labels, answers) if label and answer]
        finder_note = request.POST.get('finder_note', '').strip()[:200]

        if len(pairs) < 2:
            messages.error(request, 'Please provide at least 2 hidden question/answer pairs.')
        elif form.is_valid():
            item = form.save(commit=False)
            item.kind = Item.KIND_FOUND
            item.reporter = request.user
            item.finder_note = finder_note
            item.status = 'IN_CUSTODY'
            item.save()
            for f in request.FILES.getlist('photos')[:3]:
                try:
                    processed = process_photo(f)
                except PhotoValidationError as exc:
                    messages.warning(request, f'Skipped "{f.name}": {exc}')
                    continue
                ItemPhoto.objects.create(item=item, image=processed)
            save_private_details(item, pairs)
            CustodyRecord.objects.create(
                item=item, from_holder=finder_note or 'Walk-in finder', to_holder='Security custody',
                shelf_location=request.POST.get('shelf_location', '').strip(), actor=request.user,
            )
            run_matching_for(item)
            log_action(request.user, 'intake_create', target_type='Item', target_id=item.item_code, details=finder_note)
            messages.success(request, f'{item.item_code} logged into custody on behalf of the finder.')
            return redirect('custody:custody_list')
    else:
        form = ItemForm()
    return render(request, 'custody/intake_create.html', {
        'form': form, 'pair_range': [str(n) for n in range(1, PRIVATE_DETAIL_PAIRS + 1)],
    })


@login_required
@security_required
def custody_inventory(request):
    """Items physically in custody right now, filterable by shelf and category, with an
    ageing badge showing how many days are left before the category's retention period ends."""
    items = (
        Item.objects.filter(kind=Item.KIND_FOUND, status__in=['IN_CUSTODY', 'CLAIM_PENDING'])
        .select_related('category').prefetch_related('custody_records').order_by('-created_at')
    )
    category_id = request.GET.get('category')
    if category_id:
        items = items.filter(category_id=category_id)
    shelf = request.GET.get('shelf', '').strip()

    rows = []
    now = timezone.now()
    for item in items:
        record = item.custody_records.order_by('-created_at').first()
        shelf_location = record.shelf_location if record else ''
        if shelf and shelf.lower() not in shelf_location.lower():
            continue
        days_left = None
        if item.category:
            days_left = item.category.retention_days - (now - item.custody_since()).days
        rows.append({'item': item, 'shelf_location': shelf_location, 'days_left': days_left})

    return render(request, 'custody/custody_inventory.html', {
        'rows': rows, 'categories': Category.objects.filter(is_active=True), 'selected_category': category_id, 'shelf': shelf,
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
                from_holder=item.reporter.get_full_name(),
                to_holder='Security custody',
                shelf_location=form.cleaned_data['shelf_location'],
                note=form.cleaned_data['note'],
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
                    notify(
                        other.claimant, f'Your claim on {item.item_code} was rejected by security.',
                        subject=f'Your claim on {item.item_code} was rejected', template='claim_rejected',
                    )
        except IntegrityError:
            messages.error(request, 'Another officer already approved a different claim on this item.')
            return redirect('custody:claims_review')

        notify(
            claim.claimant, f'Your claim on {item.item_code} was approved! Visit security for handover.',
            subject=f'Your claim on {item.item_code} was approved', template='claim_approved',
        )
        log_action(request.user, 'claim_approve', target_type='Item', target_id=item.item_code, details=f'Claim #{claim.pk}')
    else:
        with transaction.atomic():
            claim.status = 'REJECTED'
            claim.decided_by = request.user
            claim.decided_at = now
            claim.reject_reason = reason
            claim.save(update_fields=['status', 'decided_by', 'decided_at', 'reject_reason'])
        notify(
            claim.claimant,
            f'Your claim on {claim.found_item.item_code} was rejected by security.' + (f' Reason: {reason}' if reason else ''),
            subject=f'Your claim on {claim.found_item.item_code} was rejected', template='claim_rejected',
        )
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
            if not can_resend_otp(handover):
                messages.error(request, 'Please wait at least a minute between OTP sends.')
            else:
                send_otp(handover, claim.claimant.email)
                messages.success(request, 'OTP sent to the claimant (check console log in dev).')
            return redirect('custody:handover_detail', claim_pk=claim.pk)

        if handover.otp_locked():
            messages.error(request, 'Too many wrong codes. Send a new OTP to try again.')
            return redirect('custody:handover_detail', claim_pk=claim.pk)

        form = HandoverCompleteForm(request.POST, request.FILES)
        if form.is_valid():
            if not verify_otp(handover, form.cleaned_data['otp']):
                if handover.otp_locked():
                    messages.error(request, 'Too many wrong codes — send a new OTP to try again.')
                else:
                    remaining = handover.MAX_OTP_ATTEMPTS - handover.otp_attempts
                    messages.error(request, f'Invalid or expired OTP. {remaining} attempt(s) left before you must resend.')
            else:
                try:
                    proof_photo = process_photo(form.cleaned_data['proof_photo'])
                except PhotoValidationError as exc:
                    messages.error(request, f'Proof photo rejected: {exc}')
                    return render(request, 'custody/handover_detail.html', {'claim': claim, 'handover': handover, 'form': form})

                with transaction.atomic():
                    handover.officer = request.user
                    handover.id_checked = form.cleaned_data['id_checked']
                    handover.proof_photo = proof_photo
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
                        to_holder=claim.claimant.get_full_name(),
                        shelf_location='',
                        actor=request.user,
                    )
                log_action(request.user, 'handover_complete', target_type='Item', target_id=item.item_code, details=f'Claim #{claim.pk}')
                notify(
                    claim.claimant, f'Handover for {item.item_code} is complete. Thank you!',
                    subject=f'{item.item_code} has been returned to you', template='item_returned',
                )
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
@security_or_admin_required
def disposal_list(request):
    due_items = (
        Item.objects.filter(kind=Item.KIND_FOUND, status='DISPOSAL_LIST')
        .select_related('category', 'disposal')
        .order_by('created_at')
    )
    to_record = [item for item in due_items if not hasattr(item, 'disposal')]
    to_approve = [item.disposal for item in due_items if hasattr(item, 'disposal') and not item.disposal.is_approved()]
    return render(request, 'custody/disposal_list.html', {'to_record': to_record, 'to_approve': to_approve})


@login_required
@security_required
def disposal_record(request, item_pk):
    item = get_object_or_404(Item, pk=item_pk, kind=Item.KIND_FOUND, status='DISPOSAL_LIST')
    if hasattr(item, 'disposal'):
        messages.info(request, 'This item already has a recorded disposal method awaiting approval.')
        return redirect('custody:disposal_list')
    if request.method == 'POST':
        form = DisposalForm(request.POST)
        if form.is_valid():
            DisposalRecord.objects.create(
                item=item, method=form.cleaned_data['method'], note=form.cleaned_data['note'],
                recorded_by=request.user,
            )
            log_action(request.user, 'disposal_record', target_type='Item', target_id=item.item_code, details=form.cleaned_data['method'])
            messages.success(request, f'{item.item_code} recorded for disposal ({form.cleaned_data["method"]}) — awaiting administrator approval.')
            return redirect('custody:disposal_list')
    else:
        form = DisposalForm()
    return render(request, 'custody/disposal_record.html', {'item': item, 'form': form})


@login_required
@admin_required
def disposal_approve(request, item_pk):
    item = get_object_or_404(Item, pk=item_pk, kind=Item.KIND_FOUND, status='DISPOSAL_LIST')
    disposal = get_object_or_404(DisposalRecord, item=item)
    if request.method == 'POST':
        disposal.approved_by = request.user
        disposal.disposed_at = timezone.now()
        disposal.save(update_fields=['approved_by', 'disposed_at'])
        item.status = 'DISPOSED'
        item.save(update_fields=['status'])
        log_action(request.user, 'disposal_approve', target_type='Item', target_id=item.item_code, details=disposal.method)
        messages.success(request, f'{item.item_code} disposal approved and finalised.')
    return redirect('custody:disposal_list')


@login_required
@security_required
def serve_handover_photo(request, pk):
    """Streams a handover's proof photo — Security-only, same as the receipt page itself,
    rather than leaving it reachable forever at a guessable raw media URL."""
    handover = get_object_or_404(Handover, pk=pk)
    if not handover.proof_photo:
        raise Http404
    return FileResponse(handover.proof_photo.open('rb'), content_type='image/jpeg')
