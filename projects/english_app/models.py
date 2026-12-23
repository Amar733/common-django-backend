import uuid

from django.db import models


LEVEL_CHOICES = [
    ('beginner', 'Beginner'),
    ('medium', 'Medium'),
    ('expert', 'Expert'),
]


LESSON_TYPE_CHOICES = [
    ('vocabulary', 'Vocabulary'),
    ('grammar', 'Grammar'),
    ('reading', 'Reading'),
    ('listening', 'Listening'),
    ('practice', 'Practice'),
]


QUESTION_TYPE_CHOICES = [
    ('mcq', 'Multiple Choice'),
    ('fill_blank', 'Fill in the Blank'),
    ('speaking', 'Speaking'),
    ('listening', 'Listening'),
    ('word_order', 'Word Order'),
    ('matching', 'Matching Pairs'),
]


class User(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    mobile = models.CharField(max_length=10, unique=True)
    current_level = models.CharField(
        max_length=20,
        choices=LEVEL_CHOICES,
        default='beginner',
    )
    xp = models.PositiveIntegerField(default=0)
    daily_xp_goal = models.PositiveIntegerField(default=30)
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_active_date = models.DateField(null=True, blank=True)
    placement_unlocked_level = models.CharField(max_length=20, blank=True, default='')
    pin_hash = models.CharField(max_length=128, blank=True, default='')
    token = models.CharField(max_length=64, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'english_app'

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = uuid.uuid4().hex + uuid.uuid4().hex
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.first_name} {self.last_name} ({self.mobile})'


class Module(models.Model):
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, db_index=True)
    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'english_app'
        ordering = ['level', 'order', 'id']

    def __str__(self):
        return self.title


class Lesson(models.Model):
    module = models.ForeignKey(
        Module,
        on_delete=models.CASCADE,
        related_name='lessons',
    )
    title = models.CharField(max_length=255)
    code = models.SlugField(max_length=120, unique=True, null=True, blank=True)
    lesson_type = models.CharField(
        max_length=20,
        choices=LESSON_TYPE_CHOICES,
        default='grammar',
    )
    summary = models.TextField(blank=True)
    content = models.JSONField(default=dict, blank=True)
    order = models.PositiveIntegerField(default=1)
    xp_reward = models.PositiveIntegerField(default=10)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'english_app'
        ordering = ['order', 'id']

    def __str__(self):
        return self.title


class Exercise(models.Model):
    lesson = models.ForeignKey(
        Lesson,
        on_delete=models.CASCADE,
        related_name='exercises',
    )
    question_type = models.CharField(
        max_length=20,
        choices=QUESTION_TYPE_CHOICES,
        default='mcq',
    )
    code = models.SlugField(max_length=150, unique=True, null=True, blank=True)
    prompt = models.TextField()
    speech_text = models.TextField(blank=True)
    options = models.JSONField(default=list, blank=True)
    correct_answer = models.CharField(max_length=255)
    accepted_answers = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    explanation = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=1)

    class Meta:
        app_label = 'english_app'
        ordering = ['order', 'id']

    def __str__(self):
        return self.prompt[:80]


class UserLessonProgress(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='lesson_progress',
    )
    lesson = models.ForeignKey(
        Lesson,
        on_delete=models.CASCADE,
        related_name='user_progress',
    )
    is_completed = models.BooleanField(default=False)
    best_score = models.PositiveIntegerField(default=0)
    last_score = models.PositiveIntegerField(default=0)
    attempts = models.PositiveIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'english_app'
        unique_together = ('user', 'lesson')


class UserDailyActivity(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='daily_activities',
    )
    date = models.DateField(db_index=True)
    xp_earned = models.PositiveIntegerField(default=0)
    lessons_completed = models.PositiveIntegerField(default=0)
    exercises_completed = models.PositiveIntegerField(default=0)

    class Meta:
        app_label = 'english_app'
        unique_together = ('user', 'date')
        ordering = ['-date']

    def __str__(self):
        return f'{self.user.mobile} @ {self.date} ({self.xp_earned} XP)'


class UserMistake(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='mistakes',
    )
    exercise = models.ForeignKey(
        Exercise,
        on_delete=models.CASCADE,
        related_name='user_mistakes',
    )
    last_wrong_answer = models.TextField(blank=True)
    wrong_count = models.PositiveIntegerField(default=1)
    mastered = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'english_app'
        unique_together = ('user', 'exercise')
        ordering = ['mastered', '-updated_at']

    def __str__(self):
        return f'{self.user.mobile} - {self.exercise_id} (x{self.wrong_count})'

