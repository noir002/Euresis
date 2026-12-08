import io
from pathlib import Path

from PIL import Image, ImageDraw

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from catalog.models import Category, Location
from core.crypto import encrypt_answer
from custody.models import CustodyRecord, Handover
from claims.models import Claim
from matching.services import run_matching_for
from items.models import Item, ItemPhoto, PrivateDetail
from items.services import process_photo

DEMO_PASSWORD = 'Demo@1234'
DEMO_EMAILS = ['student1@lpu.in', 'student2@lpu.in', 'staff1@lpu.in', 'security@lpu.in', 'admin@lpu.in']
CATEGORY_NAMES = [
    'Electronics', 'Phone', 'Laptop', 'Earbuds', 'Charger',
    'Documents', 'ID Card', 'Wallet',
    'Keys', 'Bags', 'Bottles', 'Books', 'Clothing', 'Others',
]
LOCATION_NAMES = [
    f'Block {n}' for n in range(1, 61)
] + [
    'Room 101', 'Room 202', 'Room 301',
    'Library', 'Reading Hall', 'Uni Mall',
    'Boys Hostel 1', 'Boys Hostel 2', 'Boys Hostel 3', 'Girls Hostel 1', 'Girls Hostel 2',
    'Sports Complex', 'Main Gate', 'Parking',
]


def _placeholder_photo(label, color):
    """A small generated JPEG standing in for a real found-item photo — keeps seed_demo
    self-contained instead of depending on the marketing site's own static images."""
    image = Image.new('RGB', (480, 320), color=color)
    draw = ImageDraw.Draw(image)
    draw.rectangle([20, 20, 460, 300], outline='white', width=3)
    draw.text((40, 150), label, fill='white')
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=85)
    slug = label.lower().replace(' ', '-').replace('/', '-')
    return ContentFile(buffer.getvalue(), name=f'{slug}.jpg')


def _static_photo(filename):
    """Loads a real demo photo from static/images/ (the same stock images the landing
    page's own mosaic uses) and runs it through the normal upload pipeline, so a seeded
    item looks exactly like one a real user photographed and submitted."""
    path = Path(settings.BASE_DIR) / 'static' / 'images' / filename
    with open(path, 'rb') as f:
        return process_photo(File(f, name=filename))


