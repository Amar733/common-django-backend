import json

from django.core.management import call_command
from django.test import Client, TestCase

from .models import Exercise, Lesson, Module, User, UserLessonProgress


class EnglishAppApiTests(TestCase):
    def setUp(self):
        call_command('seed_english_app')
        self.client = Client()
        self.mobile = '9876543210'

    def register(self, mobile=None, level='beginner', first_name='Test', last_name='Learner'):
        return self.client.post(
            '/api/english-app/auth/register',
            data=json.dumps({
                'first_name': first_name,
                'last_name': last_name,
                'mobile': mobile or self.mobile,
                'current_level': level,
            }),
            content_type='application/json',
        )

    def auth_headers(self, token):
        return {'HTTP_AUTHORIZATION': f'Bearer {token}'}

    def test_register_login_me_level_and_logout_flow(self):
        blank_name = self.register(mobile='9876543212', first_name='   ')
        self.assertEqual(blank_name.status_code, 400)

        invalid_mobile = self.register(mobile='123')
        self.assertEqual(invalid_mobile.status_code, 400)

        invalid_level = self.register(mobile='9876543211', level='advanced')
        self.assertEqual(invalid_level.status_code, 400)

        registered = self.register()
        self.assertEqual(registered.status_code, 201)
        token = registered.json()['data']['token']

        duplicate = self.register()
        self.assertEqual(duplicate.status_code, 400)

        login = self.client.post(
            '/api/english-app/auth/login',
            data=json.dumps({'mobile': self.mobile}),
            content_type='application/json',
        )
        self.assertEqual(login.status_code, 200)

        me = self.client.get(
            '/api/english-app/auth/me',
            **self.auth_headers(token),
        )
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()['data']['current_level'], 'beginner')

        update = self.client.patch(
            '/api/english-app/auth/level',
            data=json.dumps({'current_level': 'medium'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()['data']['current_level'], 'medium')

        logout = self.client.post(
            '/api/english-app/auth/logout',
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(logout.status_code, 200)

        old_token_me = self.client.get(
            '/api/english-app/auth/me',
            **self.auth_headers(token),
        )
        self.assertEqual(old_token_me.status_code, 401)

    def test_curriculum_browsing_and_lesson_hides_answers(self):
        levels = self.client.get('/api/english-app/levels')
        self.assertEqual(levels.status_code, 200)
        level_names = [item['level'] for item in levels.json()['data']]
        self.assertEqual(level_names, ['beginner', 'medium', 'expert'])

        modules = self.client.get('/api/english-app/modules?level=beginner')
        self.assertEqual(modules.status_code, 200)
        self.assertEqual(len(modules.json()['data']), 2)

        invalid_modules = self.client.get('/api/english-app/modules?level=advanced')
        self.assertEqual(invalid_modules.status_code, 400)

        module = Module.objects.get(slug='greetings-everyday-basics')
        module_detail = self.client.get(f'/api/english-app/modules/{module.id}')
        self.assertEqual(module_detail.status_code, 200)
        self.assertEqual(len(module_detail.json()['data']['lessons']), 2)

        lesson = Lesson.objects.filter(module=module).order_by('order').first()
        lesson_detail = self.client.get(f'/api/english-app/lessons/{lesson.id}')
        self.assertEqual(lesson_detail.status_code, 200)
        serialized = json.dumps(lesson_detail.json())
        self.assertNotIn('correct_answer', serialized)

    def test_quiz_submission_awards_xp_once_and_invalid_id_is_rejected(self):
        registered = self.register()
        token = registered.json()['data']['token']
        user = User.objects.get(mobile=self.mobile)
        module = Module.objects.get(slug='greetings-everyday-basics')
        lesson = Lesson.objects.filter(module=module).order_by('order').first()
        exercises = list(lesson.exercises.order_by('order', 'id'))

        answers = [
            {'exercise_id': exercise.id, 'answer': exercise.correct_answer}
            for exercise in exercises
        ]
        submitted = self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({'answers': answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(submitted.status_code, 200)
        result = submitted.json()['data']
        self.assertEqual(result['score'], 100)
        self.assertTrue(result['is_completed'])
        self.assertEqual(result['xp_awarded'], lesson.xp_reward)

        user.refresh_from_db()
        self.assertEqual(user.xp, lesson.xp_reward)

        resubmitted = self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({'answers': answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(resubmitted.status_code, 200)
        self.assertEqual(resubmitted.json()['data']['xp_awarded'], 0)

        progress = UserLessonProgress.objects.get(user=user, lesson=lesson)
        self.assertEqual(progress.attempts, 2)
        self.assertEqual(progress.best_score, 100)
        user.refresh_from_db()
        self.assertEqual(user.xp, lesson.xp_reward)

        invalid = self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({
                'answers': [{'exercise_id': 999999, 'answer': 'wrong'}],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(invalid.status_code, 400)

    def test_progress_reflects_completion_by_level_and_module(self):
        registered = self.register(level='expert')
        token = registered.json()['data']['token']
        user = User.objects.get(mobile=self.mobile)
        lesson = Lesson.objects.filter(
            module__slug='greetings-everyday-basics',
        ).order_by('order').first()
        exercises = list(lesson.exercises.order_by('order', 'id'))

        response = self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({
                'answers': [
                    {'exercise_id': exercise.id, 'answer': exercise.correct_answer}
                    for exercise in exercises
                ],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(response.status_code, 200)

        progress = self.client.get(
            '/api/english-app/progress',
            **self.auth_headers(token),
        )
        self.assertEqual(progress.status_code, 200)
        data = progress.json()['data']
        self.assertEqual(data['total_completed_lessons'], 1)
        self.assertEqual(data['current_level'], 'expert')
        beginner = next(item for item in data['levels'] if item['level'] == 'beginner')
        self.assertEqual(beginner['completed_lessons'], 1)

        greeting_module = next(
            item for item in data['modules']
            if item['module_id'] == lesson.module_id
        )
        self.assertEqual(greeting_module['completed_lessons'], 1)

        module_detail = self.client.get(
            f'/api/english-app/modules/{lesson.module_id}',
            **self.auth_headers(token),
        )
        self.assertEqual(module_detail.status_code, 200)
        module_lessons = module_detail.json()['data']['lessons']
        completed_entry = next(item for item in module_lessons if item['id'] == lesson.id)
        self.assertTrue(completed_entry['is_completed'])
        self.assertEqual(completed_entry['best_score'], 100)

    def test_failed_quiz_awards_no_xp_and_theory_lesson_completes_without_exercises(self):
        registered = self.register()
        token = registered.json()['data']['token']
        user = User.objects.get(mobile=self.mobile)
        lesson = Lesson.objects.filter(
            module__slug='greetings-everyday-basics',
        ).order_by('order').first()
        exercises = list(lesson.exercises.order_by('order', 'id'))

        failed = self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({
                'answers': [
                    {'exercise_id': exercise.id, 'answer': 'wrong-answer'}
                    for exercise in exercises
                ],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(failed.status_code, 200)
        self.assertFalse(failed.json()['data']['passed'])
        self.assertFalse(failed.json()['data']['is_completed'])
        self.assertEqual(failed.json()['data']['xp_awarded'], 0)
        user.refresh_from_db()
        self.assertEqual(user.xp, 0)

        duplicate = self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({
                'answers': [
                    {'exercise_id': exercises[0].id, 'answer': 'a'},
                    {'exercise_id': exercises[0].id, 'answer': 'b'},
                ],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(duplicate.status_code, 400)

        module = Module.objects.get(slug='greetings-everyday-basics')
        theory_lesson = Lesson.objects.create(
            module=module,
            title='Reading Notes',
            lesson_type='reading',
            order=99,
            xp_reward=15,
        )
        theory_resp = self.client.post(
            f'/api/english-app/lessons/{theory_lesson.id}/submit',
            data=json.dumps({'answers': []}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(theory_resp.status_code, 200)
        self.assertTrue(theory_resp.json()['data']['passed'])
        self.assertEqual(theory_resp.json()['data']['xp_awarded'], 15)

    def test_seeded_exercises_include_correct_answer_in_options(self):
        for exercise in Exercise.objects.all():
            if exercise.options:
                self.assertIn(
                    exercise.correct_answer,
                    exercise.options,
                    f'Exercise {exercise.id} answer missing from options',
                )

    def test_speaking_and_voice_chat_endpoints(self):
        registered = self.register()
        token = registered.json()['data']['token']
        speaking = Exercise.objects.filter(question_type='speaking').first()
        self.assertIsNotNone(speaking)

        grade = self.client.post(
            f'/api/english-app/exercises/{speaking.id}/speak',
            data=json.dumps({'transcript': 'Good communication builds confidence'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(grade.status_code, 200)
        grade_data = grade.json()['data']
        self.assertGreaterEqual(grade_data['accuracy_score'], 60)
        self.assertTrue(grade_data['passed'])

        chat = self.client.post(
            '/api/english-app/voice/chat',
            data=json.dumps({
                'scenario': 'Introducing Yourself',
                'transcript': 'Hello, my name is Sam',
                'turns': [],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(chat.status_code, 200)
        self.assertIn('reply_text', chat.json()['data'])
