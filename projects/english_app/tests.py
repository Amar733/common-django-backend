import json

from datetime import timedelta

from django.core.management import call_command
from django.test import Client, TestCase
from django.utils import timezone

from .models import Exercise, Lesson, Module, User, UserLessonProgress, UserMistake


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

    def pass_lesson(self, token, lesson):
        exercises = list(lesson.exercises.order_by('order', 'id'))
        answers = [
            {'exercise_id': exercise.id, 'answer': exercise.correct_answer}
            for exercise in exercises
        ]
        return self.client.post(
            f'/api/english-app/lessons/{lesson.id}/submit',
            data=json.dumps({'answers': answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )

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

        # Medium level is locked until all Beginner lessons are completed.
        locked_update = self.client.patch(
            '/api/english-app/auth/level',
            data=json.dumps({'current_level': 'medium'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(locked_update.status_code, 400)

        # Staying on an unlocked level succeeds.
        same_update = self.client.patch(
            '/api/english-app/auth/level',
            data=json.dumps({'current_level': 'beginner'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(same_update.status_code, 200)
        self.assertEqual(same_update.json()['data']['current_level'], 'beginner')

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
        self.assertEqual(len(modules.json()['data']), 6)

        invalid_modules = self.client.get('/api/english-app/modules?level=advanced')
        self.assertEqual(invalid_modules.status_code, 400)

        module = Module.objects.get(slug='greetings-everyday-basics')
        module_detail = self.client.get(f'/api/english-app/modules/{module.id}')
        self.assertEqual(module_detail.status_code, 200)
        self.assertEqual(len(module_detail.json()['data']['lessons']), 4)

        lesson = Lesson.objects.filter(module=module).order_by('order').first()
        lesson_detail = self.client.get(f'/api/english-app/lessons/{lesson.id}')
        self.assertEqual(lesson_detail.status_code, 200)
        serialized = json.dumps(lesson_detail.json())
        self.assertNotIn('correct_answer', serialized)
        self.assertNotIn('accepted_answers', serialized)

        # Listening and speaking exercises expose clean speech_text without prefix.
        speaking = next(
            ex for ex in lesson_detail.json()['data']['exercises']
            if ex['question_type'] == 'speaking'
        )
        self.assertEqual(speaking['speech_text'], 'Excuse me, thank you very much for your help.')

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
        self.assertIsNotNone(result['unlocked_next_lesson'])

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
        registered = self.register(level='beginner')
        token = registered.json()['data']['token']
        lesson = Lesson.objects.filter(
            module__slug='greetings-everyday-basics',
        ).order_by('order').first()

        response = self.pass_lesson(token, lesson)
        self.assertEqual(response.status_code, 200)

        progress = self.client.get(
            '/api/english-app/progress',
            **self.auth_headers(token),
        )
        self.assertEqual(progress.status_code, 200)
        data = progress.json()['data']
        self.assertEqual(data['total_completed_lessons'], 1)
        self.assertEqual(data['unlocked_levels'], ['beginner'])
        beginner = next(item for item in data['levels'] if item['level'] == 'beginner')
        self.assertEqual(beginner['completed_lessons'], 1)
        self.assertTrue(beginner['is_unlocked'])

        medium = next(item for item in data['levels'] if item['level'] == 'medium')
        self.assertFalse(medium['is_unlocked'])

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

        next_entry = next(item for item in module_lessons if item['order'] == 2)
        self.assertTrue(next_entry['is_unlocked'])
        self.assertTrue(next_entry['is_current'])

    def test_failed_quiz_awards_no_xp_and_theory_lesson_completes_without_exercises(self):
        registered = self.register()
        token = registered.json()['data']['token']
        user = User.objects.get(mobile=self.mobile)
        module = Module.objects.get(slug='greetings-everyday-basics')
        module_lessons = list(Lesson.objects.filter(module=module).order_by('order', 'id'))
        lesson_1 = module_lessons[0]
        remaining_lessons = module_lessons[1:]
        exercises = list(lesson_1.exercises.order_by('order', 'id'))

        failed = self.client.post(
            f'/api/english-app/lessons/{lesson_1.id}/submit',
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
            f'/api/english-app/lessons/{lesson_1.id}/submit',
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

        # Unlock theory_lesson by completing lesson_1 and lesson_2 first.
        theory_lesson = Lesson.objects.create(
            module=module,
            title='Reading Notes',
            lesson_type='reading',
            order=99,
            xp_reward=15,
        )
        locked_resp = self.client.post(
            f'/api/english-app/lessons/{theory_lesson.id}/submit',
            data=json.dumps({'answers': []}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(locked_resp.status_code, 403)

        self.assertEqual(self.pass_lesson(token, lesson_1).status_code, 200)
        for lesson_item in remaining_lessons:
            self.assertEqual(self.pass_lesson(token, lesson_item).status_code, 200)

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
            if exercise.question_type in ('mcq', 'fill_blank') and exercise.options:
                self.assertIn(
                    exercise.correct_answer,
                    exercise.options,
                    f'Exercise {exercise.id} answer missing from options',
                )

    def test_speaking_does_not_bypass_multi_exercise_lesson_and_voice_chat_works(self):
        registered = self.register()
        token = registered.json()['data']['token']
        user = User.objects.get(mobile=self.mobile)
        speaking = Exercise.objects.filter(
            question_type='speaking',
            lesson__module__level='beginner',
        ).order_by('lesson__module__order', 'lesson__order', 'order', 'id').first()
        self.assertIsNotNone(speaking)

        grade = self.client.post(
            f'/api/english-app/exercises/{speaking.id}/speak',
            data=json.dumps({'transcript': speaking.correct_answer}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(grade.status_code, 200)
        grade_data = grade.json()['data']
        self.assertGreaterEqual(grade_data['accuracy_score'], 60)
        self.assertTrue(grade_data['passed'])
        # Multi-exercise lesson must NOT be marked complete from a single speaking check.
        self.assertFalse(grade_data['lesson_completed'])
        self.assertEqual(grade_data['xp_awarded'], 0)
        user.refresh_from_db()
        self.assertEqual(user.xp, 0)

        # Instant exercise check endpoint works with fuzzy speech matching.
        listening = Exercise.objects.filter(
            question_type='listening',
            lesson=speaking.lesson,
        ).first()
        check = self.client.post(
            f'/api/english-app/exercises/{listening.id}/check',
            data=json.dumps({'answer': listening.correct_answer.lower() + '.'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(check.status_code, 200)
        self.assertTrue(check.json()['data']['is_correct'])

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

    def test_sequential_level_module_lesson_unlocking(self):
        registered = self.register()
        token = registered.json()['data']['token']

        beginner_lessons = list(
            Lesson.objects.filter(module__level='beginner', is_active=True)
            .select_related('module')
            .order_by('module__order', 'order', 'id')
        )
        medium_first = Lesson.objects.filter(
            module__level='medium', is_active=True,
        ).order_by('module__order', 'order', 'id').first()

        # Lesson 2 of module 1 is locked until lesson 1 is passed.
        lesson_2 = beginner_lessons[1]
        self.assertEqual(
            self.client.get(
                f'/api/english-app/lessons/{lesson_2.id}',
                **self.auth_headers(token),
            ).status_code,
            403,
        )
        self.assertEqual(self.pass_lesson(token, lesson_2).status_code, 403)

        # Medium lesson is locked until all Beginner lessons are done.
        self.assertEqual(
            self.client.get(
                f'/api/english-app/lessons/{medium_first.id}',
                **self.auth_headers(token),
            ).status_code,
            403,
        )

        # Complete all Beginner lessons in order; the last one unlocks Medium.
        last_result = None
        for lesson in beginner_lessons:
            resp = self.pass_lesson(token, lesson)
            self.assertEqual(resp.status_code, 200)
            last_result = resp.json()['data']

        self.assertTrue(last_result['level_completed'])
        self.assertEqual(last_result['unlocked_level'], 'medium')
        self.assertEqual(last_result['current_level'], 'medium')

        # Medium is now unlocked for viewing and submitting.
        self.assertEqual(
            self.client.get(
                f'/api/english-app/lessons/{medium_first.id}',
                **self.auth_headers(token),
            ).status_code,
            200,
        )

        # Switching back to Beginner and then back to unlocked Medium must succeed.
        back_to_beg = self.client.patch(
            '/api/english-app/auth/level',
            data=json.dumps({'current_level': 'beginner'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(back_to_beg.status_code, 200)
        self.assertEqual(back_to_beg.json()['data']['current_level'], 'beginner')

        back_to_med = self.client.patch(
            '/api/english-app/auth/level',
            data=json.dumps({'current_level': 'medium'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(back_to_med.status_code, 200)
        self.assertEqual(back_to_med.json()['data']['current_level'], 'medium')

        # Expert is still locked.
        expert_update = self.client.patch(
            '/api/english-app/auth/level',
            data=json.dumps({'current_level': 'expert'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(expert_update.status_code, 400)

    def test_register_requires_beginner_and_empty_module_and_sole_speaking_lesson(self):
        self.assertEqual(self.register(mobile='9876543220', level='medium').status_code, 400)
        self.assertEqual(self.register(mobile='9876543221', level='expert').status_code, 400)

        registered = self.register(mobile='9876543222')
        token = registered.json()['data']['token']

        # Empty transcript validation on speak and voice/chat.
        speaking = Exercise.objects.filter(
            question_type='speaking',
            lesson__module__level='beginner',
        ).order_by('lesson__module__order', 'lesson__order', 'order', 'id').first()
        self.assertEqual(
            self.client.post(
                f'/api/english-app/exercises/{speaking.id}/speak',
                data=json.dumps({'transcript': '   '}),
                content_type='application/json',
                **self.auth_headers(token),
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                '/api/english-app/voice/chat',
                data=json.dumps({'scenario': 'Intro', 'transcript': '  '}),
                content_type='application/json',
                **self.auth_headers(token),
            ).status_code,
            400,
        )

        # An empty active module before another module must not deadlock unlocking.
        empty_mod = Module.objects.create(
            level='beginner',
            title='Empty Placeholder',
            slug='empty-placeholder',
            order=0,
            is_active=True,
        )
        progress = self.client.get('/api/english-app/progress', **self.auth_headers(token))
        modules_by_id = {m['module_id']: m for m in progress.json()['data']['modules']}
        first_real_mod = Module.objects.get(slug='greetings-everyday-basics')
        self.assertTrue(modules_by_id[empty_mod.id]['is_unlocked'])
        self.assertTrue(modules_by_id[first_real_mod.id]['is_unlocked'])

        # Completing a sole-exercise speaking lesson at the end of Beginner unlocks Medium.
        beginner_lessons = list(
            Lesson.objects.filter(module__level='beginner', is_active=True)
            .order_by('module__order', 'order', 'id')
        )
        for lesson in beginner_lessons:
            self.assertEqual(self.pass_lesson(token, lesson).status_code, 200)

        # Now reset by registering a fresh user and replacing last lesson with a 1-exercise speaking lesson.
        fresh = self.register(mobile='9876543223')
        fresh_token = fresh.json()['data']['token']
        last_mod = Module.objects.filter(level='beginner', is_active=True).order_by('-order', '-id').first()
        sole_lesson = Lesson.objects.create(
            module=last_mod,
            title='Final Speaking Check',
            code='test-final-speaking-check',
            lesson_type='practice',
            order=99,
            xp_reward=20,
        )
        sole_ex = Exercise.objects.create(
            lesson=sole_lesson,
            code='test-final-speaking-ex',
            question_type='speaking',
            prompt='Say: I am ready.',
            options=[],
            correct_answer='I am ready',
            order=1,
        )
        for lesson in beginner_lessons:
            self.assertEqual(self.pass_lesson(fresh_token, lesson).status_code, 200)

        resp = self.client.post(
            f'/api/english-app/exercises/{sole_ex.id}/speak',
            data=json.dumps({'transcript': 'I am ready'}),
            content_type='application/json',
            **self.auth_headers(fresh_token),
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()['data']
        self.assertTrue(data['lesson_completed'])
        self.assertEqual(data['xp_awarded'], 20)
        self.assertEqual(data['unlocked_level'], 'medium')
        self.assertEqual(data['current_level'], 'medium')

    def test_seed_idempotency_curriculum_depth_and_accepted_answers(self):
        before_counts = (
            Module.objects.count(),
            Lesson.objects.count(),
            Exercise.objects.count(),
        )
        call_command('seed_english_app')
        after_counts = (
            Module.objects.count(),
            Lesson.objects.count(),
            Exercise.objects.count(),
        )
        self.assertEqual(before_counts, after_counts)
        self.assertEqual(before_counts[0], 18)
        self.assertEqual(before_counts[1], 72)
        self.assertGreaterEqual(before_counts[2], 570)
        self.assertGreaterEqual(Exercise.objects.filter(question_type='word_order').count(), 70)
        self.assertGreaterEqual(Exercise.objects.filter(question_type='matching').count(), 60)

        # Every reading lesson must include a non-empty passage, and listening lessons must exist.
        reading_lessons = Lesson.objects.filter(lesson_type='reading')
        self.assertGreater(reading_lessons.count(), 0)
        for lesson in reading_lessons:
            self.assertTrue(str(lesson.content.get('passage', '')).strip(), f'{lesson.code} missing passage')
        self.assertGreater(Lesson.objects.filter(lesson_type='listening').count(), 0)

        # Unique speaking prompts across lessons (no recycled single sentence).
        speaking_targets = set(
            Exercise.objects.filter(question_type='speaking').values_list('correct_answer', flat=True)
        )
        self.assertEqual(len(speaking_targets), 72)

        # Typed fill_blank accepts alternate accepted_answers (unlock lesson 2 first).
        registered = self.register(mobile='9876543299')
        token = registered.json()['data']['token']
        lesson_1 = Lesson.objects.get(code='beg-m1-l1')
        self.assertEqual(self.pass_lesson(token, lesson_1).status_code, 200)
        ex = Exercise.objects.get(code='beg-m1-l2-e1')
        resp = self.client.post(
            f'/api/english-app/exercises/{ex.id}/check',
            data=json.dumps({'answer': " 'm "}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['data']['is_correct'])

    def test_word_order_and_matching_hides_pairs_and_grades_correctly(self):
        lesson_1 = Lesson.objects.get(code='beg-m1-l1')
        detail = self.client.get(f'/api/english-app/lessons/{lesson_1.id}')
        self.assertEqual(detail.status_code, 200)
        exercises = detail.json()['data']['exercises']

        wo_item = next(e for e in exercises if e['question_type'] == 'word_order')
        match_item = next(e for e in exercises if e['question_type'] == 'matching')
        self.assertIn('left_items', match_item['metadata'])
        self.assertIn('right_items', match_item['metadata'])
        self.assertNotIn('pairs', match_item['metadata'])

        registered = self.register(mobile='9876543288')
        token = registered.json()['data']['token']

        wo_ex = Exercise.objects.get(id=wo_item['id'])
        wo_ok = self.client.post(
            f'/api/english-app/exercises/{wo_ex.id}/check',
            data=json.dumps({'answer': wo_ex.correct_answer.lower() + '.'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(wo_ok.status_code, 200)
        self.assertTrue(wo_ok.json()['data']['is_correct'])

        wo_bad = self.client.post(
            f'/api/english-app/exercises/{wo_ex.id}/check',
            data=json.dumps({'answer': 'completely wrong word order'}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertFalse(wo_bad.json()['data']['is_correct'])

        match_ex = Exercise.objects.get(id=match_item['id'])
        right_map = {p['left']: p['right'] for p in match_ex.metadata['pairs']}
        match_ok = self.client.post(
            f'/api/english-app/exercises/{match_ex.id}/check',
            data=json.dumps({'answer': json.dumps(right_map)}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(match_ok.status_code, 200)
        self.assertTrue(match_ok.json()['data']['is_correct'])

        wrong_map = dict(right_map)
        keys = list(wrong_map.keys())
        wrong_map[keys[0]], wrong_map[keys[1]] = wrong_map[keys[1]], wrong_map[keys[0]]
        match_bad = self.client.post(
            f'/api/english-app/exercises/{match_ex.id}/check',
            data=json.dumps({'answer': json.dumps(wrong_map)}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertFalse(match_bad.json()['data']['is_correct'])

    def test_streaks_mistakes_vocabulary_and_quick_drills(self):
        registered = self.register(mobile='9876543277')
        token = registered.json()['data']['token']
        user = User.objects.get(mobile='9876543277')

        # Simulate yesterday's streak so today's activity increments it to 2.
        yesterday = timezone.localdate() - timedelta(days=1)
        user.current_streak = 1
        user.longest_streak = 1
        user.last_active_date = yesterday
        user.save(update_fields=['current_streak', 'longest_streak', 'last_active_date'])

        # Submit Lesson 1 with 1 wrong answer and the rest right (still passes >=60%).
        lesson_1 = Lesson.objects.get(code='beg-m1-l1')
        exercises = list(lesson_1.exercises.order_by('order', 'id'))
        answers = []
        for idx, ex in enumerate(exercises):
            answers.append({
                'exercise_id': ex.id,
                'answer': 'definitely-wrong' if idx == 0 else ex.correct_answer,
            })
        sub = self.client.post(
            f'/api/english-app/lessons/{lesson_1.id}/submit',
            data=json.dumps({'answers': answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(sub.status_code, 200)
        sub_data = sub.json()['data']
        self.assertTrue(sub_data['passed'])
        self.assertEqual(sub_data['current_streak'], 2)
        self.assertEqual(sub_data['longest_streak'], 2)
        self.assertGreater(sub_data['today_xp'], 0)

        # Mistakes endpoint lists the missed exercise without revealing answers.
        mistakes = self.client.get('/api/english-app/practice/mistakes', **self.auth_headers(token))
        self.assertEqual(mistakes.status_code, 200)
        self.assertEqual(mistakes.json()['data']['total_unmastered'], 1)
        self.assertNotIn('correct_answer', json.dumps(mistakes.json()))

        missed = exercises[0]
        review_ok = self.client.post(
            f'/api/english-app/practice/mistakes/{missed.id}/review',
            data=json.dumps({'answer': missed.correct_answer}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(review_ok.status_code, 200)
        self.assertTrue(review_ok.json()['data']['mastered'])
        self.assertEqual(review_ok.json()['data']['xp_awarded'], 2)
        self.assertEqual(review_ok.json()['data']['remaining_mistakes'], 0)

        # Repeating review on an already-mastered mistake awards 0 extra XP.
        review_again = self.client.post(
            f'/api/english-app/practice/mistakes/{missed.id}/review',
            data=json.dumps({'answer': missed.correct_answer}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(review_again.json()['data']['xp_awarded'], 0)

        # Vocabulary endpoint returns terms from unlocked lessons.
        vocab = self.client.get('/api/english-app/practice/vocabulary', **self.auth_headers(token))
        self.assertEqual(vocab.status_code, 200)
        self.assertGreaterEqual(vocab.json()['data']['count'], 3)

        # Quick drill returns exercises and awards +5 XP when passing.
        drill = self.client.get(
            '/api/english-app/practice/quick-drill?drill_type=mixed&limit=4',
            **self.auth_headers(token),
        )
        self.assertEqual(drill.status_code, 200)
        drill_items = drill.json()['data']['exercises']
        self.assertEqual(len(drill_items), 4)
        self.assertNotIn('correct_answer', json.dumps(drill.json()))

        drill_answers = [
            {
                'exercise_id': item['id'],
                'answer': Exercise.objects.get(id=item['id']).correct_answer,
            }
            for item in drill_items
        ]
        drill_submit = self.client.post(
            '/api/english-app/practice/quick-drill/submit',
            data=json.dumps({'answers': drill_answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(drill_submit.status_code, 200)
        self.assertTrue(drill_submit.json()['data']['passed'])
        self.assertEqual(drill_submit.json()['data']['xp_awarded'], 5)

        # Progress includes streak and 7-day recent_activity array.
        prog = self.client.get('/api/english-app/progress', **self.auth_headers(token))
        prog_data = prog.json()['data']
        self.assertEqual(prog_data['current_streak'], 2)
        self.assertEqual(len(prog_data['recent_activity']), 7)
        self.assertEqual(prog_data['mistakes_count'], 0)

        # Broken streak (last active 3 days ago) reports effective streak 0.
        user.refresh_from_db()
        user.last_active_date = timezone.localdate() - timedelta(days=3)
        user.save(update_fields=['last_active_date'])
        me = self.client.get('/api/english-app/auth/me', **self.auth_headers(token))
        self.assertEqual(me.json()['data']['current_streak'], 0)
        self.assertEqual(UserMistake.objects.filter(user=user, mastered=True).count(), 1)

    def test_voice_scenarios_and_guided_coach_progression(self):
        registered = self.register(mobile='9876543266')
        token = registered.json()['data']['token']

        scenarios_resp = self.client.get('/api/english-app/voice/scenarios', **self.auth_headers(token))
        self.assertEqual(scenarios_resp.status_code, 200)
        scenarios = scenarios_resp.json()['data']
        self.assertEqual(len(scenarios), 9)
        beg_cafe = next(s for s in scenarios if s['slug'] == 'ordering-at-cafe')
        self.assertTrue(beg_cafe['is_unlocked'])
        exp_pitch = next(s for s in scenarios if s['slug'] == 'pitching-proposal')
        self.assertFalse(exp_pitch['is_unlocked'])

        turn_1 = self.client.post(
            '/api/english-app/voice/chat',
            data=json.dumps({
                'scenario': 'ordering-at-cafe',
                'transcript': 'give me a medium coffee',
                'turns': [],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(turn_1.status_code, 200)
        d1 = turn_1.json()['data']
        self.assertEqual(d1['coach_mode'], 'guided')
        self.assertIn('Could I have', d1['better_phrasing'])
        self.assertIn(1, d1['goals_hit'])

        turn_2 = self.client.post(
            '/api/english-app/voice/chat',
            data=json.dumps({
                'scenario': 'ordering-at-cafe',
                'transcript': 'Could I have it to go, please?',
                'turns': [
                    {'role': 'learner', 'text': 'give me a medium coffee'},
                    {'role': 'assistant', 'text': d1['reply_text']},
                ],
            }),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(turn_2.status_code, 200)
        d2 = turn_2.json()['data']
        self.assertNotEqual(d1['reply_text'], d2['reply_text'])
        self.assertEqual(sorted(d2['goals_hit']), [0, 1, 2])

    def test_placement_quiz_unlocks_level_and_pin_protects_login(self):
        # Register with a 4-digit PIN and verify wrong/missing PIN is rejected on login.
        reg = self.client.post(
            '/api/english-app/auth/register',
            data=json.dumps({
                'first_name': 'Pin',
                'last_name': 'User',
                'mobile': '9876543255',
                'current_level': 'beginner',
                'pin': '4321',
            }),
            content_type='application/json',
        )
        self.assertEqual(reg.status_code, 201)
        self.assertTrue(reg.json()['data']['user']['has_pin'])
        token = reg.json()['data']['token']

        no_pin_login = self.client.post(
            '/api/english-app/auth/login',
            data=json.dumps({'mobile': '9876543255'}),
            content_type='application/json',
        )
        self.assertEqual(no_pin_login.status_code, 400)

        wrong_pin_login = self.client.post(
            '/api/english-app/auth/login',
            data=json.dumps({'mobile': '9876543255', 'pin': '0000'}),
            content_type='application/json',
        )
        self.assertEqual(wrong_pin_login.status_code, 400)

        ok_login = self.client.post(
            '/api/english-app/auth/login',
            data=json.dumps({'mobile': '9876543255', 'pin': '4321'}),
            content_type='application/json',
        )
        self.assertEqual(ok_login.status_code, 200)

        # Fetch placement quiz for Medium and confirm answers are hidden.
        quiz = self.client.get(
            '/api/english-app/placement/quiz?target_level=medium',
            **self.auth_headers(token),
        )
        self.assertEqual(quiz.status_code, 200)
        items = quiz.json()['data']['exercises']
        self.assertEqual(len(items), 6)
        self.assertNotIn('correct_answer', json.dumps(quiz.json()))

        # Pass with 100% -> unlocks Medium and awards +15 XP once.
        answers = [
            {'exercise_id': item['id'], 'answer': Exercise.objects.get(id=item['id']).correct_answer}
            for item in items
        ]
        sub = self.client.post(
            '/api/english-app/placement/submit',
            data=json.dumps({'target_level': 'medium', 'answers': answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(sub.status_code, 200)
        sub_data = sub.json()['data']
        self.assertTrue(sub_data['passed'])
        self.assertEqual(sub_data['unlocked_level'], 'medium')
        self.assertEqual(sub_data['xp_awarded'], 15)
        self.assertEqual(sub_data['current_level'], 'medium')

        med_first = Lesson.objects.filter(
            module__level='medium', is_active=True
        ).order_by('module__order', 'order', 'id').first()
        self.assertEqual(
            self.client.get(
                f'/api/english-app/lessons/{med_first.id}',
                **self.auth_headers(token),
            ).status_code,
            200,
        )

        # Repeat submission awards 0 duplicate XP.
        sub_again = self.client.post(
            '/api/english-app/placement/submit',
            data=json.dumps({'target_level': 'medium', 'answers': answers}),
            content_type='application/json',
            **self.auth_headers(token),
        )
        self.assertEqual(sub_again.json()['data']['xp_awarded'], 0)

