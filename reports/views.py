import csv
import io
import json

from django.contrib import messages
from django.core.management import call_command
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F
from django.http import HttpResponse
from django.shortcuts import redirect, render

from accounts.decorators import admin_required
from claims.models import Claim
from custody.models import Handover
from items.models import Item


def _metrics():
    found_total = Item.objects.filter(kind=Item.KIND_FOUND).count()
    handed_over = Item.objects.filter(kind=Item.KIND_FOUND, status='HANDED_OVER').count()
    return_rate = (handed_over / found_total * 100) if found_total else 0.0

    duration = ExpressionWrapper(F('completed_at') - F('claim__found_item__created_at'), output_field=DurationField())
    avg_duration = Handover.objects.filter(completed_at__isnull=False).annotate(d=duration).aggregate(avg=Avg('d'))['avg']
    avg_days = avg_duration.total_seconds() / 86400 if avg_duration else 0.0

    by_category = list(
        Item.objects.filter(kind=Item.KIND_FOUND, category__isnull=False)
        .values('category__name').annotate(count=Count('id')).order_by('-count')
    )
    by_location = list(
        Item.objects.filter(kind=Item.KIND_FOUND, location__isnull=False)
        .values('location__name').annotate(count=Count('id')).order_by('-count')
    )
    failed_verifications = Claim.objects.filter(status='FAILED').count()

    return {
        'found_total': found_total,
        'handed_over': handed_over,
        'return_rate': round(return_rate, 1),
        'avg_days': round(avg_days, 1),
        'by_category': by_category,
        'by_location': by_location,
        'by_category_json': json.dumps(by_category),
        'by_location_json': json.dumps(by_location),
        'failed_verifications': failed_verifications,
    }


@admin_required
def admin_reports(request):
    metrics = _metrics()
    return render(request, 'reports/admin_reports.html', {'metrics': metrics})


@admin_required
def run_ageing(request):
    if request.method == 'POST':
        output = io.StringIO()
        call_command('age_items', stdout=output)
        messages.success(request, output.getvalue().strip() or 'Ageing run complete.')
    return redirect('reports:admin_reports')


@admin_required
def admin_reports_csv(request):
    metrics = _metrics()
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="euresis_report.csv"'
    writer = csv.writer(response)
    writer.writerow(['Metric', 'Value'])
    writer.writerow(['Found items total', metrics['found_total']])
    writer.writerow(['Handed over', metrics['handed_over']])
    writer.writerow(['Return rate (%)', metrics['return_rate']])
    writer.writerow(['Avg days to return', metrics['avg_days']])
    writer.writerow(['Failed verifications', metrics['failed_verifications']])
    writer.writerow([])
    writer.writerow(['Category', 'Found item count'])
    for row in metrics['by_category']:
        writer.writerow([row['category__name'], row['count']])
    writer.writerow([])
    writer.writerow(['Location', 'Found item count'])
    for row in metrics['by_location']:
        writer.writerow([row['location__name'], row['count']])
    return response
