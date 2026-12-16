import uuid

from django.db.models import Count, Q
from ninja import Router

from core.auth import ProjectTokenAuth
from core.response import success, error
from .models import Exercise, Lesson, Module, User, UserLessonProgress
from .schemas import (
    RegisterIn,
    LoginIn,
    UpdateLevelIn,
    LessonSubmitIn,
    SpeakIn,
    VoiceChatIn,
)
from .services import (
    VALID_LEVELS,
    InvalidSubmission,
    get_level_summaries,
    get_user_progress,
    submit_lesson_answers,
    submit_speaking_answer,
    create_voice_chat_reply,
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
    if User.objects.filter(mobile=mobile).exists():
        return 400, error('Mobile number already registered')
    user = User.objects.create(
        first_name=first_name,
        last_name=last_name,
        mobile=mobile,
        current_level=payload.current_level,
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
    return 200, success(
        {'token': user.token, 'user': _user_dict(user)},
        'Login successful',
    )


@router.get('/auth/me', response={200: dict}, auth=auth)
def me(request):
    return 200, success(_user_dict(request.project_user))


@router.patch('/auth/level', response={200: dict, 400: dict}, auth=auth)
def update_level(request, payload: UpdateLevelIn):
    valid_level, level_error = validate_level(payload.current_level)
    if not valid_level:
        return 400, error(level_error)
    user = request.project_user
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
    return 200, success(get_level_summaries())


@router.get('/modules', response={200: dict, 400: dict}, auth=None)
def list_modules(request, level: str = None):
    if level is not None:
        valid_level, level_error = validate_level(level)
        if not valid_level:
            return 400, error(level_error)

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
    return 200, success([{
        'id': module.id,
        'level': module.level,
        'title': module.title,
        'slug': module.slug,
        'description': module.description,
        'order': module.order,
        'lesson_count': module.active_lesson_count,
    } for module in modules])


@router.get('/modules/{module_id}', response={200: dict, 404: dict}, auth=None)
def get_module(request, module_id: int):
    try:
        module = Module.objects.get(id=module_id, is_active=True)
    except Module.DoesNotExist:
        return 404, error('Module not found')

    user = _optional_project_user(request)
    progress_by_lesson = {}
    if user is not None:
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
            item['is_completed'] = progress.is_completed if progress else False
            item['best_score'] = progress.best_score if progress else 0
        lessons.append(item)

    return 200, success({
        'id': module.id,
        'level': module.level,
        'title': module.title,
        'slug': module.slug,
        'description': module.description,
        'order': module.order,
        'lessons': lessons,
    })


@router.get('/lessons/{lesson_id}', response={200: dict, 404: dict}, auth=None)
def get_lesson(request, lesson_id: int):
    try:
        lesson = Lesson.objects.select_related('module').get(
            id=lesson_id,
            is_active=True,
            module__is_active=True,
        )
    except Lesson.DoesNotExist:
        return 404, error('Lesson not found')

    exercises = [{
        'id': exercise.id,
        'question_type': exercise.question_type,
        'prompt': exercise.prompt,
        'options': exercise.options,
        'order': exercise.order,
    } for exercise in lesson.exercises.all().order_by('order', 'id')]

    return 200, success({
        'id': lesson.id,
        'module_id': lesson.module_id,
        'title': lesson.title,
        'lesson_type': lesson.lesson_type,
        'summary': lesson.summary,
        'content': lesson.content,
        'xp_reward': lesson.xp_reward,
        'exercises': exercises,
    })


@router.post(
    '/lessons/{lesson_id}/submit',
    response={200: dict, 400: dict, 404: dict},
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
    except InvalidSubmission as exc:
        return 400, error(exc.message)
    return 200, success(result, 'Lesson submitted')


@router.get('/progress', response={200: dict}, auth=auth)
def progress(request):
    return 200, success(get_user_progress(request.project_user))


@router.post(
    '/exercises/{exercise_id}/speak',
    response={200: dict, 400: dict, 404: dict},
    auth=auth,
)
def speak_exercise(request, exercise_id: int, payload: SpeakIn):
    try:
        exercise = Exercise.objects.select_related('lesson').get(
            id=exercise_id,
            lesson__is_active=True,
            lesson__module__is_active=True,
        )
    except Exercise.DoesNotExist:
        return 404, error('Exercise not found')

    transcript = payload.transcript.strip()
    if not transcript:
        uploaded = request.FILES.get('audio')
        if uploaded is not None:
            return 400, error(
                'Audio transcription is not configured. Provide the recognized transcript in the transcript field.'
            )
        return 400, error('A transcript or uploaded audio is required')

    result = submit_speaking_answer(request.project_user, exercise, transcript)
    return 200, success(result, 'Speaking answer graded')


@router.post('/voice/chat', response={200: dict, 400: dict}, auth=auth)
def voice_chat(request, payload: VoiceChatIn):
    transcript = payload.transcript.strip()
    if not transcript:
        if request.FILES.get('audio') is not None:
            return 400, error(
                'Audio transcription is not configured. Provide the recognized transcript in the transcript field.'
            )
        return 400, error('A transcript or uploaded audio is required')
    result = create_voice_chat_reply(
        request.project_user,
        payload.scenario,
        transcript,
        payload.turns,
    )
    return 200, success(result, 'Voice practice response generated')


def _user_dict(user):
    return {
        'id': str(user.id),
        'first_name': user.first_name,
        'last_name': user.last_name,
        'mobile': user.mobile,
        'current_level': user.current_level,
        'xp': user.xp,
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
