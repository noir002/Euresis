from django.core.management.base import BaseCommand

from matching.services import rematch_all


class Command(BaseCommand):
    help = 'Recompute match suggestions between all open lost and found items.'

    def handle(self, *args, **options):
        new_matches = rematch_all()
        self.stdout.write(self.style.SUCCESS(f'Rematch complete. {new_matches} new match suggestion(s) created.'))