class Command(BaseCommand):
    help = 'Seed the database with demo categories, locations, users, and lost/found items.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Wipe existing demo data before reseeding.')

    def handle(self, *args, **options):
        if options['reset']:
            self.stdout.write('Resetting demo data...')
            self._reset()

        self.stdout.write('Seeding categories...')
        categories = self._seed_categories()
        self.stdout.write('Seeding locations...')
        locations = self._seed_locations()
        self.stdout.write('Seeding users...')
        users = self._seed_users()
        self.stdout.write('Seeding lost/found items...')
        self._seed_items(categories, locations, users)
        self.stdout.write(self.style.SUCCESS('Demo data seeded.'))

    def _reset(self):
        # Deleting the demo users cascades their reported items, claims, custody records,
        # match suggestions, handovers and notifications — everything the rest of this
        # command creates hangs off one of these five accounts.
        User.objects.filter(email__in=DEMO_EMAILS).delete()
        Location.objects.filter(name__in=LOCATION_NAMES).delete()
        Category.objects.filter(name__in=CATEGORY_NAMES).delete()

    def _seed_categories(self):
        def cat(name, parent=None, retention_days=30):
            obj, _ = Category.objects.get_or_create(name=name, parent=parent, defaults={'retention_days': retention_days})
            return obj

        electronics = cat('Electronics', retention_days=30)
        phone = cat('Phone', parent=electronics, retention_days=90)
        laptop = cat('Laptop', parent=electronics, retention_days=90)
        earbuds = cat('Earbuds', parent=electronics, retention_days=60)
        charger = cat('Charger', parent=electronics, retention_days=30)
        documents = cat('Documents', retention_days=30)
        id_card = cat('ID Card', parent=documents, retention_days=7)
        wallet = cat('Wallet', parent=documents, retention_days=30)
        keys = cat('Keys', retention_days=30)
        bags = cat('Bags', retention_days=30)
        bottles = cat('Bottles', retention_days=15)
        books = cat('Books', retention_days=30)
        clothing = cat('Clothing', retention_days=30)
        others = cat('Others', retention_days=30)

        return {
            'electronics': electronics, 'phone': phone, 'laptop': laptop, 'earbuds': earbuds, 'charger': charger,
            'documents': documents, 'id_card': id_card, 'wallet': wallet,
            'keys': keys, 'bags': bags, 'bottles': bottles, 'books': books, 'clothing': clothing, 'others': others,
        }

    def _seed_locations(self):
        def loc(name, parent=None):
            obj, _ = Location.objects.get_or_create(name=name, parent=parent)
            return obj

        # The campus has 60 numbered blocks; reporters can also type a freeform location
        # (Item.location_other) when the real spot isn't one of these.
        blocks = {n: loc(f'Block {n}') for n in range(1, 61)}
        loc('Room 101', parent=blocks[32])
        loc('Room 202', parent=blocks[32])
        loc('Room 301', parent=blocks[34])
        library = loc('Library')
        loc('Reading Hall', parent=library)
        uni_mall = loc('Uni Mall')
        boys_hostel_1 = loc('Boys Hostel 1')
        boys_hostel_2 = loc('Boys Hostel 2')
        boys_hostel_3 = loc('Boys Hostel 3')
        girls_hostel_1 = loc('Girls Hostel 1')
        girls_hostel_2 = loc('Girls Hostel 2')
        sports_complex = loc('Sports Complex')
        main_gate = loc('Main Gate')
        parking = loc('Parking')

        return {
            'block32': blocks[32], 'block34': blocks[34], 'block36': blocks[36], 'block38': blocks[38],
            'library': library,
            'uni_mall': uni_mall,
            'boys_hostel_1': boys_hostel_1, 'boys_hostel_2': boys_hostel_2, 'boys_hostel_3': boys_hostel_3,
            'girls_hostel_1': girls_hostel_1, 'girls_hostel_2': girls_hostel_2,
            'sports_complex': sports_complex, 'main_gate': main_gate, 'parking': parking,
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
        staff1 = user('staff1@lpu.in', 'Staff One', 'EMP-0001', '9000000005', [student_staff])
        security = user('security@lpu.in', 'Security Officer', '', '9000000003', [security_group])
        admin = user('admin@lpu.in', 'Admin User', '', '9000000004', [admin_group], superuser=True)

        return {'student1': student1, 'student2': student2, 'staff1': staff1, 'security': security, 'admin': admin}

    def _seed_items(self, cats, locs, users):
        if Item.objects.filter(reporter__email__in=DEMO_EMAILS).exists():
            self.stdout.write('Demo items already exist, skipping item seeding (use --reset to start over).')
            return

        now = timezone.now()

        def lost(title, description, colour, brand, category, location, days_ago, reporter):
            return Item.objects.create(
                kind=Item.KIND_LOST, title=title, description=description, colour=colour, brand=brand,
                category=category, location=location, event_time=now - timezone.timedelta(days=days_ago),
                reporter=reporter,
            )

        def found(title, description, colour, brand, category, location, days_ago, reporter, qa_pairs,
                  photo_label=None, photo_color='slategray', static_photo=None):
            item = Item.objects.create(
                kind=Item.KIND_FOUND, title=title, description=description, colour=colour, brand=brand,
                category=category, location=location, event_time=now - timezone.timedelta(days=days_ago),
                reporter=reporter,
            )
            for label, answer in qa_pairs:
                PrivateDetail.objects.create(item=item, question_label=label, answer_encrypted=encrypt_answer(answer))
            if static_photo:
                ItemPhoto.objects.create(item=item, image=_static_photo(static_photo))
            elif photo_label:
                ItemPhoto.objects.create(item=item, image=_placeholder_photo(photo_label, photo_color))
            return item

        # --- 10 lost reports — 5 have a clear matching found counterpart below ---
        l1 = lost('Black Dell laptop', 'Lost near the reading hall, has a sticker on the lid.',
                   'Black', 'Dell', cats['laptop'], locs['library'], 5, users['student1'])
        l2 = lost('Blue Hydro Flask bottle', 'Left it at the basketball court.',
                   'Blue', 'Hydro Flask', cats['bottles'], locs['sports_complex'], 3, users['student1'])
        l3 = lost('White iPhone', 'Dropped somewhere near my hostel block.',
                   'White', 'Apple', cats['phone'], locs['block32'], 6, users['student1'])
        l4 = lost('College ID card', 'Lost near the main gate while entering campus.',
                   '', '', cats['id_card'], locs['main_gate'], 4, users['student1'])
        l5 = lost('Set of silver keys', 'Lost somewhere around the hostel entrance, has a blue fob.',
                   'Silver', '', cats['keys'], locs['boys_hostel_1'], 1, users['student2'])
        l6 = lost('Red backpack', 'Lost somewhere in the mall, had my notes inside.',
                   'Red', '', cats['bags'], locs['uni_mall'], 10, users['student2'])
        l7 = lost('Physics textbook', 'Left it in a classroom in Block 34.',
                   '', '', cats['books'], locs['block34'], 8, users['staff1'])
        l8 = lost('Black leather wallet', 'Lost somewhere near the library entrance.',
                   'Black', '', cats['wallet'], locs['library'], 7, users['student1'])
        l9 = lost('Wireless earbuds', 'Left them charging in a common room in Block 38.',
                   'White', '', cats['earbuds'], locs['block38'], 9, users['student2'])
        l10 = lost('Grey hoodie', 'Left it in the common room, has a zip pocket.',
                    'Grey', '', cats['clothing'], locs['girls_hostel_1'], 12, users['staff1'])

        # --- 10 found reports ---
        f1 = found('Black laptop found in library', 'Found on a reading hall desk, Dell brand.',
                    'Black', 'Dell', cats['laptop'], locs['library'], 4, users['staff1'], [
                        ('What sticker is on the laptop lid?', 'Linux penguin sticker'),
                        ('Is the charger with it?', 'No charger just the laptop'),
                    ], static_photo='item-macbook.jpg')
        f2 = found('Blue bottle found at sports complex', 'Found near the basketball court.',
                    'Blue', 'Hydro Flask', cats['bottles'], locs['sports_complex'], 2, users['security'], [
                        ("What's on the bottle cap?", 'Nothing, plain cap'),
                        ('Any stickers on the bottle?', 'A small flower sticker'),
                    ], static_photo='item-bottle.jpg')
        f3 = found('White phone found near Block 32', 'Found on the ground near the hostel entrance.',
                    'White', 'Apple', cats['phone'], locs['block32'], 5, users['student2'], [
                        ("What color is the phone case?", 'No case, bare phone'),
                        ('What is the lock screen wallpaper?', 'A mountain photo'),
                    ], static_photo='item-phone.webp')
        f4 = found('ID card found at main gate', 'Security found this ID card on the ground.',
                    '', '', cats['id_card'], locs['main_gate'], 3, users['staff1'], [
                        ('What name is printed on the ID?', 'Student One'),
                        ("What does the ID number start with?", 'Starts with 12'),
                    ], static_photo='item-id-card.jpg')
        f5 = found('Set of keys found at boys hostel', 'Found near the hostel entrance gate.',
                    'Silver', '', cats['keys'], locs['boys_hostel_1'], 1, users['security'], [
                        ('How many keys are on the ring?', 'Three keys and a car key fob'),
                        ('What color is the clip or cap on the ring?', 'Silver carabiner clip, one key has a green cap'),
                    ], static_photo='item-keys.png')
        f6 = found('Grey jacket found at girls hostel', 'Left behind on a waiting-area chair.',
                    'Grey', '', cats['clothing'], locs['girls_hostel_2'], 2, users['student2'], [
                        ('What type of closure does the jacket have?', 'Zip front'),
                        ('Any logo on the jacket?', 'No logo'),
                    ], static_photo='item-jacket.webp')
        f7 = found('Black backpack found at Uni Mall', 'Left behind near the food court seating.',
                    'Black', 'The North Face', cats['bags'], locs['uni_mall'], 1, users['student1'], [
                        ('What color is the zip pull on the main pocket?', 'Black'),
                        ('Any logo visible on the front pocket?', 'The North Face logo'),
                    ], static_photo='item-backpack.jpg')
        f8 = found('Charger found at Block 38', 'Found plugged into a common room socket.',
                    'White', 'Apple', cats['charger'], locs['block38'], 1, users['staff1'], [
                        ('What type of connector does the cable have?', 'USB-A'),
                        ('Is it the block, the cable, or both?', 'Both the wall block and the cable'),
                    ], static_photo='item-charger.webp')
        f9 = found('Scientific calculator found in the library', 'Found tucked in a reading hall shelf.',
                    'Black', 'Casio', cats['books'], locs['library'], 2, users['security'], [
                        ('What brand is the calculator?', 'Casio'),
                        ('Anything written on the back?', 'A name and roll number in marker'),
                    ], static_photo='item-calculator.jpg')
        f10 = found('Earbuds case found at Block 36', 'Found on a bench outside the common room.',
                     'White', 'Apple', cats['earbuds'], locs['block36'], 1, users['student1'], [
                         ('What color is the charging case?', 'White'),
                         ('Any stickers on the case?', 'A small star sticker'),
                     ], static_photo='item-airpods.jpg')

        for item in Item.objects.filter(kind=Item.KIND_LOST):
            run_matching_for(item)

        self._seed_in_progress_claim(f3, l3, claimant=users['student1'], officer=users['security'])
        self._seed_in_progress_claim(f5, l5, claimant=users['student2'], officer=users['security'])
        self._seed_completed_handover(f1, l1, claimant=users['student2'], officer=users['security'])
        self._seed_near_disposal_item(f2, officer=users['security'])

        for item in (f4, f6, f9):
            CustodyRecord.objects.create(
                item=item, from_holder=item.finder_note, to_holder='Security custody',
                actor=users['security'], shelf_location='Shelf A1',
            )
            item.status = 'IN_CUSTODY'
            item.save(update_fields=['status'])

        self.stdout.write(
            f'Created {Item.objects.filter(kind=Item.KIND_LOST).count()} lost and '
            f'{Item.objects.filter(kind=Item.KIND_FOUND).count()} found items.'
        )

    def _seed_in_progress_claim(self, found_item, lost_item, claimant, officer):
        """A claim that has passed hidden-detail verification and is sitting in the Security
        claims-review queue awaiting a decision — Phase 8's "2 claims in progress"."""
        Claim.objects.create(
            found_item=found_item, claimant=claimant, lost_item=lost_item,
            status='PASSED', score=0.85, attempts=1,
        )
        found_item.status = 'CLAIM_PENDING'
        found_item.save(update_fields=['status'])
        CustodyRecord.objects.create(
            item=found_item, from_holder=found_item.finder_note, to_holder='Security custody',
            actor=officer, shelf_location='Shelf B2',
        )

    def _seed_completed_handover(self, found_item, lost_item, claimant, officer):
        """A full report -> match -> claim -> verify -> approve -> OTP handover -> receipt
        flow, already finished — Phase 8's "1 completed handover"."""
        now = timezone.now()
        claim = Claim.objects.create(
            found_item=found_item, claimant=claimant, lost_item=lost_item,
            status='COMPLETED', score=1.0, attempts=1, decided_by=officer, decided_at=now,
        )
        CustodyRecord.objects.create(item=found_item, from_holder='', to_holder='Security custody', actor=officer, shelf_location='Shelf A3')
        Handover.objects.create(
            claim=claim, officer=officer, id_checked=True, completed_at=now,
            proof_photo=_placeholder_photo('Handover Proof', '#15803d'),
        )
        CustodyRecord.objects.create(item=found_item, from_holder='Security custody', to_holder=claimant.get_full_name(), actor=officer)
        found_item.status = 'HANDED_OVER'
        found_item.save(update_fields=['status'])
        lost_item.status = 'RESOLVED'
        lost_item.save(update_fields=['status'])

    def _seed_near_disposal_item(self, found_item, officer):
        """Logged into custody long enough ago that it's now within the retention warning
        window — Phase 8's "1 item near disposal" (shows up on the Security dashboard and
        age_items's warning pass without needing to actually run the command)."""
        found_item.status = 'IN_CUSTODY'
        found_item.save(update_fields=['status'])
        retention_days = found_item.category.retention_days if found_item.category else 30
        days_ago = max(retention_days - 5, 1)
        record = CustodyRecord.objects.create(
            item=found_item, from_holder='', to_holder='Security custody', actor=officer, shelf_location='Shelf C4',
        )
        CustodyRecord.objects.filter(pk=record.pk).update(created_at=timezone.now() - timezone.timedelta(days=days_ago))
