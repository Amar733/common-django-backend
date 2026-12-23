import uuid

from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Count, Q
from ninja import Router

from core.auth import ProjectTokenAuth
from core.response import success, error
from .models import Exercise, Lesson, Module, User, UserLessonProgress
from .schemas import (
    RegisterIn,
    LoginIn,
    SetPinIn,
    UpdateLevelIn,
    LessonSubmitIn,
    ExerciseCheckIn,
    SpeakIn,
    VoiceChatIn,
    QuickDrillSubmitIn,
    PlacementSubmitIn,
)
from .services import (
    VALID_LEVELS,
    InvalidSubmission,
    LessonLocked,
    check_exercise_answer,
    create_voice_chat_reply,
    effective_streak,
    ensure_lesson_unlocked,
    get_curriculum_unlock_state,
    get_level_summaries,
    get_placement_quiz,
    get_quick_drill,
    get_user_mistakes,
    get_user_progress,
    get_user_vocabulary,
    get_voice_scenarios,
    review_mistake,
    serialize_exercise_public,
    submit_lesson_answers,
    submit_placement_quiz,
    submit_quick_drill,
    submit_speaking_answer,
    validate_level,
)


router = Router(tags=['English App'])
auth = ProjectTokenAuth(User)


@router.post('/auth/register', response={201: dict, 400: dict}, auth=None)
def register(request, payload: RegisterIn):
    first_name = payload.first_name.strip()
    last_name = payload.last_name.strip()
    if not first_name or not last_name:
        return 400, error('First name and last name are required')
    mobile = payload.mobile.strip()
    if len(mobile) != 10 or not mobile.isdigit():
        return 400, error('Mobile must be 10 digits')
    valid_level, level_error = validate_level(payload.current_level)
    if not valid_level:
        return 400, error(level_error)
    if payload.current_level != 'beginner':
        return 400, error('New learners must start at beginner level and unlock higher levels sequentially')
    if User.objects.filter(mobile=mobile).exists():
        return 400, error('Mobile number already registered')
    pin = (payload.pin or '').strip()
    pin_hash = ''
    if pin:
        if not pin.isdigit() or not (4 <= len(pin) <= 6):
            return 400, error('PIN must be 4 to 6 digits')
        pin_hash = make_password(pin)
    user = User.objects.create(
        first_name=first_name,
        last_name=last_name,
        mobile=mobile,
        current_level=payload.current_level,
        pin_hash=pin_hash,
    )
    return 201, success(
        {'token': user.token, 'user': _user_dict(user)},
        'Registration successful',
    )


@router.post('/auth/login', response={200: dict, 400: dict}, auth=None)
def login(request, payload: LoginIn):
    try:
        user = User.objects.get(mobile=payload.mobile.strip())
    except User.DoesNotExist:
        return 400, error('User not found')
    if user.pin_hash:
        pin = (payload.pin or '').strip()
        if not pin:
            return 400, error('PIN is required for this account')
        if not check_password(pin, user.pin_hash):
            return 400, error('Invalid PIN')
    return 200, success(
        {'token': user.token, 'user': _user_dict(user)},
        'Login successful',
    )


@router.post('/auth/set-pin', response={200: dict, 400: dict}, auth=auth)
def set_pin(request, payload: SetPinIn):
    pin = (payload.pin or '').strip()
    if not pin.isdigit() or not (4 <= len(pin) <= 6):
        return 400, error('PIN must be 4 to 6 digits')
    user = request.project_user
    user.pin_hash = make_password(pin)
    user.save(update_fields=['pin_hash'])
    return 200, success(_user_dict(user), 'Account PIN updated')


@router.get('/auth/me', response={200: dict}, auth=auth)
def me(request):
    return 200, success(_user_dict(request.project_user))


