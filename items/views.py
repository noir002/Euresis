from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import verified_account_required
from catalog.models import Category, Location
from claims.models import Claim
from core.crypto import decrypt_answer
from matching.models import MatchSuggestion
from matching.services import run_matching_for
from .forms import ItemForm, PRIVATE_DETAIL_PAIRS
from .models import Item, ItemPhoto, PrivateDetail
from .public import public_board_queryset, public_item_detail
from .services import PhotoValidationError, process_photo, save_private_details


def public_board(request):
    query = request.GET.get('q', '').strip()
    category_id = request.GET.get('category') or None
    location_id = request.GET.get('location') or None
    date_from = request.GET.get('date_from') or None
    date_to = request.GET.get('date_to') or None

    entries = public_board_queryset(
        query=query, category_id=category_id, location_id=location_id,
        date_from=date_from, date_to=date_to,
    )
    paginator = Paginator(entries, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'items/public_board.html', {
        'page_obj': page_obj,
        'categories': Category.objects.filter(is_active=True),
        'locations': Location.objects.filter(is_active=True),
        'query': query,
        'selected_category': category_id,
        'selected_location': location_id,
        'date_from': date_from,
        'date_to': date_to,
    })


def _save_photos(request, item, files):
    for f in files[:3]:
        try:
            processed = process_photo(f)
        except PhotoValidationError as exc:
            messages.warning(request, f'Skipped "{f.name}": {exc}')
            continue
        ItemPhoto.objects.create(item=item, image=processed)


@login_required
@verified_account_required
def report_lost(request):
    if request.method == 'POST':
        form = ItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.kind = Item.KIND_LOST
            item.reporter = request.user
            item.save()
            _save_photos(request, item, request.FILES.getlist("photos"))
            run_matching_for(item)
            return render(request, 'items/report_success.html', {'item': item})
    else:
        form = ItemForm()
    return render(request, 'items/report_form.html', {'form': form, 'kind': 'LOST'})


@login_required
@verified_account_required
def report_found(request):
    if request.method == 'POST':
        form = ItemForm(request.POST)
        labels = [request.POST.get(f'question_{i}', '').strip() for i in range(1, PRIVATE_DETAIL_PAIRS + 1)]
        answers = [request.POST.get(f'answer_{i}', '').strip() for i in range(1, PRIVATE_DETAIL_PAIRS + 1)]
        pairs = [(label, answer) for label, answer in zip(labels, answers) if label and answer]
        held_by = request.POST.get('held_by', 'finder')

        if len(pairs) < 2:
            messages.error(request, 'Please provide at least 2 hidden question/answer pairs — this is how we verify the real owner.')
        elif form.is_valid():
            item = form.save(commit=False)
            item.kind = Item.KIND_FOUND
            item.reporter = request.user
            if held_by == 'security':
                item.status = 'IN_CUSTODY'
            item.save()
            _save_photos(request, item, request.FILES.getlist("photos"))
            save_private_details(item, pairs)
            if held_by == 'security':
                from custody.models import CustodyRecord
                CustodyRecord.objects.create(
                    item=item, from_holder=request.user.get_full_name(),
                    to_holder='Security custody', shelf_location='',
                    actor=request.user,
                )
            run_matching_for(item)
            return render(request, 'items/report_success.html', {'item': item})
    else:
        form = ItemForm()
    return render(request, 'items/report_form.html', {
        'form': form, 'kind': 'FOUND', 'pair_range': [str(n) for n in range(1, PRIVATE_DETAIL_PAIRS + 1)],
    })


@login_required
def my_reports(request):
    my_lost = Item.objects.filter(reporter=request.user, kind=Item.KIND_LOST).order_by('-created_at')
    my_found = Item.objects.filter(reporter=request.user, kind=Item.KIND_FOUND).order_by('-created_at')
    return render(request, 'items/my_reports.html', {'my_lost': my_lost, 'my_found': my_found})


