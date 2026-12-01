from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Location
from items.crypto import encrypt_answer
from items.matching import run_matching_for_item
from items.models import Item, ItemPhoto, PrivateDetail
from items.services import process_photo

DEMO_PASSWORD = 'demo1234'


class Command(BaseCommand):
    help = 'Seed the database with demo categories, locations, users, and lost/found items.'

    def handle(self, *args, **options):
        self.stdout.write('Seeding categories...')
        categories = self._seed_categories()
        self.stdout.write('Seeding locations...')
        locations = self._seed_locations()
        self.stdout.write('Seeding users...')
        users = self._seed_users()
        self.stdout.write('Seeding lost/found items...')
        self._seed_items(categories, locations, users)
        self.stdout.write(self.style.SUCCESS('Demo data seeded.'))

    def _seed_categories(self):
        def cat(name, parent=None, retention_days=30):
            obj, _ = Category.objects.get_or_create(name=name, parent=parent, defaults={'retention_days': retention_days})
            return obj

        electronics = cat('Electronics', retention_days=30)
        phone = cat('Phone', parent=electronics, retention_days=30)
        laptop = cat('Laptop', parent=electronics, retention_days=45)
        earbuds = cat('Earbuds', parent=electronics, retention_days=30)
        documents = cat('Documents', retention_days=60)
        id_card = cat('ID Card', parent=documents, retention_days=90)
        wallet = cat('Wallet', parent=documents, retention_days=60)
        keys = cat('Keys', retention_days=30)
        bags = cat('Bags', retention_days=30)
        bottles = cat('Bottles', retention_days=14)
        books = cat('Books', retention_days=30)
        clothing = cat('Clothing', retention_days=30)

        return {
            'electronics': electronics, 'phone': phone, 'laptop': laptop, 'earbuds': earbuds,
            'documents': documents, 'id_card': id_card, 'wallet': wallet,
            'keys': keys, 'bags': bags, 'bottles': bottles, 'books': books, 'clothing': clothing,
        }

    def _seed_locations(self):
        def loc(name, parent=None):
            obj, _ = Location.objects.get_or_create(name=name, parent=parent)
            return obj

        block32 = loc('Block 32')
        loc('Room 101', parent=block32)
        loc('Room 202', parent=block32)
        block34 = loc('Block 34')
        loc('Room 301', parent=block34)
        library = loc('Library')
        loc('Reading Hall', parent=library)
        boys_hostel = loc('Boys Hostel 1')
        loc('Block A', parent=boys_hostel)
        girls_hostel = loc('Girls Hostel 2')
        loc('Block A', parent=girls_hostel)
        uni_mall = loc('Uni Mall')
        sports_complex = loc('Sports Complex')
        main_gate = loc('Main Gate')

        return {
            'block32': block32, 'block34': block34, 'library': library,
            'boys_hostel': boys_hostel, 'girls_hostel': girls_hostel,
            'uni_mall': uni_mall, 'sports_complex': sports_complex, 'main_gate': main_gate,
        }

    def _seed_users(self):
        student_staff, _ = Group.objects.get_or_create(name='Student/Staff')
        security_group, _ = Group.objects.get_or_create(name='Security')
        admin_group, _ = Group.objects.get_or_create(name='Administrator')

        def user(email, full_name, reg_no, phone, groups, superuser=False):
            u, created = User.objects.get_or_create(email=email, defaults={
                'full_name': full_name, 'reg_no': reg_no, 'phone': phone,
                'is_staff': superuser, 'is_superuser': superuser,
            })
            if created:
                u.accept_privacy_notice()
                u.set_password(DEMO_PASSWORD)
                u.save()
                u.groups.add(*groups)
            return u

        student1 = user('student1@lpu.in', 'Student One', '12012345', '9000000001', [student_staff])
        student2 = user('student2@lpu.in', 'Student Two', '12012346', '9000000002', [student_staff])
        security = user('security@lpu.in', 'Security Officer', '', '9000000003', [security_group])
        admin = user('admin@lpu.in', 'Admin User', '', '9000000004', [admin_group], superuser=True)

        return {'student1': student1, 'student2': student2, 'security': security, 'admin': admin}

    def _seed_items(self, cats, locs, users):
        if Item.objects.exists():
            self.stdout.write('Items already exist, skipping item seeding.')
            return

        now = timezone.now()

        def lost(title, description, colour, brand, category, location, days_ago, reporter):
            return Item.objects.create(
                kind=Item.KIND_LOST, title=title, description=description, colour=colour, brand=brand,
                category=category, location=location, event_time=now - timezone.timedelta(days=days_ago),
                reporter=reporter,
            )

        def found(title, description, colour, brand, category, location, days_ago, reporter, qa_pairs, photo_name=None):
            item = Item.objects.create(
                kind=Item.KIND_FOUND, title=title, description=description, colour=colour, brand=brand,
                category=category, location=location, event_time=now - timezone.timedelta(days=days_ago),
                reporter=reporter,
            )
            for label, answer in qa_pairs:
                PrivateDetail.objects.create(item=item, question_label=label, answer_encrypted=encrypt_answer(answer))
            if photo_name:
                source = Path(settings.BASE_DIR) / 'static' / 'images' / photo_name
                if source.exists():
                    with open(source, 'rb') as f:
                        processed = process_photo(File(f, name=photo_name))
                        ItemPhoto.objects.create(item=item, image=processed)
            return item

        l1 = lost('Black Dell laptop', 'Lost near the reading hall, has a sticker on the lid.',
                   'Black', 'Dell', cats['laptop'], locs['library'], 5, users['student1'])
        l2 = lost('Blue Hydro Flask bottle', 'Left it at the basketball court.',
                   'Blue', 'Hydro Flask', cats['bottles'], locs['sports_complex'], 3, users['student1'])
        l3 = lost('White iPhone', 'Dropped somewhere near my hostel block.',
                   'White', 'Apple', cats['phone'], locs['block32'], 6, users['student1'])
        l4 = lost('College ID card', 'Lost near the main gate while entering campus.',
                   '', '', cats['id_card'], locs['main_gate'], 4, users['student1'])
        l5 = lost('Red backpack', 'Lost somewhere in the mall, had my notes inside.',
                   'Red', '', cats['bags'], locs['uni_mall'], 10, users['student2'])
        l6 = lost('Physics textbook', 'Left it in a classroom in Block 34.',
                   '', '', cats['books'], locs['block34'], 8, users['student2'])

        found('Black laptop found in library', 'Found on a reading hall desk, Dell brand.',
              'Black', 'Dell', cats['laptop'], locs['library'], 4, users['student2'], [
                  ('What sticker is on the laptop lid?', 'Linux penguin sticker'),
                  ('Is the charger with it?', 'No charger just the laptop'),
              ], photo_name='item-macbook.jpg')
        found('Blue bottle found at sports complex', 'Found near the basketball court.',
              'Blue', 'Hydro Flask', cats['bottles'], locs['sports_complex'], 2, users['security'], [
                  ("What's on the bottle cap?", 'Nothing, plain cap'),
                  ('Any stickers on the bottle?', 'A small flower sticker'),
              ], photo_name='item-bottle.jpg')
        found('White phone found near Block 32', 'Found on the ground near the hostel entrance.',
              'White', 'Apple', cats['phone'], locs['block32'], 5, users['student2'], [
                  ("What color is the phone case?", 'Clear case'),
                  ('What is the lock screen wallpaper?', 'A mountain photo'),
              ])
        found('ID card found at main gate', 'Security found this ID card on the ground.',
              '', '', cats['id_card'], locs['main_gate'], 3, users['security'], [
                  ('What name is printed on the ID?', 'Student One'),
                  ("What does the ID number start with?", 'Starts with 12'),
              ], photo_name='item-wallet.jpg')
        found('Grey jacket found at girls hostel', 'Found hanging on a common-room chair.',
              'Grey', '', cats['clothing'], locs['girls_hostel'], 2, users['student2'], [
                  ('What color is the jacket lining?', 'Checked red lining'),
                  ('Any logo on the jacket?', 'No logo'),
              ])
        found('Set of keys found at boys hostel', 'Found near the hostel entrance gate.',
              '', '', cats['keys'], locs['boys_hostel'], 1, users['security'], [
                  ('How many keys are on the ring?', 'Three keys and a fob'),
                  ('What color is the keychain?', 'Blue keychain'),
              ])

        for item in Item.objects.filter(kind=Item.KIND_LOST):
            run_matching_for_item(item)

        self.stdout.write(f'Created {Item.objects.filter(kind=Item.KIND_LOST).count()} lost and '
                           f'{Item.objects.filter(kind=Item.KIND_FOUND).count()} found items.')
