from django.core.management.base import BaseCommand
from projects.creator.models import Video

VIDEOS = [
    {
        'title': 'Mass (HD) - Full Movie',
        'description': 'Nagarjuna, Jyothika, Charmy Kaur, Rahul Dev, Raghuvaran, Sunil, Prakash Raj',
        'instructor': 'S. S. Rajamouli',
        'duration': '2h 28m',
        'category': 'Film',
        'price': 199,
        'youtube_id': 'c6SJid71K20',
    },
    {
        'title': 'Gangnam Style',
        'description': "PSY's iconic global hit music video",
        'instructor': 'PSY',
        'duration': '4m 13s',
        'category': 'Music',
        'price': 99,
        'youtube_id': '9bZkp7q19f0',
    },
    {
        'title': 'Despacito',
        'description': 'Luis Fonsi ft. Daddy Yankee — record-breaking Latin hit',
        'instructor': 'Luis Fonsi',
        'duration': '4m 42s',
        'category': 'Music',
        'price': 149,
        'youtube_id': 'kJQP7kiw5Fk',
    },
]


class Command(BaseCommand):
    help = 'Seed creator videos from data.json'

    def handle(self, *args, **kwargs):
        created = 0
        for v in VIDEOS:
            _, is_new = Video.objects.get_or_create(youtube_id=v['youtube_id'], defaults=v)
            if is_new:
                created += 1
        self.stdout.write(self.style.SUCCESS(
            f'Done. {created} created, {len(VIDEOS) - created} already existed.'
        ))
