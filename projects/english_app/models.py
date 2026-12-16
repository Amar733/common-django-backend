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
    prompt = models.TextField()
    options = models.JSONField(default=list, blank=True)
    correct_answer = models.CharField(max_length=255)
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

