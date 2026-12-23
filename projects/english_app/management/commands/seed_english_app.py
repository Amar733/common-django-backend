import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from projects.english_app.models import (
    Exercise,
    LESSON_TYPE_CHOICES,
    Lesson,
    Module,
    QUESTION_TYPE_CHOICES,
)

LEVEL_FILES = (
    ('beginner', 'beginner.json'),
    ('medium', 'medium.json'),
    ('expert', 'expert.json'),
)

VALID_LESSON_TYPES = {choice[0] for choice in LESSON_TYPE_CHOICES}
VALID_QUESTION_TYPES = {choice[0] for choice in QUESTION_TYPE_CHOICES}
DEFAULT_XP_BY_LEVEL = {
    'beginner': 10,
    'medium': 15,
    'expert': 20,
}


def load_seed_modules(seed_dir=None):
    base_dir = Path(seed_dir) if seed_dir else Path(__file__).resolve().parents[2] / 'seed_data'
    all_modules = []
    for level, filename in LEVEL_FILES:
        file_path = base_dir / filename
        if not file_path.exists():
            raise CommandError(f'Missing seed data file: {file_path}')
        try:
            payload = json.loads(file_path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            raise CommandError(f'Invalid JSON in {file_path}: {exc}') from exc

        modules = payload.get('modules')
        if not isinstance(modules, list) or not modules:
            raise CommandError(f'{file_path} must contain a non-empty "modules" list')

        for module in modules:
            module_level = module.get('level', level)
            if module_level != level:
                raise CommandError(
                    f'Module "{module.get("slug")}" in {filename} has mismatched level "{module_level}"'
                )
            module['level'] = level
            all_modules.append(module)
    return all_modules


def validate_seed_modules(modules):
    seen_module_slugs = set()
    seen_lesson_codes = set()
    seen_exercise_codes = set()

    for module in modules:
        slug = str(module.get('slug', '')).strip()
        if not slug:
            raise CommandError(f'Module missing slug: {module}')
        if slug in seen_module_slugs:
            raise CommandError(f'Duplicate module slug: {slug}')
        seen_module_slugs.add(slug)

        if not module.get('title'):
            raise CommandError(f'Module "{slug}" missing title')

        lessons = module.get('lessons')
        if not isinstance(lessons, list) or not lessons:
            raise CommandError(f'Module "{slug}" must define a non-empty "lessons" list')

        for lesson_order, lesson in enumerate(lessons, 1):
            code = str(lesson.get('code', '')).strip()
            if not code:
                raise CommandError(f'Lesson #{lesson_order} in module "{slug}" missing code')
            if code in seen_lesson_codes:
                raise CommandError(f'Duplicate lesson code: {code}')
            seen_lesson_codes.add(code)

            lesson_type = lesson.get('lesson_type', 'grammar')
            if lesson_type not in VALID_LESSON_TYPES:
                raise CommandError(f'Lesson "{code}" has invalid lesson_type "{lesson_type}"')

            content = lesson.get('content', {})
            if not isinstance(content, dict):
                raise CommandError(f'Lesson "{code}" content must be an object')
            if lesson_type == 'reading' and not str(content.get('passage', '')).strip():
                raise CommandError(f'Reading lesson "{code}" must include content.passage')

            exercises = lesson.get('exercises')
            if not isinstance(exercises, list) or not exercises:
                raise CommandError(f'Lesson "{code}" must define a non-empty "exercises" list')

            has_listening = False
            has_speaking = False
            for ex_order, ex in enumerate(exercises, 1):
                ex_code = str(ex.get('code', '')).strip()
                if not ex_code:
                    raise CommandError(f'Exercise #{ex_order} in lesson "{code}" missing code')
                if ex_code in seen_exercise_codes:
                    raise CommandError(f'Duplicate exercise code: {ex_code}')
                seen_exercise_codes.add(ex_code)

                q_type = ex.get('question_type', 'mcq')
                if q_type not in VALID_QUESTION_TYPES:
                    raise CommandError(f'Exercise "{ex_code}" has invalid question_type "{q_type}"')
                if q_type == 'listening':
                    has_listening = True
                if q_type == 'speaking':
                    has_speaking = True

                prompt = str(ex.get('prompt', '')).strip()
                answer = str(ex.get('correct_answer', '')).strip()
                if not prompt:
                    raise CommandError(f'Exercise "{ex_code}" missing prompt')
                if not answer:
                    raise CommandError(f'Exercise "{ex_code}" missing correct_answer')

                options = ex.get('options', [])
                if not isinstance(options, list):
                    raise CommandError(f'Exercise "{ex_code}" options must be a list')
                metadata = ex.get('metadata', {})
                if not isinstance(metadata, dict):
                    raise CommandError(f'Exercise "{ex_code}" metadata must be an object')

                if q_type == 'mcq' and not options:
                    raise CommandError(f'MCQ exercise "{ex_code}" must have non-empty options')
                if q_type == 'word_order' and len(options) < 2:
                    raise CommandError(f'word_order exercise "{ex_code}" must have at least 2 word chips in options')
                if q_type == 'matching':
                    pairs = metadata.get('pairs')
                    if not isinstance(pairs, list) or len(pairs) < 2:
                        raise CommandError(f'matching exercise "{ex_code}" must define at least 2 metadata.pairs')
                    for pair in pairs:
                        if not isinstance(pair, dict) or not str(pair.get('left', '')).strip() or not str(pair.get('right', '')).strip():
                            raise CommandError(f'matching exercise "{ex_code}" has invalid pair {pair}')
                if q_type in ('mcq', 'fill_blank') and options and answer not in options:
                    raise CommandError(
                        f'Exercise "{ex_code}" correct_answer "{answer}" is not in options {options}'
                    )

                accepted = ex.get('accepted_answers', [])
                if not isinstance(accepted, list):
                    raise CommandError(f'Exercise "{ex_code}" accepted_answers must be a list')

            if not has_listening:
                raise CommandError(f'Lesson "{code}" must include at least one listening exercise')
            if not has_speaking:
                raise CommandError(f'Lesson "{code}" must include at least one speaking exercise')


class Command(BaseCommand):
    help = 'Seed English learning curriculum from JSON files in seed_data/'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Validate seed JSON files without modifying the database.',
        )

    def handle(self, *args, **options):
        modules = load_seed_modules()
        validate_seed_modules(modules)

        total_modules = len(modules)
        total_lessons = sum(len(m['lessons']) for m in modules)
        total_exercises = sum(len(l['exercises']) for m in modules for l in m['lessons'])

        if options['dry_run']:
            self.stdout.write(self.style.SUCCESS(
                f'Validated {total_modules} modules, {total_lessons} lessons, and {total_exercises} exercises (dry run).'
            ))
            return

        with transaction.atomic():
            for module_data in modules:
                level = module_data['level']
                module, _ = Module.objects.update_or_create(
                    slug=module_data['slug'],
                    defaults={
                        'level': level,
                        'title': module_data['title'],
                        'description': module_data.get('description', ''),
                        'order': module_data['order'],
                        'is_active': True,
                    },
                )

                for lesson_order, lesson_data in enumerate(module_data['lessons'], 1):
                    lesson_code = lesson_data['code']
                    lesson_defaults = {
                        'module': module,
                        'title': lesson_data['title'],
                        'lesson_type': lesson_data.get('lesson_type', 'grammar'),
                        'summary': lesson_data.get('summary', ''),
                        'content': lesson_data.get('content', {}),
                        'order': lesson_data.get('order', lesson_order),
                        'xp_reward': lesson_data.get('xp_reward', DEFAULT_XP_BY_LEVEL[level]),
                        'is_active': True,
                    }
                    lesson = Lesson.objects.filter(code=lesson_code).first()
                    if lesson is None:
                        legacy_lesson = Lesson.objects.filter(
                            module=module,
                            order=lesson_defaults['order'],
                            code__isnull=True,
                        ).first()
                        if legacy_lesson is not None:
                            legacy_lesson.code = lesson_code
                            for field, value in lesson_defaults.items():
                                setattr(legacy_lesson, field, value)
                            legacy_lesson.save()
                            lesson = legacy_lesson
                        else:
                            lesson = Lesson.objects.create(code=lesson_code, **lesson_defaults)
                    else:
                        for field, value in lesson_defaults.items():
                            setattr(lesson, field, value)
                        lesson.save()

                    for ex_order, ex_data in enumerate(lesson_data['exercises'], 1):
                        ex_code = ex_data['code']
                        ex_defaults = {
                            'lesson': lesson,
                            'question_type': ex_data['question_type'],
                            'prompt': ex_data['prompt'],
                            'speech_text': ex_data.get('speech_text', ''),
                            'options': ex_data.get('options', []),
                            'correct_answer': ex_data['correct_answer'],
                            'accepted_answers': ex_data.get('accepted_answers', []),
                            'metadata': ex_data.get('metadata', {}),
                            'explanation': ex_data.get('explanation', ''),
                            'order': ex_data.get('order', ex_order),
                        }
                        exercise = Exercise.objects.filter(code=ex_code).first()
                        if exercise is None:
                            legacy_ex = Exercise.objects.filter(
                                lesson=lesson,
                                order=ex_defaults['order'],
                                code__isnull=True,
                            ).first()
                            if legacy_ex is not None:
                                legacy_ex.code = ex_code
                                for field, value in ex_defaults.items():
                                    setattr(legacy_ex, field, value)
                                legacy_ex.save()
                                exercise = legacy_ex
                            else:
                                Exercise.objects.create(code=ex_code, **ex_defaults)
                        else:
                            for field, value in ex_defaults.items():
                                setattr(exercise, field, value)
                            exercise.save()

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {total_modules} modules, {total_lessons} lessons, and {total_exercises} exercises.'
        ))
