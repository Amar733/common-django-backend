from django.contrib import admin

from .models import Exercise, Lesson, Module, User, UserLessonProgress


class ExerciseInline(admin.TabularInline):
    model = Exercise
    extra = 1


class LessonInline(admin.TabularInline):
    model = Lesson
    extra = 1


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = (
        'first_name',
        'last_name',
        'mobile',
        'current_level',
        'xp',
        'created_at',
    )
    list_filter = ('current_level',)
    search_fields = ('first_name', 'last_name', 'mobile')
    readonly_fields = ('id', 'token', 'created_at')


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ('title', 'level', 'order', 'slug', 'is_active')
    list_filter = ('level', 'is_active')
    list_editable = ('order', 'is_active')
    search_fields = ('title', 'slug')
    prepopulated_fields = {'slug': ('title',)}
    inlines = (LessonInline,)


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = (
        'title',
        'module',
        'lesson_type',
        'order',
        'xp_reward',
        'is_active',
    )
    list_filter = ('lesson_type', 'is_active', 'module__level')
    list_editable = ('order', 'xp_reward', 'is_active')
    search_fields = ('title', 'summary')
    inlines = (ExerciseInline,)


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ('prompt', 'lesson', 'question_type', 'order')
    list_filter = ('question_type',)
    search_fields = ('prompt', 'correct_answer')


@admin.register(UserLessonProgress)
class UserLessonProgressAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'lesson',
        'is_completed',
        'best_score',
        'attempts',
        'completed_at',
        'updated_at',
    )
    list_filter = ('is_completed',)
    readonly_fields = ('completed_at', 'updated_at')