@login_required
def dashboard(request):
    my_lost = (
        Item.objects.filter(reporter=request.user, kind=Item.KIND_LOST)
        .annotate(match_count=Count('match_as_lost', filter=Q(match_as_lost__dismissed=False)))
        .order_by('-created_at')
    )
    my_found = Item.objects.filter(reporter=request.user, kind=Item.KIND_FOUND).order_by('-created_at')
    my_claims = Claim.objects.filter(claimant=request.user).select_related('found_item').order_by('-id')
    notifications = request.user.notifications.order_by('-id')[:20]
    return render(request, 'items/dashboard.html', {
        'my_lost': my_lost,
        'my_found': my_found,
        'my_claims': my_claims,
        'notifications': notifications,
    })


def item_detail(request, item_code):
    """One URL, three views: Security sees decrypted hidden answers, the owner sees full
    details with edit/close actions, everyone else sees only the public-safe projection."""
    item = get_object_or_404(Item, item_code=item_code)
    user = request.user
    is_owner = user.is_authenticated and user.pk == item.reporter_id
    is_security = user.is_authenticated and user.is_security()

    if not (is_owner or is_security):
        # Strangers (including anonymous visitors) only ever get the safe projection, and
        # only for found items that are still publicly listed.
        if not item.is_visible_to(user):
            raise PermissionDenied
        public_item = public_item_detail(item_code)
        if public_item is None:
            raise PermissionDenied
        return render(request, 'items/item_detail_public.html', {'item': public_item})

    private_details = None
    custody_history = None
    if is_security:
        private_details = [
            (d, decrypt_answer(d.answer_encrypted)) for d in PrivateDetail.objects.for_item(item)
        ]
        custody_history = item.custody_records.select_related('actor').order_by('created_at')

    return render(request, 'items/item_detail_full.html', {
        'item': item,
        'is_owner': is_owner,
        'is_security': is_security,
        'private_details': private_details,
        'custody_history': custody_history,
        'can_edit': item.is_editable_by(user),
        'can_close': item.is_closeable_by(user),
    })


@login_required
def item_edit(request, item_code):
    item = get_object_or_404(Item, item_code=item_code, reporter=request.user)
    if not item.is_editable_by(request.user):
        messages.error(request, 'This report can no longer be edited — it has an active claim.')
        return redirect('item_detail', item_code=item.item_code)

    if request.method == 'POST':
        form = ItemForm(request.POST, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, f'{item.item_code} updated.')
            return redirect('item_detail', item_code=item.item_code)
    else:
        form = ItemForm(instance=item)
    return render(request, 'items/item_edit.html', {'form': form, 'item': item})


@login_required
def item_close(request, item_code):
    item = get_object_or_404(Item, item_code=item_code, reporter=request.user)
    if request.method == 'POST' and item.is_closeable_by(request.user):
        item.status = 'CLOSED'
        item.save(update_fields=['status'])
        messages.success(request, f'{item.item_code} marked as closed.')
    return redirect('item_detail', item_code=item.item_code)


MATCHES_PAGE_SIZE = 5


@login_required
def item_matches(request, item_code):
    item = get_object_or_404(Item, item_code=item_code, reporter=request.user, kind=Item.KIND_LOST)
    matches = (
        MatchSuggestion.objects.filter(lost_item=item, dismissed=False)
        .select_related('found_item').order_by('-score')[:MATCHES_PAGE_SIZE]
    )
    return render(request, 'items/matches.html', {'item': item, 'matches': matches})


@login_required
def dismiss_match(request, item_code, match_pk):
    item = get_object_or_404(Item, item_code=item_code, reporter=request.user, kind=Item.KIND_LOST)
    if request.method == 'POST':
        match = get_object_or_404(MatchSuggestion, pk=match_pk, lost_item=item)
        match.dismissed = True
        match.save(update_fields=['dismissed'])
        messages.success(request, 'Dismissed — we won\'t suggest that one again.')
    return redirect('item_matches', item_code=item.item_code)


def serve_photo(request, pk):
    """Streams an item photo only to someone who may currently see that item — the same
    rule item_detail uses for the page. Templates must always link here, never to the raw
    media URL, so a photo stops being servable the moment its item is handed over or
    disposed, instead of staying fetchable forever at a guessable path."""
    photo = get_object_or_404(ItemPhoto, pk=pk)
    if not photo.item.is_visible_to(request.user):
        raise Http404
    return FileResponse(photo.image.open('rb'), content_type='image/jpeg')
