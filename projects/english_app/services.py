from django.db import transaction
from django.db.models import F, Prefetch
from django.utils import timezone
import re
from difflib import SequenceMatcher

from .models import Exercise, Module, Lesson, User, UserLessonProgress


VALID_LEVELS = ('beginner', 'medium', 'expert')

LEVEL_DETAILS = {
    'beginner': {
        'label': 'Beginner',
        'description': 'Build confidence with everyday vocabulary and basic grammar.',
    },
    'medium': {
        'label': 'Medium',
        'description': 'Develop practical communication skills for stories and work.',
    },
    'expert': {
        'label': 'Expert',
        'description': 'Master nuance, persuasive communication, and advanced grammar.',
    },
}


def validate_level(level):
    if level not in VALID_LEVELS:
        return False, 'Level must be one of: beginner, medium, expert'
    return True, None


class InvalidSubmission(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def normalize_speech(text):
    return re.sub(r'[^\w\s]', '', str(text).lower()).strip().split()


def grade_speech(transcript, target):
    spoken_words = normalize_speech(transcript)
    target_words = normalize_speech(target)
    if not target_words:
        return {
            'transcript': str(transcript).strip(),
            'accuracy_score': 100 if not spoken_words else 0,
            'missing_words': [],
            'extra_words': spoken_words,
            'passed': not spoken_words,
        }

    matches = SequenceMatcher(None, target_words, spoken_words).get_matching_blocks()
    matched_target = set()
    matched_spoken = set()
    for block in matches:
        if block.size:
            matched_target.update(range(block.a, block.a + block.size))
            matched_spoken.update(range(block.b, block.b + block.size))

    missing_words = [word for index, word in enumerate(target_words) if index not in matched_target]
    extra_words = [word for index, word in enumerate(spoken_words) if index not in matched_spoken]
    accuracy = round((len(matched_target) / len(target_words)) * 100)
    accuracy = min(100, accuracy)
    return {
        'transcript': str(transcript).strip(),
        'accuracy_score': accuracy,
        'missing_words': missing_words,
        'extra_words': extra_words,
        'passed': accuracy >= 60,
    }


@transaction.atomic
def submit_speaking_answer(user, exercise, transcript):
    target = exercise.correct_answer
    grade = grade_speech(transcript, target)
    progress, _ = UserLessonProgress.objects.select_for_update().get_or_create(
        user=user,
        lesson=exercise.lesson,
        defaults={'is_completed': False, 'completed_at': None},
    )
    was_completed = progress.is_completed
    is_completed = grade['passed']

    progress.attempts += 1
    progress.last_score = grade['accuracy_score']
    progress.best_score = max(progress.best_score, grade['accuracy_score'])
    if is_completed:
        progress.is_completed = True
        if progress.completed_at is None:
            progress.completed_at = timezone.now()
    progress.save()

    xp_awarded = 0
    if is_completed and not was_completed:
        updated = User.objects.filter(pk=user.pk).update(
            xp=F('xp') + exercise.lesson.xp_reward,
        )
        if updated:
            xp_awarded = exercise.lesson.xp_reward
    user.refresh_from_db(fields=['xp'])
    return {
        **grade,
        'exercise_id': exercise.id,
        'xp_awarded': xp_awarded,
        'total_xp': user.xp,
        'is_completed': progress.is_completed,
    }


def create_voice_chat_reply(user, scenario, transcript, turns):
    level = user.current_level
    scenario_name = str(scenario).strip() or 'Introducing Yourself'
    learner_text = str(transcript).strip() or 'Hello'
    if level == 'beginner':
        reply = f'Thanks for sharing. In this {scenario_name} scenario, try saying: "Hello, my name is ____. Nice to meet you."'
        tip = 'Use a clear subject and verb, such as "I am" or "My name is".'
    elif level == 'medium':
        reply = f'That is clear. To continue the {scenario_name} scenario, add one reason or plan: "I would like to..., and I can..."'
        tip = 'Use a complete sentence and connect reasons with "because" or "and".'
    else:
        reply = f'Consider your response in the {scenario_name} scenario with one qualification: "From my perspective, ... because ...; however, ..."'
        tip = 'Use a measured qualification such as "from my perspective" or "however".'
    return {
        'scenario': scenario_name,
        'user_transcript': learner_text,
        'reply_text': reply,
        'grammar_tip': tip,
        'turn_count': len(turns) + 1,
    }


@transaction.atomic
def submit_lesson_answers(user, lesson, answers):
    exercises = list(
        Exercise.objects.select_for_update()
        .filter(lesson=lesson)
        .order_by('order', 'id')
    )

    if exercises:
        valid_ids = {exercise.id for exercise in exercises}
        submitted = {}
        for item in answers:
            if item.exercise_id in submitted:
                raise InvalidSubmission('Duplicate exercise ID in submission')
            submitted[item.exercise_id] = item.answer
        invalid_ids = [exercise_id for exercise_id in submitted if exercise_id not in valid_ids]
        if invalid_ids:
            raise InvalidSubmission('One or more exercise IDs do not belong to this lesson')

        results = []
        correct_count = 0
        for exercise in exercises:
            user_answer = submitted.get(exercise.id, '')
            is_correct = (
                str(user_answer).strip().lower()
                == exercise.correct_answer.strip().lower()
            )
            if is_correct:
                correct_count += 1
            results.append({
                'exercise_id': exercise.id,
                'is_correct': is_correct,
                'user_answer': user_answer,
                'correct_answer': exercise.correct_answer,
                'explanation': exercise.explanation,
            })

        score = round((correct_count / len(exercises)) * 100)
        passed = score >= 60
        is_completed = passed
    else:
        score = 100
        passed = True
        is_completed = True
        results = []

    progress, _ = UserLessonProgress.objects.select_for_update().get_or_create(
        user=user,
        lesson=lesson,
        defaults={
            'is_completed': False,
            'completed_at': None,
        },
    )
    was_completed = progress.is_completed

    progress.attempts += 1
    progress.last_score = score
    progress.best_score = max(progress.best_score, score)
    if is_completed:
        progress.is_completed = True
        if progress.completed_at is None:
            progress.completed_at = timezone.now()
    progress.save()

    xp_awarded = 0
    if is_completed and not was_completed:
        updated = User.objects.filter(pk=user.pk).update(
            xp=F('xp') + lesson.xp_reward,
        )
        if updated:
            xp_awarded = lesson.xp_reward

    user.refresh_from_db(fields=['xp'])
    return {
        'lesson_id': lesson.id,
        'score': score,
        'passed': passed,
        'xp_awarded': xp_awarded,
        'total_xp': user.xp,
        'is_completed': progress.is_completed,
        'results': results,
    }


def _active_modules_with_lessons():
    active_lessons = Prefetch(
        'lessons',
        queryset=Lesson.objects.filter(is_active=True).order_by('order', 'id'),
        to_attr='active_lessons',
    )
    return list(
        Module.objects.filter(is_active=True)
        .prefetch_related(active_lessons)
        .order_by('level', 'order', 'id')
    )


def get_level_summaries(user=None, modules=None):
    if modules is None:
        modules = _active_modules_with_lessons()

    modules_by_level = {level: [] for level in VALID_LEVELS}
    all_lesson_ids = []
    for module in modules:
        if module.level in modules_by_level:
            modules_by_level[module.level].append(module)
            all_lesson_ids.extend(lesson.id for lesson in module.active_lessons)

    completed_ids = set()
    if user is not None and all_lesson_ids:
        completed_ids = set(
            UserLessonProgress.objects.filter(
                user=user,
                lesson_id__in=all_lesson_ids,
                is_completed=True,
            ).values_list('lesson_id', flat=True)
        )

    level_summaries = []
    for level in VALID_LEVELS:
        level_modules = modules_by_level[level]
        lesson_ids = [
            lesson.id
            for module in level_modules
            for lesson in module.active_lessons
        ]
        total_lessons = len(lesson_ids)
        completed_lessons = 0
        completed_modules = 0

        if user is not None:
            completed_lessons = sum(1 for lid in lesson_ids if lid in completed_ids)
            for module in level_modules:
                module_lesson_ids = [lesson.id for lesson in module.active_lessons]
                if module_lesson_ids and all(
                    lesson_id in completed_ids
                    for lesson_id in module_lesson_ids
                ):
                    completed_modules += 1

        completion_percent = (
            round((completed_lessons / total_lessons) * 100)
            if total_lessons else 0
        )
        detail = LEVEL_DETAILS[level]
        level_summaries.append({
            'level': level,
            'label': detail['label'],
            'description': detail['description'],
            'module_count': len(level_modules),
            'lesson_count': total_lessons,
            **(
                {
                    'completed_lessons': completed_lessons,
                    'completion_percent': completion_percent,
                    'completed_modules': completed_modules,
                }
                if user is not None else {}
            ),
        })
    return level_summaries


def get_user_progress(user):
    modules = _active_modules_with_lessons()
    levels = get_level_summaries(user, modules=modules)
    level_order = {level_name: index for index, level_name in enumerate(VALID_LEVELS)}
    ordered_modules = sorted(
        modules,
        key=lambda module: (level_order.get(module.level, 99), module.order, module.id),
    )

    completed_ids = set(
        UserLessonProgress.objects.filter(
            user=user,
            is_completed=True,
            lesson__is_active=True,
            lesson__module__is_active=True,
        ).values_list('lesson_id', flat=True)
    )

    module_progress = []
    for module in ordered_modules:
        lesson_ids = [lesson.id for lesson in module.active_lessons]
        completed = sum(1 for lesson_id in lesson_ids if lesson_id in completed_ids)
        module_progress.append({
            'module_id': module.id,
            'title': module.title,
            'level': module.level,
            'completed_lessons': completed,
            'total_lessons': len(lesson_ids),
            'completion_percent': (
                round((completed / len(lesson_ids)) * 100)
                if lesson_ids else 0
            ),
        })

    return {
        'xp': user.xp,
        'current_level': user.current_level,
        'total_completed_lessons': len(completed_ids),
        'levels': levels,
        'modules': module_progress,
    }