@router.patch('/auth/level', response={200: dict, 400: dict}, auth=auth)
def update_level(request, payload: UpdateLevelIn):
    valid_level, level_error = validate_level(payload.current_level)
    if not valid_level:
        return 400, error(level_error)
    user = request.project_user
    unlock_state = get_curriculum_unlock_state(user)
    level_info = unlock_state['levels'][payload.current_level]
    if not level_info['is_unlocked']:
        return 400, error(level_info['lock_reason'] or 'Complete the previous level first')
    user.current_level = payload.current_level
    user.save(update_fields=['current_level'])
    return 200, success(_user_dict(user), 'Current level updated')


@router.post('/auth/logout', response={200: dict}, auth=auth)
def logout(request):
    user = request.project_user
    user.token = uuid.uuid4().hex + uuid.uuid4().hex
    user.save(update_fields=['token'])
    return 200, success(message='Logged out successfully')


@router.get('/levels', response={200: dict}, auth=None)
def levels(request):
    user = _optional_project_user(request)
    return 200, success(get_level_summaries(user=user))


@router.get('/modules', response={200: dict, 400: dict}, auth=None)
def list_modules(request, level: str = None):
    if level is not None:
        valid_level, level_error = validate_level(level)
        if not valid_level:
            return 400, error(level_error)

    user = _optional_project_user(request)
    unlock_state = get_curriculum_unlock_state(user) if user is not None else None

    queryset = Module.objects.filter(is_active=True).annotate(
        active_lesson_count=Count(
            'lessons',
            filter=Q(lessons__is_active=True),
        )
    )
    if level is not None:
        queryset = queryset.filter(level=level)

    level_order = {level_name: index for index, level_name in enumerate(VALID_LEVELS)}
    modules = sorted(
        queryset,
        key=lambda module: (level_order[module.level], module.order, module.id),
    )

    payload = []
    for module in modules:
        item = {
            'id': module.id,
            'level': module.level,
            'title': module.title,
            'slug': module.slug,
            'description': module.description,
            'order': module.order,
            'lesson_count': module.active_lesson_count,
        }
        if unlock_state is not None:
            info = unlock_state['module_state'].get(module.id, {})
            item.update({
                'is_unlocked': info.get('is_unlocked', True),
                'is_completed': info.get('is_completed', False),
                'completed_lessons': info.get('completed_lessons', 0),
                'completion_percent': info.get('completion_percent', 0),
                'lock_reason': info.get('lock_reason'),
            })
        payload.append(item)
    return 200, success(payload)


@router.get('/modules/{module_id}', response={200: dict, 404: dict}, auth=None)
def get_module(request, module_id: int):
    try:
        module = Module.objects.get(id=module_id, is_active=True)
    except Module.DoesNotExist:
        return 404, error('Module not found')

    user = _optional_project_user(request)
    progress_by_lesson = {}
    unlock_state = None
    if user is not None:
        unlock_state = get_curriculum_unlock_state(user)
        progress_by_lesson = {
            progress.lesson_id: progress
            for progress in UserLessonProgress.objects.filter(
                user=user,
                lesson__module=module,
            )
        }

    lessons = []
    for lesson in module.lessons.filter(is_active=True).order_by('order', 'id'):
        item = {
            'id': lesson.id,
            'title': lesson.title,
            'lesson_type': lesson.lesson_type,
            'summary': lesson.summary,
            'order': lesson.order,
            'xp_reward': lesson.xp_reward,
        }
        if user is not None:
            progress = progress_by_lesson.get(lesson.id)
            state = unlock_state['lesson_state'].get(lesson.id, {})
            item['is_completed'] = progress.is_completed if progress else False
            item['best_score'] = progress.best_score if progress else 0
            item['is_unlocked'] = state.get('is_unlocked', True)
            item['is_current'] = state.get('is_current', False)
            item['lock_reason'] = state.get('lock_reason')
        lessons.append(item)

    response_data = {
        'id': module.id,
        'level': module.level,
        'title': module.title,
        'slug': module.slug,
        'description': module.description,
        'order': module.order,
        'lessons': lessons,
    }
    if unlock_state is not None:
        mod_state = unlock_state['module_state'].get(module.id, {})
        response_data.update({
            'is_unlocked': mod_state.get('is_unlocked', True),
            'is_completed': mod_state.get('is_completed', False),
            'lock_reason': mod_state.get('lock_reason'),
        })
    return 200, success(response_data)


