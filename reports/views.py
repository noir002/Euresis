import csv
import io
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.db.models import Count, DurationField, ExpressionWrapper, F, Q
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.dateparse import parse_date

from accounts.decorators import admin_required, security_or_admin_required
from claims.models import Claim
from custody.models import Handover
from items.models import Item


def _median(values):
    if not values:
        return 0.0
    values = sorted(values)
    mid = len(values) // 2
    if len(values) % 2:
        return values[mid]
    return (values[mid - 1] + values[mid]) / 2


def _metrics(start=None, end=None):
    """All numbers respect an optional [start, end] date range on when the found item was
    reported (and, for handover timing, on when the handover itself completed)."""
    found_qs = Item.objects.filter(kind=Item.KIND_FOUND)
    if start:
        found_qs = found_qs.filter(created_at__date__gte=start)
    if end:
        found_qs = found_qs.filter(created_at__date__lte=end)

    found_total = found_qs.count()
    handed_over = found_qs.filter(status='HANDED_OVER').count()
    return_rate = (handed_over / found_total * 100) if found_total else 0.0

    duration = ExpressionWrapper(F('completed_at') - F('claim__found_item__created_at'), output_field=DurationField())
    handover_qs = Handover.objects.filter(completed_at__isnull=False, claim__found_item__in=found_qs)
    if start:
        handover_qs = handover_qs.filter(completed_at__date__gte=start)
    if end:
        handover_qs = handover_qs.filter(completed_at__date__lte=end)
    durations_days = [d.total_seconds() / 86400 for d in handover_qs.annotate(d=duration).values_list('d', flat=True)]
    avg_days = sum(durations_days) / len(durations_days) if durations_days else 0.0
    median_days = _median(durations_days)

    by_category = list(
        found_qs.filter(category__isnull=False)
        .values('category__name').annotate(count=Count('id')).order_by('-count')
    )
    by_location = list(
        found_qs.filter(location__isnull=False)
        .values('location__name').annotate(count=Count('id')).order_by('-count')
    )
    reports_qs = Item.objects.filter(kind__in=[Item.KIND_LOST, Item.KIND_FOUND])
    if start:
        reports_qs = reports_qs.filter(created_at__date__gte=start)
    if end:
        reports_qs = reports_qs.filter(created_at__date__lte=end)
    reports_per_day = list(
        reports_qs.annotate(day=TruncDate('created_at')).values('day').annotate(count=Count('id')).order_by('day')
    )

    verification_claims = Claim.objects.filter(attempts__gt=0)
    total_verifications = verification_claims.count()
    failed_verifications = verification_claims.filter(Q(status='FAILED') | Q(status='LOCKED')).count()
    verification_failure_rate = (failed_verifications / total_verifications * 100) if total_verifications else 0.0

    return {
        'found_total': found_total,
        'handed_over': handed_over,
        'return_rate': round(return_rate, 1),
        'avg_days': round(avg_days, 1),
        'median_days': round(median_days, 1),
        'by_category': by_category,
        'by_location': by_location,
        'by_category_json': json.dumps(by_category),
        'by_location_json': json.dumps(by_location),
        'reports_per_day': reports_per_day,
        'reports_per_day_json': json.dumps([{'day': r['day'].isoformat(), 'count': r['count']} for r in reports_per_day]),
        'failed_verifications': failed_verifications,
        'total_verifications': total_verifications,
        'verification_failure_rate': round(verification_failure_rate, 1),
    }


def _parse_range(request):
    start = parse_date(request.GET.get('start', '') or '')
    end = parse_date(request.GET.get('end', '') or '')
    return start, end


@login_required
@security_or_admin_required
def admin_reports(request):
    """Administrators see the full report; Security sees a reduced version (no financial/
    administrative controls — just the operational counts and charts)."""
    start, end = _parse_range(request)
    metrics = _metrics(start, end)
    return render(request, 'reports/admin_reports.html', {
        'metrics': metrics,
        'start': request.GET.get('start', ''),
        'end': request.GET.get('end', ''),
        'is_admin': request.user.is_admin_role(),
    })


@login_required
@admin_required
def run_ageing(request):
    if request.method == 'POST':
        output = io.StringIO()
        call_command('age_items', stdout=output)
        messages.success(request, output.getvalue().strip() or 'Ageing run complete.')
    return redirect('reports:admin_reports')


@login_required
@admin_required
def admin_reports_csv(request):
    start, end = _parse_range(request)
    metrics = _metrics(start, end)
    table = request.GET.get('table')

    response = HttpResponse(content_type='text/csv')
    writer = csv.writer(response)

    if table == 'category':
        response['Content-Disposition'] = 'attachment; filename="euresis_report_by_category.csv"'
        writer.writerow(['Category', 'Found item count'])
        for row in metrics['by_category']:
            writer.writerow([row['category__name'], row['count']])
        return response

    if table == 'location':
        response['Content-Disposition'] = 'attachment; filename="euresis_report_by_location.csv"'
        writer.writerow(['Location', 'Found item count'])
        for row in metrics['by_location']:
            writer.writerow([row['location__name'], row['count']])
        return response

    if table == 'daily':
        response['Content-Disposition'] = 'attachment; filename="euresis_report_by_day.csv"'
        writer.writerow(['Date', 'Reports'])
        for row in metrics['reports_per_day']:
            writer.writerow([row['day'].isoformat(), row['count']])
        return response

    response['Content-Disposition'] = 'attachment; filename="euresis_report.csv"'
    writer.writerow(['Metric', 'Value'])
    writer.writerow(['Found items total', metrics['found_total']])
    writer.writerow(['Handed over', metrics['handed_over']])
    writer.writerow(['Return rate (%)', metrics['return_rate']])
    writer.writerow(['Avg days to return', metrics['avg_days']])
    writer.writerow(['Median days to return', metrics['median_days']])
    writer.writerow(['Verification failure rate (%)', metrics['verification_failure_rate']])
    writer.writerow(['Failed verifications', metrics['failed_verifications']])
    writer.writerow([])
    writer.writerow(['Category', 'Found item count'])
    for row in metrics['by_category']:
        writer.writerow([row['category__name'], row['count']])
    writer.writerow([])
    writer.writerow(['Location', 'Found item count'])
    for row in metrics['by_location']:
        writer.writerow([row['location__name'], row['count']])
    writer.writerow([])
    writer.writerow(['Date', 'Reports'])
    for row in metrics['reports_per_day']:
        writer.writerow([row['day'].isoformat(), row['count']])
    return response
