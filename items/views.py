from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from catalog.models import Category, Location
from claims.models import Claim
from .forms import ItemForm, PRIVATE_DETAIL_PAIRS
from .models import Item, ItemPhoto, MatchSuggestion, PrivateDetail
from .services import process_photo
from .crypto import encrypt_answer
from .matching import run_matching_for_item


def public_board(request):
    qs = Item.objects.filter(kind=Item.KIND_FOUND).exclude(status__in=['HANDED_OVER', 'DISPOSED'])
    query = request.GET.get('q', '').strip()
    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(description__icontains=query))
    category_id = request.GET.get('category')
    if category_id:
        qs = qs.filter(category_id=category_id)
    location_id = request.GET.get('location')
    if location_id:
        qs = qs.filter(location_id=location_id)

    qs = qs.select_related('category', 'location').prefetch_related('photos').order_by('-created_at')
    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'items/public_board.html', {
        'page_obj': page_obj,
        'categories': Category.objects.all(),
        'locations': Location.objects.all(),
        'query': query,
        'selected_category': category_id,
        'selected_location': location_id,
    })


def _save_photos(item, files):
    for f in files[:3]:
        if f.size > 5 * 1024 * 1024:
            continue
        if not (f.content_type or '').startswith('image/'):
            continue
        processed = process_photo(f)
        ItemPhoto.objects.create(item=item, image=processed)


@login_required
def report_lost(request):
    if request.method == 'POST':
        form = ItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.kind = Item.KIND_LOST
            item.reporter = request.user
            item.save()
            _save_photos(item, request.FILES.getlist('photos'))
            run_matching_for_item(item)
            messages.success(request, f'Lost report {item.item_code} submitted.')
            return redirect('dashboard')
    else:
        form = ItemForm()
    return render(request, 'items/report_form.html', {'form': form, 'kind': 'LOST'})


@login_required
def report_found(request):
    if request.method == 'POST':
        form = ItemForm(request.POST)
        labels = [request.POST.get(f'question_{i}', '').strip() for i in range(1, PRIVATE_DETAIL_PAIRS + 1)]
        answers = [request.POST.get(f'answer_{i}', '').strip() for i in range(1, PRIVATE_DETAIL_PAIRS + 1)]
        pairs = [(label, answer) for label, answer in zip(labels, answers) if label and answer]

        if len(pairs) < 2:
            messages.error(request, 'Please provide at least 2 private question/answer pairs.')
        elif form.is_valid():
            item = form.save(commit=False)
            item.kind = Item.KIND_FOUND
            item.reporter = request.user
            item.save()
            _save_photos(item, request.FILES.getlist('photos'))
            for label, answer in pairs:
                PrivateDetail.objects.create(
                    item=item, question_label=label, answer_encrypted=encrypt_answer(answer)
                )
            run_matching_for_item(item)
            messages.success(request, f'Found report {item.item_code} submitted. Thank you!')
            return redirect('dashboard')
    else:
        form = ItemForm()
    return render(request, 'items/report_form.html', {'form': form, 'kind': 'FOUND', 'pair_range': range(1, PRIVATE_DETAIL_PAIRS + 1)})


@login_required
def dashboard(request):
    my_lost = Item.objects.filter(reporter=request.user, kind=Item.KIND_LOST).order_by('-created_at')
    my_found = Item.objects.filter(reporter=request.user, kind=Item.KIND_FOUND).order_by('-created_at')
    my_claims = Claim.objects.filter(claimant=request.user).select_related('found_item').order_by('-id')
    notifications = request.user.notifications.order_by('-id')[:20]
    return render(request, 'items/dashboard.html', {
        'my_lost': my_lost,
        'my_found': my_found,
        'my_claims': my_claims,
        'notifications': notifications,
    })


@login_required
def item_matches(request, pk):
    item = get_object_or_404(Item, pk=pk, reporter=request.user, kind=Item.KIND_LOST)
    matches = MatchSuggestion.objects.filter(lost_item=item, dismissed=False).select_related('found_item').order_by('-score')
    return render(request, 'items/matches.html', {'item': item, 'matches': matches})


@login_required
def mark_notification_read(request, pk):
    notif = get_object_or_404(request.user.notifications, pk=pk)
    notif.read = True
    notif.save(update_fields=['read'])
    if notif.link:
        return redirect(notif.link)
    return redirect('dashboard')