@router.get('/lessons/{lesson_id}', response={200: dict, 403: dict, 404: dict}, auth=None)
def get_lesson(request, lesson_id: int):
    try:
        lesson = Lesson.objects.select_related('module').get(
            id=lesson_id,
            is_active=True,
            module__is_active=True,
        )
    except Lesson.DoesNotExist:
        return 404, error('Lesson not found')

    user = _optional_project_user(request)
    next_lesson_id = None
    if user is not None:
        try:
            unlock_state = ensure_lesson_unlocked(user, lesson)
        except LessonLocked as exc:
            return 403, error(exc.message)
        next_lesson_id = unlock_state['next_lesson_after'].get(lesson.id)

    exercises = [
        serialize_exercise_public(exercise)
        for exercise in lesson.exercises.all().order_by('order', 'id')
    ]

    return 200, success({
        'id': lesson.id,
        'module_id': lesson.module_id,
        'level': lesson.module.level,
        'title': lesson.title,
        'lesson_type': lesson.lesson_type,
        'summary': lesson.summary,
        'content': lesson.content,
        'xp_reward': lesson.xp_reward,
        'next_lesson_id': next_lesson_id,
        'exercises': exercises,
    })


@router.post(
    '/lessons/{lesson_id}/submit',
    response={200: dict, 400: dict, 403: dict, 404: dict},
    auth=auth,
)
def submit_lesson(request, lesson_id: int, payload: LessonSubmitIn):
    try:
        lesson = Lesson.objects.select_related('module').get(
            id=lesson_id,
            is_active=True,
            module__is_active=True,
        )
    except Lesson.DoesNotExist:
        return 404, error('Lesson not found')

    try:
        result = submit_lesson_answers(
            request.project_user,
            lesson,
            payload.answers,
        )
    except LessonLocked as exc:
        return 403, error(exc.message)
    except InvalidSubmission as exc:
        return 400, error(exc.message)
    return 200, success(result, 'Lesson submitted')


@router.post(
    '/exercises/{exercise_id}/check',
    response={200: dict, 403: dict, 404: dict},
    auth=auth,
)
def check_exercise(request, exercise_id: int, payload: ExerciseCheckIn):
    try:
        exercise = Exercise.objects.select_related('lesson__module').get(
            id=exercise_id,
            lesson__is_active=True,
            lesson__module__is_active=True,
        )
    except Exercise.DoesNotExist:
        return 404, error('Exercise not found')

    try:
        result = check_exercise_answer(request.project_user, exercise, payload.answer)
    except LessonLocked as exc:
        return 403, error(exc.message)
    return 200, success(result, 'Exercise checked')


@router.get('/progress', response={200: dict}, auth=auth)
def progress(request):
    return 200, success(get_user_progress(request.project_user))


@router.post(
    '/exercises/{exercise_id}/speak',
    response={200: dict, 400: dict, 403: dict, 404: dict},
    auth=auth,
)
def speak_exercise(request, exercise_id: int, payload: SpeakIn):
    try:
        exercise = Exercise.objects.select_related('lesson__module').get(
            id=exercise_id,
            lesson__is_active=True,
            lesson__module__is_active=True,
        )
    except Exercise.DoesNotExist:
        return 404, error('Exercise not found')

    transcript = payload.transcript.strip()
    if not transcript:
        return 400, error('A non-empty transcript is required')

    try:
        result = submit_speaking_answer(request.project_user, exercise, transcript)
    except LessonLocked as exc:
        return 403, error(exc.message)
    return 200, success(result, 'Speaking answer graded')


