from datetime import timedelta
import json
import os
import random
import re
from difflib import SequenceMatcher
from urllib import error as urllib_error, request as urllib_request

from django.db import transaction
from django.db.models import F, Prefetch
from django.utils import timezone

from .models import (
    Exercise,
    Lesson,
    Module,
    User,
    UserDailyActivity,
    UserLessonProgress,
    UserMistake,
)
from .voice_scenarios import VOICE_SCENARIOS, get_scenario_by_identifier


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

_SPEECH_PREFIX_RE = re.compile(
    r'^(?:listen and repeat|listen carefully|listen|say|repeat)\s*:\s*',
    re.IGNORECASE,
)


def validate_level(level):
    if level not in VALID_LEVELS:
        return False, 'Level must be one of: beginner, medium, expert'
    return True, None


class InvalidSubmission(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


class LessonLocked(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def normalize_speech(text):
    return re.sub(r'[^\w\s]', '', str(text).lower()).strip().split()


def _normalize_text_answer(text):
    return ' '.join(str(text).strip().lower().split())


def _candidate_answers(exercise):
    candidates = [exercise.correct_answer]
    if isinstance(exercise.accepted_answers, list):
        for item in exercise.accepted_answers:
            text = str(item).strip()
            if text and text not in candidates:
                candidates.append(text)
    return candidates


def get_exercise_speech_text(exercise):
    """Return clean text for TTS playback without instruction prefixes."""
    if exercise.question_type not in ('listening', 'speaking'):
        return ''
    explicit = str(getattr(exercise, 'speech_text', '') or '').strip()
    if explicit:
        return explicit
    prompt = str(exercise.prompt or '').strip()
    cleaned = _SPEECH_PREFIX_RE.sub('', prompt).strip()
    return cleaned or prompt


def _grade_speech_against_candidates(transcript, exercise):
    best = None
    for candidate in _candidate_answers(exercise):
        result = grade_speech(transcript, candidate)
        if best is None or result['accuracy_score'] > best['accuracy_score']:
            best = result
    return best or grade_speech(transcript, exercise.correct_answer)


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


def _active_modules_with_lessons():
    active_lessons = Prefetch(
        'lessons',
        queryset=Lesson.objects.filter(is_active=True).order_by('order', 'id'),
        to_attr='active_lessons',
    )
    level_order = {level_name: index for index, level_name in enumerate(VALID_LEVELS)}
    modules = list(
        Module.objects.filter(is_active=True)
        .prefetch_related(active_lessons)
        .order_by('level', 'order', 'id')
    )
    modules.sort(key=lambda m: (level_order.get(m.level, 99), m.order, m.id))
    return modules


def get_curriculum_unlock_state(user=None, modules=None):
    """
    Compute strict Duolingo-style sequential unlocking:
    - Levels unlock in order: beginner -> medium -> expert.
    - Modules unlock sequentially inside each unlocked level.
    - Lessons unlock sequentially inside each unlocked module.
    """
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

    level_state = {}
    module_state = {}
    lesson_state = {}
    next_lesson = None
    ordered_lessons = []

    previous_level_completed = True
    previous_level_label = None

    for level in VALID_LEVELS:
        level_modules = modules_by_level[level]
        level_lesson_ids = [
            lesson.id
            for module in level_modules
            for lesson in module.active_lessons
        ]
        total_lessons = len(level_lesson_ids)
        completed_lessons = sum(1 for lid in level_lesson_ids if lid in completed_ids)
        level_order_map = {lvl: idx for idx, lvl in enumerate(VALID_LEVELS)}
        placement_level = (
            getattr(user, 'placement_unlocked_level', '') if user is not None else ''
        )
        placement_unlocked = bool(
            placement_level in level_order_map
            and level_order_map[level] <= level_order_map[placement_level]
        )
        is_level_unlocked = True if user is None else (previous_level_completed or placement_unlocked)
        is_level_completed = bool(total_lessons) and completed_lessons == total_lessons
        level_lock_reason = (
            None
            if is_level_unlocked
            else f'Complete {previous_level_label} to unlock {LEVEL_DETAILS[level]["label"]}.'
        )

        completed_modules = 0
        previous_module_completed = True
        previous_module_title = None

        for module in level_modules:
            module_lessons = module.active_lessons
            module_lesson_ids = [lesson.id for lesson in module_lessons]
            module_completed_count = sum(1 for lid in module_lesson_ids if lid in completed_ids)
            is_module_completed = bool(module_lesson_ids) and module_completed_count == len(module_lesson_ids)
            if is_module_completed:
                completed_modules += 1

            if user is None:
                is_module_unlocked = True
                module_lock_reason = None
            elif not is_level_unlocked:
                is_module_unlocked = False
                module_lock_reason = level_lock_reason
            elif not previous_module_completed:
                is_module_unlocked = False
                module_lock_reason = f'Complete "{previous_module_title}" to unlock this module.'
            else:
                is_module_unlocked = True
                module_lock_reason = None

            module_state[module.id] = {
                'is_unlocked': is_module_unlocked,
                'is_completed': is_module_completed,
                'completed_lessons': module_completed_count,
                'total_lessons': len(module_lesson_ids),
                'completion_percent': (
                    round((module_completed_count / len(module_lesson_ids)) * 100)
                    if module_lesson_ids else 0
                ),
                'lock_reason': module_lock_reason,
            }

            previous_lesson_completed = True
            previous_lesson_title = None
            for lesson in module_lessons:
                ordered_lessons.append((level, module, lesson))
                is_lesson_completed = lesson.id in completed_ids

                if user is None:
                    is_lesson_unlocked = True
                    lesson_lock_reason = None
                elif not is_module_unlocked:
                    is_lesson_unlocked = False
                    lesson_lock_reason = module_lock_reason
                elif not previous_lesson_completed:
                    is_lesson_unlocked = False
                    lesson_lock_reason = f'Complete "{previous_lesson_title}" to unlock this lesson.'
                else:
                    is_lesson_unlocked = True
                    lesson_lock_reason = None

                is_current = False
                if user is not None and next_lesson is None and is_lesson_unlocked and not is_lesson_completed:
                    is_current = True
                    next_lesson = {
                        'lesson_id': lesson.id,
                        'title': lesson.title,
                        'lesson_type': lesson.lesson_type,
                        'module_id': module.id,
                        'module_title': module.title,
                        'level': level,
                        'xp_reward': lesson.xp_reward,
                    }

                lesson_state[lesson.id] = {
                    'is_unlocked': is_lesson_unlocked,
                    'is_completed': is_lesson_completed,
                    'is_current': is_current,
                    'lock_reason': lesson_lock_reason,
                }

                previous_lesson_completed = is_lesson_completed
                previous_lesson_title = lesson.title

            if module_lesson_ids:
                previous_module_completed = is_module_completed
                previous_module_title = module.title

        level_state[level] = {
            'is_unlocked': is_level_unlocked,
            'is_completed': is_level_completed,
            'completed_lessons': completed_lessons,
            'lesson_count': total_lessons,
            'module_count': len(level_modules),
            'completed_modules': completed_modules,
            'completion_percent': (
                round((completed_lessons / total_lessons) * 100)
                if total_lessons else 0
            ),
            'lock_reason': level_lock_reason,
        }

        if total_lessons > 0:
            previous_level_completed = is_level_completed
        previous_level_label = LEVEL_DETAILS[level]['label']

    next_lesson_after = {}
    for index, (_, _, lesson) in enumerate(ordered_lessons):
        if index + 1 < len(ordered_lessons):
            next_lesson_after[lesson.id] = ordered_lessons[index + 1][2].id
        else:
            next_lesson_after[lesson.id] = None

    return {
        'modules': modules,
        'completed_ids': completed_ids,
        'levels': level_state,
        'module_state': module_state,
        'lesson_state': lesson_state,
        'next_lesson': next_lesson,
        'next_lesson_after': next_lesson_after,
    }


def ensure_lesson_unlocked(user, lesson, unlock_state=None):
    state = unlock_state or get_curriculum_unlock_state(user)
    info = state['lesson_state'].get(lesson.id)
    if info is not None and not info['is_unlocked']:
        raise LessonLocked(info['lock_reason'] or 'Complete the previous lesson first.')
    return state


def _normalize_word_tokens(text):
    return re.sub(r'[^\w\s\']', '', str(text).lower()).strip().split()


def get_public_exercise_metadata(exercise):
    """Expose safe client metadata without leaking answer mappings."""
    meta = exercise.metadata if isinstance(exercise.metadata, dict) else {}
    if exercise.question_type == 'matching':
        pairs = meta.get('pairs') if isinstance(meta.get('pairs'), list) else []
        left_items = [str(p.get('left', '')).strip() for p in pairs if isinstance(p, dict) and p.get('left')]
        right_items = [str(p.get('right', '')).strip() for p in pairs if isinstance(p, dict) and p.get('right')]
        rng = random.Random(f'match-{exercise.id}')
        rng.shuffle(right_items)
        return {
            'left_items': left_items,
            'right_items': right_items,
        }
    return {}


def _expected_matching_map(exercise):
    meta = exercise.metadata if isinstance(exercise.metadata, dict) else {}
    pairs = meta.get('pairs') if isinstance(meta.get('pairs'), list) else []
    if pairs:
        return {
            _normalize_text_answer(p['left']): _normalize_text_answer(p['right'])
            for p in pairs
            if isinstance(p, dict) and 'left' in p and 'right' in p
        }
    try:
        parsed = json.loads(exercise.correct_answer)
        if isinstance(parsed, dict):
            return {
                _normalize_text_answer(k): _normalize_text_answer(v)
                for k, v in parsed.items()
            }
    except (json.JSONDecodeError, TypeError):
        pass
    return {}


def _parse_user_matching_map(user_answer):
    if isinstance(user_answer, dict):
        raw = user_answer
    else:
        try:
            raw = json.loads(str(user_answer))
        except (json.JSONDecodeError, TypeError):
            return None
    if not isinstance(raw, dict):
        return None
    return {
        _normalize_text_answer(k): _normalize_text_answer(v)
        for k, v in raw.items()
    }


def grade_exercise_answer(exercise, user_answer):
    if exercise.question_type in ('speaking', 'listening'):
        speech = _grade_speech_against_candidates(user_answer, exercise)
        return {
            'exercise_id': exercise.id,
            'is_correct': speech['passed'],
            'user_answer': speech['transcript'],
            'correct_answer': exercise.correct_answer,
            'explanation': exercise.explanation,
            'accuracy_score': speech['accuracy_score'],
            'missing_words': speech['missing_words'],
            'extra_words': speech['extra_words'],
        }

    if exercise.question_type == 'word_order':
        user_tokens = _normalize_word_tokens(user_answer)
        is_correct = any(
            user_tokens == _normalize_word_tokens(candidate)
            for candidate in _candidate_answers(exercise)
        )
        return {
            'exercise_id': exercise.id,
            'is_correct': is_correct,
            'user_answer': str(user_answer).strip(),
            'correct_answer': exercise.correct_answer,
            'explanation': exercise.explanation,
        }

    if exercise.question_type == 'matching':
        expected_map = _expected_matching_map(exercise)
        user_map = _parse_user_matching_map(user_answer)
        is_correct = bool(expected_map) and user_map == expected_map
        meta = exercise.metadata if isinstance(exercise.metadata, dict) else {}
        pairs = meta.get('pairs') if isinstance(meta.get('pairs'), list) else []
        display_answer = (
            ', '.join(f'{p["left"]} → {p["right"]}' for p in pairs if isinstance(p, dict) and 'left' in p and 'right' in p)
            or exercise.correct_answer
        )
        return {
            'exercise_id': exercise.id,
            'is_correct': is_correct,
            'user_answer': str(user_answer).strip(),
            'correct_answer': display_answer,
            'explanation': exercise.explanation,
        }

    normalized_user = _normalize_text_answer(user_answer)
    is_correct = any(
        normalized_user == _normalize_text_answer(candidate)
        for candidate in _candidate_answers(exercise)
    )
    return {
        'exercise_id': exercise.id,
        'is_correct': is_correct,
        'user_answer': str(user_answer),
        'correct_answer': exercise.correct_answer,
        'explanation': exercise.explanation,
    }


def check_exercise_answer(user, exercise, user_answer):
    ensure_lesson_unlocked(user, exercise.lesson)
    return grade_exercise_answer(exercise, user_answer)


def _sync_unlocked_level(user, before_state, after_state):
    before_unlocked_levels = {
        lvl for lvl, info in before_state['levels'].items() if info['is_unlocked']
    }
    after_unlocked_levels = {
        lvl for lvl, info in after_state['levels'].items() if info['is_unlocked']
    }
    newly_unlocked_levels = [
        lvl for lvl in VALID_LEVELS
        if lvl in after_unlocked_levels and lvl not in before_unlocked_levels
    ]
    unlocked_level = newly_unlocked_levels[0] if newly_unlocked_levels else None
    if unlocked_level:
        level_order = {lvl: idx for idx, lvl in enumerate(VALID_LEVELS)}
        if level_order[unlocked_level] > level_order.get(user.current_level, 0):
            User.objects.filter(pk=user.pk).update(current_level=unlocked_level)
    return unlocked_level


def serialize_exercise_public(exercise):
    item = {
        'id': exercise.id,
        'question_type': exercise.question_type,
        'prompt': exercise.prompt,
        'options': exercise.options,
        'order': exercise.order,
    }
    speech_text = get_exercise_speech_text(exercise)
    if speech_text:
        item['speech_text'] = speech_text
    public_meta = get_public_exercise_metadata(exercise)
    if public_meta:
        item['metadata'] = public_meta
    return item


def effective_streak(user, today=None):
    today = today or timezone.localdate()
    if user.last_active_date is None:
        return 0
    if user.last_active_date < today - timedelta(days=1):
        return 0
    return user.current_streak


def _record_daily_activity(user, xp_delta=0, lessons_delta=0, exercises_delta=0, today=None):
    today = today or timezone.localdate()
    activity, _ = UserDailyActivity.objects.select_for_update().get_or_create(
        user=user,
        date=today,
        defaults={'xp_earned': 0, 'lessons_completed': 0, 'exercises_completed': 0},
    )
    if xp_delta or lessons_delta or exercises_delta:
        activity.xp_earned += xp_delta
        activity.lessons_completed += lessons_delta
        activity.exercises_completed += exercises_delta
        activity.save(update_fields=['xp_earned', 'lessons_completed', 'exercises_completed'])

    locked_user = User.objects.select_for_update().get(pk=user.pk)
    if locked_user.last_active_date == today:
        if locked_user.current_streak == 0:
            locked_user.current_streak = 1
    elif locked_user.last_active_date == today - timedelta(days=1):
        locked_user.current_streak += 1
    else:
        locked_user.current_streak = 1
    locked_user.last_active_date = today
    if locked_user.current_streak > locked_user.longest_streak:
        locked_user.longest_streak = locked_user.current_streak
    locked_user.save(update_fields=['current_streak', 'longest_streak', 'last_active_date'])
    return locked_user, activity


def _record_mistake(user, exercise, wrong_answer):
    mistake, created = UserMistake.objects.select_for_update().get_or_create(
        user=user,
        exercise=exercise,
        defaults={
            'last_wrong_answer': str(wrong_answer)[:500],
            'wrong_count': 1,
            'mastered': False,
        },
    )
    if not created:
        mistake.wrong_count += 1
        mistake.last_wrong_answer = str(wrong_answer)[:500]
        mistake.mastered = False
        mistake.save(update_fields=['wrong_count', 'last_wrong_answer', 'mastered', 'updated_at'])


def _mark_mistake_mastered(user, exercise):
    mistake = UserMistake.objects.select_for_update().filter(user=user, exercise=exercise).first()
    if mistake and not mistake.mastered:
        mistake.mastered = True
        mistake.save(update_fields=['mastered', 'updated_at'])
        return True
    return False


@transaction.atomic
def submit_speaking_answer(user, exercise, transcript):
    before_state = ensure_lesson_unlocked(user, exercise.lesson)
    grade = _grade_speech_against_candidates(transcript, exercise)

    # Only mark the entire lesson complete when this is the sole exercise in the lesson.
    lesson_exercise_count = Exercise.objects.filter(lesson=exercise.lesson).count()
    completes_lesson = lesson_exercise_count <= 1

    xp_awarded = 0
    is_completed = False
    unlocked_level = None
    if completes_lesson:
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

        if is_completed and not was_completed:
            updated = User.objects.filter(pk=user.pk).update(
                xp=F('xp') + exercise.lesson.xp_reward,
            )
            if updated:
                xp_awarded = exercise.lesson.xp_reward
        if is_completed:
            _record_daily_activity(
                user,
                xp_delta=xp_awarded,
                lessons_delta=1 if not was_completed else 0,
                exercises_delta=1,
            )
        is_completed = progress.is_completed
        if is_completed and not was_completed:
            after_state = get_curriculum_unlock_state(user)
            unlocked_level = _sync_unlocked_level(user, before_state, after_state)

    user.refresh_from_db(fields=['xp', 'current_level', 'current_streak', 'longest_streak', 'last_active_date'])
    return {
        **grade,
        'exercise_id': exercise.id,
        'xp_awarded': xp_awarded,
        'total_xp': user.xp,
        'current_level': user.current_level,
        'unlocked_level': unlocked_level,
        'is_completed': is_completed,
        'lesson_completed': is_completed,
    }


def get_voice_scenarios(user=None, level=None):
    unlock_levels = None
    if user is not None:
        state = get_curriculum_unlock_state(user)
        unlock_levels = state['levels']

    items = []
    for scenario in VOICE_SCENARIOS:
        if level and scenario['level'] != level:
            continue
        is_unlocked = True
        lock_reason = None
        if unlock_levels is not None:
            lvl_info = unlock_levels.get(scenario['level'], {})
            is_unlocked = lvl_info.get('is_unlocked', True)
            lock_reason = lvl_info.get('lock_reason')
        items.append({
            'slug': scenario['slug'],
            'title': scenario['title'],
            'level': scenario['level'],
            'description': scenario['description'],
            'ai_role': scenario['ai_role'],
            'user_role': scenario['user_role'],
            'starter_message': scenario['starter_message'],
            'goals': scenario['goals'],
            'useful_phrases': scenario['useful_phrases'],
            'is_unlocked': is_unlocked,
            'lock_reason': lock_reason,
        })
    return items


def _evaluate_scenario_goals(scenario, all_learner_text):
    if not scenario:
        return []
    haystack = all_learner_text.lower()
    hits = []
    for idx, keywords in enumerate(scenario.get('goal_keywords', [])):
        if any(keyword in haystack for keyword in keywords):
            hits.append(idx)
    return hits


def _analyze_learner_phrasing(text, level):
    raw = str(text or '').strip()
    lower = raw.lower()
    words = raw.split()
    corrected = raw[:1].upper() + raw[1:] if raw else raw
    if corrected and corrected[-1] not in '.?!':
        corrected += '?' if lower.startswith(('who ', 'what ', 'where ', 'when ', 'why ', 'how ', 'can ', 'could ', 'would ', 'do ', 'does ', 'did ', 'is ', 'are ')) else '.'

    better_phrasing = ''
    tip = ''

    if lower.startswith('give me ') or ' give me ' in lower:
        better_phrasing = re.sub(r'\bgive me\b', 'Could I have', raw, flags=re.IGNORECASE)
        if 'please' not in lower:
            better_phrasing = better_phrasing.rstrip('.?!') + ', please?'
        tip = 'Replace "give me" with "Could I have..., please?" to sound more polite.'
    elif lower.startswith('i want ') and level in ('beginner', 'medium'):
        better_phrasing = re.sub(r'^i want\b', 'I would like', raw, flags=re.IGNORECASE)
        tip = 'Use "I would like" instead of "I want" for softer, more natural requests.'
    elif 'i am agree' in lower:
        better_phrasing = re.sub(r'\bi am agree\b', 'I agree', raw, flags=re.IGNORECASE)
        tip = '"Agree" is already a verb—say "I agree", not "I am agree".'
    elif 'tell me' in lower and 'please' not in lower and level == 'beginner':
        better_phrasing = re.sub(r'\btell me\b', 'Could you tell me', raw, flags=re.IGNORECASE)
        tip = 'Add "Could you" before requests to sound friendly and respectful.'
    elif len(words) <= 4:
        tip = 'Try adding one extra detail (a reason, place, or time) to build a fuller sentence.'
    elif level == 'medium' and not any(c in lower for c in ('because', 'however', 'since', 'so', 'although')):
        tip = 'Connect two ideas with "because", "so", or "however" to sound more fluent.'
    elif level == 'expert' and not any(c in lower for c in ('however', 'provided', 'recommend', 'suggest', 'appears', 'while', 'risk')):
        tip = 'Consider adding a measured qualifier or trade-off (e.g., "provided that", "appears to", or "however").'
    else:
        tip = 'Clear and natural! Keep your pace steady and stress the key content words.'

    if corrected == raw:
        corrected = ''

    return corrected, better_phrasing, tip


def _try_llm_voice_reply(user, scenario, transcript, turns):
    api_key = os.getenv('ENGLISH_APP_LLM_API_KEY', '').strip()
    if not api_key:
        return None
    base_url = os.getenv('ENGLISH_APP_LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
    model = os.getenv('ENGLISH_APP_LLM_MODEL', 'gpt-4o-mini')
    scenario_title = scenario['title'] if scenario else 'Everyday English'
    ai_role = scenario['ai_role'] if scenario else 'English Coach'
    sys_prompt = (
        f'You are roleplaying as "{ai_role}" in a "{scenario_title}" conversation for a {user.current_level}-level English learner. '
        'Reply strictly in JSON with keys: reply_text (1-2 natural conversational sentences continuing the roleplay), '
        'grammar_tip (1 concise sentence), corrected_sentence (empty string if already correct), '
        'better_phrasing (optional more natural alternative or empty string).'
    )
    messages = [{'role': 'system', 'content': sys_prompt}]
    for turn in turns[-6:]:
        role = 'user' if turn.get('role') == 'learner' else 'assistant'
        messages.append({'role': role, 'content': str(turn.get('text', ''))})
    messages.append({'role': 'user', 'content': transcript})

    body = json.dumps({
        'model': model,
        'messages': messages,
        'temperature': 0.5,
        'response_format': {'type': 'json_object'},
    }).encode('utf-8')
    req = urllib_request.Request(
        f'{base_url}/chat/completions',
        data=body,
        headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        },
        method='POST',
    )
    try:
        with urllib_request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
            content = payload['choices'][0]['message']['content']
            parsed = json.loads(content)
            if isinstance(parsed, dict) and parsed.get('reply_text'):
                return parsed
    except (urllib_error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError):
        return None
    return None


def create_voice_chat_reply(user, scenario, transcript, turns):
    level = user.current_level
    matched = get_scenario_by_identifier(scenario)
    scenario_name = matched['title'] if matched else (str(scenario).strip() or 'Introducing Yourself')
    learner_text = str(transcript).strip() or 'Hello'

    learner_turns_so_far = [
        str(t.get('text', '')) for t in (turns or []) if isinstance(t, dict) and t.get('role') == 'learner'
    ]
    all_learner_text = ' '.join(learner_turns_so_far + [learner_text])
    goals_hit = _evaluate_scenario_goals(matched, all_learner_text)

    llm_reply = _try_llm_voice_reply(user, matched, learner_text, turns or [])
    if llm_reply:
        return {
            'scenario': scenario_name,
            'user_transcript': learner_text,
            'reply_text': str(llm_reply.get('reply_text', '')).strip(),
            'grammar_tip': str(llm_reply.get('grammar_tip', '')).strip(),
            'corrected_sentence': str(llm_reply.get('corrected_sentence', '')).strip(),
            'better_phrasing': str(llm_reply.get('better_phrasing', '')).strip(),
            'goals_hit': goals_hit,
            'turn_count': len(turns or []) + 1,
            'coach_mode': 'llm',
        }

    corrected, better_phrasing, tip = _analyze_learner_phrasing(learner_text, level)
    turn_index = len(learner_turns_so_far)

    if matched:
        follow_ups = matched['follow_ups']
        reply = follow_ups[turn_index % len(follow_ups)]
    elif level == 'beginner':
        reply = f'Thanks for sharing! In "{scenario_name}", try answering with a complete sentence and asking one simple question back.'
    elif level == 'medium':
        reply = f'Good point. To continue "{scenario_name}", explain one reason behind your choice using "because" or "so".'
    else:
        reply = f'Strong framing. To push "{scenario_name}" further, add one trade-off or concrete metric to support your stance.'

    return {
        'scenario': scenario_name,
        'user_transcript': learner_text,
        'reply_text': reply,
        'grammar_tip': tip,
        'corrected_sentence': corrected,
        'better_phrasing': better_phrasing,
        'goals_hit': goals_hit,
        'turn_count': len(turns or []) + 1,
        'coach_mode': 'guided',
    }


@transaction.atomic
def submit_lesson_answers(user, lesson, answers):
    before_state = ensure_lesson_unlocked(user, lesson)
    before_module_completed = before_state['module_state'].get(lesson.module_id, {}).get('is_completed', False)
    before_level_completed = before_state['levels'].get(lesson.module.level, {}).get('is_completed', False)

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
            graded = grade_exercise_answer(exercise, user_answer)
            if graded['is_correct']:
                correct_count += 1
            else:
                _record_mistake(user, exercise, user_answer)
            results.append(graded)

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

    _, today_activity = _record_daily_activity(
        user,
        xp_delta=xp_awarded,
        lessons_delta=1 if (is_completed and not was_completed) else 0,
        exercises_delta=len(results) or 1,
    )

    after_state = get_curriculum_unlock_state(user)
    unlocked_level = _sync_unlocked_level(user, before_state, after_state)

    module_completed = (
        not before_module_completed
        and after_state['module_state'].get(lesson.module_id, {}).get('is_completed', False)
    )
    level_completed = (
        not before_level_completed
        and after_state['levels'].get(lesson.module.level, {}).get('is_completed', False)
    )

    next_lesson_id = after_state['next_lesson_after'].get(lesson.id)
    unlocked_next_lesson = None
    if next_lesson_id and after_state['lesson_state'].get(next_lesson_id, {}).get('is_unlocked'):
        next_obj = next(
            (l for m in after_state['modules'] for l in m.active_lessons if l.id == next_lesson_id),
            None,
        )
        if next_obj is not None:
            unlocked_next_lesson = {
                'lesson_id': next_obj.id,
                'title': next_obj.title,
                'module_id': next_obj.module_id,
                'level': next_obj.module.level,
            }

    user.refresh_from_db(fields=['xp', 'current_level', 'current_streak', 'longest_streak', 'last_active_date'])
    return {
        'lesson_id': lesson.id,
        'score': score,
        'passed': passed,
        'xp_awarded': xp_awarded,
        'total_xp': user.xp,
        'current_level': user.current_level,
        'current_streak': effective_streak(user),
        'longest_streak': user.longest_streak,
        'today_xp': today_activity.xp_earned,
        'is_completed': progress.is_completed,
        'module_completed': module_completed,
        'level_completed': level_completed,
        'unlocked_level': unlocked_level,
        'unlocked_next_lesson': unlocked_next_lesson,
        'next_lesson': after_state['next_lesson'],
        'results': results,
    }


def get_level_summaries(user=None, modules=None, unlock_state=None):
    state = unlock_state or get_curriculum_unlock_state(user, modules=modules)
    level_summaries = []
    for level in VALID_LEVELS:
        info = state['levels'][level]
        detail = LEVEL_DETAILS[level]
        entry = {
            'level': level,
            'label': detail['label'],
            'description': detail['description'],
            'module_count': info['module_count'],
            'lesson_count': info['lesson_count'],
        }
        if user is not None:
            entry.update({
                'completed_lessons': info['completed_lessons'],
                'completion_percent': info['completion_percent'],
                'completed_modules': info['completed_modules'],
                'is_unlocked': info['is_unlocked'],
                'is_completed': info['is_completed'],
                'lock_reason': info['lock_reason'],
            })
        level_summaries.append(entry)
    return level_summaries


def get_user_progress(user):
    state = get_curriculum_unlock_state(user)
    levels = get_level_summaries(user, unlock_state=state)
    unlocked_levels = [lvl for lvl in VALID_LEVELS if state['levels'][lvl]['is_unlocked']]

    module_progress = []
    for module in state['modules']:
        info = state['module_state'][module.id]
        module_progress.append({
            'module_id': module.id,
            'title': module.title,
            'level': module.level,
            'completed_lessons': info['completed_lessons'],
            'total_lessons': info['total_lessons'],
            'completion_percent': info['completion_percent'],
            'is_unlocked': info['is_unlocked'],
            'is_completed': info['is_completed'],
            'lock_reason': info['lock_reason'],
        })

    today = timezone.localdate()
    week_start = today - timedelta(days=6)
    activities_by_date = {
        row.date: row
        for row in UserDailyActivity.objects.filter(
            user=user,
            date__gte=week_start,
            date__lte=today,
        )
    }
    recent_activity = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        row = activities_by_date.get(day)
        recent_activity.append({
            'date': day.isoformat(),
            'label': day.strftime('%a'),
            'xp_earned': row.xp_earned if row else 0,
            'lessons_completed': row.lessons_completed if row else 0,
            'exercises_completed': row.exercises_completed if row else 0,
        })
    today_xp = activities_by_date[today].xp_earned if today in activities_by_date else 0
    mistakes_count = UserMistake.objects.filter(user=user, mastered=False).count()
    vocab_count = len(_collect_vocabulary_items(user, state))

    return {
        'xp': user.xp,
        'current_level': user.current_level,
        'unlocked_levels': unlocked_levels,
        'total_completed_lessons': len(state['completed_ids']),
        'current_streak': effective_streak(user, today=today),
        'longest_streak': user.longest_streak,
        'daily_xp_goal': user.daily_xp_goal,
        'today_xp': today_xp,
        'mistakes_count': mistakes_count,
        'vocabulary_count': vocab_count,
        'recent_activity': recent_activity,
        'next_lesson': state['next_lesson'],
        'levels': levels,
        'modules': module_progress,
    }


def _collect_vocabulary_items(user, state=None):
    unlock_state = state or get_curriculum_unlock_state(user)
    items = []
    seen_terms = set()

    # Prefer completed lessons first, then remaining unlocked lessons.
    ordered = []
    for module in unlock_state['modules']:
        for lesson in module.active_lessons:
            lstate = unlock_state['lesson_state'].get(lesson.id, {})
            if lstate.get('is_unlocked'):
                ordered.append((0 if lstate.get('is_completed') else 1, module, lesson))
    ordered.sort(key=lambda entry: entry[0])

    for _, module, lesson in ordered:
        vocab_list = lesson.content.get('vocabulary') if isinstance(lesson.content, dict) else None
        if not isinstance(vocab_list, list):
            continue
        for entry in vocab_list:
            if not isinstance(entry, dict):
                continue
            term = str(entry.get('term', '')).strip()
            meaning = str(entry.get('meaning', '')).strip()
            if not term or not meaning:
                continue
            key = term.lower()
            if key in seen_terms:
                continue
            seen_terms.add(key)
            items.append({
                'term': term,
                'meaning': meaning,
                'example': str(entry.get('example', '')).strip(),
                'level': module.level,
                'lesson_title': lesson.title,
                'is_completed_lesson': lesson.id in unlock_state['completed_ids'],
            })
    return items


def get_user_vocabulary(user):
    return _collect_vocabulary_items(user)


def get_user_mistakes(user, limit=15):
    qs = (
        UserMistake.objects.filter(user=user, mastered=False)
        .select_related('exercise__lesson__module')
        .order_by('-updated_at')[: max(1, min(limit, 50))]
    )
    items = []
    for row in qs:
        items.append({
            **serialize_exercise_public(row.exercise),
            'lesson_id': row.exercise.lesson_id,
            'lesson_title': row.exercise.lesson.title,
            'module_title': row.exercise.lesson.module.title,
            'wrong_count': row.wrong_count,
            'last_wrong_answer': row.last_wrong_answer,
        })
    return {
        'total_unmastered': UserMistake.objects.filter(user=user, mastered=False).count(),
        'items': items,
    }


@transaction.atomic
def review_mistake(user, exercise, user_answer):
    graded = grade_exercise_answer(exercise, user_answer)
    xp_awarded = 0
    mastered = False
    if graded['is_correct']:
        mastered = _mark_mistake_mastered(user, exercise)
        if mastered:
            xp_awarded = 2
            User.objects.filter(pk=user.pk).update(xp=F('xp') + xp_awarded)
        _record_daily_activity(user, xp_delta=xp_awarded, exercises_delta=1)
    else:
        _record_mistake(user, exercise, user_answer)
        _record_daily_activity(user, exercises_delta=1)

    user.refresh_from_db(fields=['xp', 'current_streak', 'longest_streak', 'last_active_date'])
    return {
        **graded,
        'mastered': mastered,
        'xp_awarded': xp_awarded,
        'total_xp': user.xp,
        'current_streak': effective_streak(user),
        'remaining_mistakes': UserMistake.objects.filter(user=user, mastered=False).count(),
    }


def get_quick_drill(user, drill_type='mixed', limit=6):
    drill_type = str(drill_type or 'mixed').strip().lower()
    if drill_type not in ('mixed', 'listening', 'speaking'):
        raise InvalidSubmission('drill_type must be one of: mixed, listening, speaking')

    safe_limit = max(1, min(int(limit or 6), 15))
    state = get_curriculum_unlock_state(user)
    unlocked_lesson_ids = [
        lid for lid, info in state['lesson_state'].items() if info.get('is_unlocked')
    ]
    qs = Exercise.objects.filter(lesson_id__in=unlocked_lesson_ids).select_related('lesson__module')
    if drill_type in ('listening', 'speaking'):
        qs = qs.filter(question_type=drill_type)
    candidates = list(qs)

    # If the learner only has 1 unlocked lesson and chose listening/speaking, include active beginner drills.
    if len(candidates) < safe_limit and drill_type in ('listening', 'speaking'):
        extra = list(
            Exercise.objects.filter(
                lesson__is_active=True,
                lesson__module__is_active=True,
                lesson__module__level=user.current_level,
                question_type=drill_type,
            )
            .exclude(id__in=[c.id for c in candidates])
            .select_related('lesson__module')
        )
        candidates.extend(extra)

    random.shuffle(candidates)
    selected = candidates[:safe_limit]
    return {
        'drill_type': drill_type,
        'exercises': [
            {
                **serialize_exercise_public(ex),
                'lesson_title': ex.lesson.title,
                'level': ex.lesson.module.level,
            }
            for ex in selected
        ],
    }


@transaction.atomic
def submit_quick_drill(user, answers):
    if not answers:
        raise InvalidSubmission('At least one answer is required')

    seen = set()
    ordered_ids = []
    submitted = {}
    for item in answers:
        if item.exercise_id in seen:
            raise InvalidSubmission('Duplicate exercise ID in drill submission')
        seen.add(item.exercise_id)
        ordered_ids.append(item.exercise_id)
        submitted[item.exercise_id] = item.answer

    exercises_by_id = {
        ex.id: ex
        for ex in Exercise.objects.filter(id__in=ordered_ids, lesson__is_active=True)
    }
    if len(exercises_by_id) != len(ordered_ids):
        raise InvalidSubmission('One or more exercise IDs are invalid')

    results = []
    correct_count = 0
    for ex_id in ordered_ids:
        ex = exercises_by_id[ex_id]
        user_answer = submitted[ex_id]
        graded = grade_exercise_answer(ex, user_answer)
        if graded['is_correct']:
            correct_count += 1
            _mark_mistake_mastered(user, ex)
        else:
            _record_mistake(user, ex, user_answer)
        results.append(graded)

    score = round((correct_count / len(results)) * 100)
    passed = score >= 60
    xp_awarded = 5 if passed else 0
    if xp_awarded:
        User.objects.filter(pk=user.pk).update(xp=F('xp') + xp_awarded)
    _, today_activity = _record_daily_activity(
        user,
        xp_delta=xp_awarded,
        exercises_delta=len(results),
    )

    user.refresh_from_db(fields=['xp', 'current_streak', 'longest_streak', 'last_active_date'])
    return {
        'score': score,
        'passed': passed,
        'correct_count': correct_count,
        'total_count': len(results),
        'xp_awarded': xp_awarded,
        'total_xp': user.xp,
        'current_streak': effective_streak(user),
        'longest_streak': user.longest_streak,
        'today_xp': today_activity.xp_earned,
        'results': results,
    }


def _preceding_level(target_level):
    if target_level == 'medium':
        return 'beginner'
    if target_level == 'expert':
        return 'medium'
    return None


def get_placement_quiz(target_level, limit=6):
    source_level = _preceding_level(target_level)
    if source_level is None:
        raise InvalidSubmission('target_level must be medium or expert')

    candidates = list(
        Exercise.objects.filter(
            lesson__is_active=True,
            lesson__module__is_active=True,
            lesson__module__level=source_level,
            question_type__in=('mcq', 'fill_blank', 'word_order'),
        )
        .select_related('lesson__module')
        .order_by('lesson__module__order', 'lesson__order', 'order', 'id')
    )
    if not candidates:
        raise InvalidSubmission('No placement exercises available yet')

    # Spread questions evenly across the preceding level instead of taking only module 1.
    step = max(1, len(candidates) // limit)
    picked = [candidates[i] for i in range(0, len(candidates), step)][:limit]
    return {
        'target_level': target_level,
        'source_level': source_level,
        'pass_score': 80,
        'exercises': [
            {
                **serialize_exercise_public(ex),
                'lesson_title': ex.lesson.title,
            }
            for ex in picked
        ],
    }


@transaction.atomic
def submit_placement_quiz(user, target_level, answers):
    source_level = _preceding_level(target_level)
    if source_level is None:
        raise InvalidSubmission('target_level must be medium or expert')
    if not answers:
        raise InvalidSubmission('At least one answer is required')

    seen = set()
    ordered_ids = []
    submitted = {}
    for item in answers:
        if item.exercise_id in seen:
            raise InvalidSubmission('Duplicate exercise ID in placement submission')
        seen.add(item.exercise_id)
        ordered_ids.append(item.exercise_id)
        submitted[item.exercise_id] = item.answer

    exercises_by_id = {
        ex.id: ex
        for ex in Exercise.objects.filter(
            id__in=ordered_ids,
            lesson__is_active=True,
            lesson__module__level=source_level,
        )
    }
    if len(exercises_by_id) != len(ordered_ids):
        raise InvalidSubmission('One or more exercise IDs are invalid for this placement quiz')

    results = []
    correct_count = 0
    for ex_id in ordered_ids:
        ex = exercises_by_id[ex_id]
        graded = grade_exercise_answer(ex, submitted[ex_id])
        if graded['is_correct']:
            correct_count += 1
        results.append(graded)

    score = round((correct_count / len(results)) * 100)
    passed = score >= 80
    xp_awarded = 0
    unlocked_level = None

    locked_user = User.objects.select_for_update().get(pk=user.pk)
    level_order = {lvl: idx for idx, lvl in enumerate(VALID_LEVELS)}

    if passed:
        existing_idx = (
            level_order[locked_user.placement_unlocked_level]
            if locked_user.placement_unlocked_level in level_order
            else 0
        )
        target_idx = level_order[target_level]
        if target_idx > existing_idx:
            locked_user.placement_unlocked_level = target_level
            xp_awarded = 15
            locked_user.xp += xp_awarded
            unlocked_level = target_level
        if target_idx > level_order.get(locked_user.current_level, 0):
            locked_user.current_level = target_level
        locked_user.save(update_fields=['placement_unlocked_level', 'current_level', 'xp'])

    _record_daily_activity(locked_user, xp_delta=xp_awarded, exercises_delta=len(results))
    locked_user.refresh_from_db(
        fields=['xp', 'current_level', 'placement_unlocked_level', 'current_streak', 'longest_streak', 'last_active_date']
    )

    return {
        'target_level': target_level,
        'score': score,
        'passed': passed,
        'correct_count': correct_count,
        'total_count': len(results),
        'unlocked_level': unlocked_level,
        'xp_awarded': xp_awarded,
        'total_xp': locked_user.xp,
        'current_level': locked_user.current_level,
        'current_streak': effective_streak(locked_user),
        'results': results,
    }