@router.get('/voice/scenarios', response={200: dict, 400: dict}, auth=None)
def voice_scenarios(request, level: str = None):
    if level is not None:
        valid_level, level_error = validate_level(level)
        if not valid_level:
            return 400, error(level_error)
    user = _optional_project_user(request)
    return 200, success(get_voice_scenarios(user=user, level=level))


@router.post('/voice/chat', response={200: dict, 400: dict}, auth=auth)
def voice_chat(request, payload: VoiceChatIn):
    transcript = payload.transcript.strip()
    if not transcript:
        return 400, error('A non-empty transcript is required')
    result = create_voice_chat_reply(
        request.project_user,
        payload.scenario,
        transcript,
        payload.turns,
    )
    return 200, success(result, 'Voice practice response generated')


@router.get('/practice/mistakes', response={200: dict}, auth=auth)
def list_mistakes(request, limit: int = 15):
    return 200, success(get_user_mistakes(request.project_user, limit=limit))


@router.post('/practice/mistakes/{exercise_id}/review', response={200: dict, 404: dict}, auth=auth)
def check_mistake(request, exercise_id: int, payload: ExerciseCheckIn):
    try:
        exercise = Exercise.objects.select_related('lesson__module').get(
            id=exercise_id,
            lesson__is_active=True,
            lesson__module__is_active=True,
        )
    except Exercise.DoesNotExist:
        return 404, error('Exercise not found')
    return 200, success(
        review_mistake(request.project_user, exercise, payload.answer),
        'Mistake reviewed',
    )


@router.get('/practice/vocabulary', response={200: dict}, auth=auth)
def list_vocabulary(request):
    items = get_user_vocabulary(request.project_user)
    return 200, success({'count': len(items), 'items': items})


@router.get('/practice/quick-drill', response={200: dict, 400: dict}, auth=auth)
def quick_drill(request, drill_type: str = 'mixed', limit: int = 6):
    try:
        result = get_quick_drill(request.project_user, drill_type=drill_type, limit=limit)
    except InvalidSubmission as exc:
        return 400, error(exc.message)
    return 200, success(result)


@router.post('/practice/quick-drill/submit', response={200: dict, 400: dict}, auth=auth)
def quick_drill_submit(request, payload: QuickDrillSubmitIn):
    try:
        result = submit_quick_drill(request.project_user, payload.answers)
    except InvalidSubmission as exc:
        return 400, error(exc.message)
    return 200, success(result, 'Quick drill submitted')


@router.get('/placement/quiz', response={200: dict, 400: dict}, auth=auth)
def placement_quiz(request, target_level: str = 'medium'):
    try:
        result = get_placement_quiz(target_level)
    except InvalidSubmission as exc:
        return 400, error(exc.message)
    return 200, success(result)


@router.post('/placement/submit', response={200: dict, 400: dict}, auth=auth)
def placement_submit(request, payload: PlacementSubmitIn):
    try:
        result = submit_placement_quiz(
            request.project_user,
            payload.target_level,
            payload.answers,
        )
    except InvalidSubmission as exc:
        return 400, error(exc.message)
    return 200, success(result, 'Placement quiz graded')


def _user_dict(user):
    return {
        'id': str(user.id),
        'first_name': user.first_name,
        'last_name': user.last_name,
        'mobile': user.mobile,
        'current_level': user.current_level,
        'xp': user.xp,
        'daily_xp_goal': user.daily_xp_goal,
        'current_streak': effective_streak(user),
        'longest_streak': user.longest_streak,
        'has_pin': bool(user.pin_hash),
        'created_at': user.created_at.isoformat(),
    }


def _optional_project_user(request):
    authorization = request.headers.get('Authorization', '').strip()
    parts = authorization.split(' ', 1)
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        return None
    token = parts[1].strip()
    if not token:
        return None
    return User.objects.filter(token=token).first()
