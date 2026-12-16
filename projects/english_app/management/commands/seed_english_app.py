from django.core.management.base import BaseCommand

from projects.english_app.models import Exercise, Lesson, Module


class Command(BaseCommand):
    help = 'Seed starter English learning content'

    def handle(self, *args, **options):
        curriculum = [
            ('beginner', 1, 'Greetings & Everyday Basics', 'greetings-everyday-basics',
             'Essential greetings and polite phrases for daily conversations.',
             [
                 ('Common Greetings & Polite Phrases', 'vocabulary',
                  'Learn how to greet people and use simple polite expressions.',
                  {'explanation': 'Use greetings that match the time and formality of the conversation.', 'examples': ['Good morning', 'Please', 'Thank you']},
                  [
                      ('mcq', 'Which greeting is appropriate in the morning?', ['Good night', 'Good morning', 'Goodbye'], 'Good morning', 'Good morning is used in the morning.', 1),
                      ('fill_blank', 'Complete the polite phrase: ___ you.', ['Thank', 'Please', 'Sorry'], 'Thank', 'Thank you expresses gratitude.', 2),
                      ('mcq', 'What does "How are you?" ask?', ['A name', 'A person\'s wellbeing', 'A location'], 'A person\'s wellbeing', 'The question asks how someone feels.', 3),
                  ]),
                 ('Subject Pronouns & To Be', 'grammar',
                  'Use I, you, he, she, it, we, and they with am, is, and are.',
                  {'explanation': 'Use am with I, is with he/she/it, and are with you/we/they.', 'examples': ['I am ready.', 'She is happy.', 'They are home.']},
                  [
                      ('fill_blank', 'Complete: I ___ ready.', ['am', 'is', 'are'], 'am', 'Use am with I.', 1),
                      ('mcq', 'Choose the correct form: She ___ a teacher.', ['am', 'is', 'are'], 'is', 'Use is with she.', 2),
                      ('mcq', 'Choose the correct form: We ___ friends.', ['am', 'is', 'are'], 'are', 'Use are with we.', 3),
                  ]),
             ]),
            ('beginner', 2, 'Daily Routine & Simple Present', 'daily-routine-simple-present',
             'Describe habits, routines, and a typical day.',
             [
                 ('Simple Present Tense', 'grammar',
                  'Use simple present verbs for habits and facts.',
                  {'explanation': 'Add -s or -es to many verbs with he, she, or it.', 'examples': ['I wake up early.', 'She works from home.']},
                  [
                      ('mcq', 'Choose the correct verb: He ___ coffee every morning.', ['drink', 'drinks', 'drinking'], 'drinks', 'Use drinks with he.', 1),
                      ('fill_blank', 'Complete: They ___ to the park on Sundays.', ['go', 'goes'], 'go', 'Use go with they.', 2),
                      ('mcq', 'Which sentence describes a habit?', ['I am walking now.', 'I walk every day.', 'I walked yesterday.'], 'I walk every day.', 'Every day signals a simple-present habit.', 3),
                  ]),
                 ('A Day in the Life', 'reading',
                  'Read a short routine and answer comprehension questions.',
                  {'explanation': 'Look for time markers and repeated activities to understand a routine.', 'examples': ['At 7 AM, Mia wakes up.', 'In the evening, she reads.']},
                  [
                      ('mcq', 'What does Mia do at 7 AM?', ['She sleeps.', 'She wakes up.', 'She goes to bed.'], 'She wakes up.', 'The passage says she wakes up at 7 AM.', 1),
                      ('fill_blank', 'Mia reads in the ___.', ['morning', 'evening', 'afternoon'], 'evening', 'The routine places reading in the evening.', 2),
                  ]),
             ]),
            ('medium', 1, 'Past & Future Storytelling', 'past-future-storytelling',
             'Tell stories about past experiences and future plans.',
             [
                 ('Simple Past vs Present Perfect', 'grammar',
                  'Choose between finished past actions and life experiences.',
                  {'explanation': 'Use simple past for a specific past time and present perfect for unspecified experience.', 'examples': ['I visited Paris in 2024.', 'I have visited Paris.']},
                  [
                      ('mcq', 'Which uses a specific past time?', ['I have seen it.', 'I saw it yesterday.', 'I have never seen it.'], 'I saw it yesterday.', 'Yesterday requires simple past.', 1),
                      ('mcq', 'Which is suitable for a life experience?', ['I went to Tokyo.', 'I go to Tokyo.', 'I have been to Tokyo.'], 'I have been to Tokyo.', 'Present perfect describes experience without a specific time.', 2),
                      ('fill_blank', 'Complete: She ___ Japan twice.', ['has visited', 'visited'], 'has visited', 'Present perfect works for a repeated experience.', 3),
                  ]),
                 ('Talking About Weekend Plans', 'practice',
                  'Use going to and will to discuss plans and predictions.',
                  {'explanation': 'Going to is common for prior plans; will is common for decisions made now or predictions.', 'examples': ['I am going to visit my cousin.', 'I will call you.']},
                  [
                      ('mcq', 'Which sentence describes an already-made plan?', ['I will buy lunch.', 'I am going to visit a museum.', 'It will rain.'], 'I am going to visit a museum.', 'Going to introduces a planned intention.', 1),
                      ('fill_blank', 'Complete: I just decided, so I ___ call now.', ['am going to', 'will'], 'will', 'Will fits a decision made at the moment.', 2),
                  ]),
             ]),
            ('medium', 2, 'Workplace & Travel Communication', 'workplace-travel-communication',
             'Use clear vocabulary for meetings, travel, and requests.',
             [
                 ('Office & Meeting Expressions', 'vocabulary',
                  'Use useful language for workplace meetings.',
                  {'explanation': 'Professional phrases should be direct, polite, and action-focused.', 'examples': ['Could you clarify that?', 'Let us move to the next item.']},
                  [
                      ('mcq', 'Which phrase asks for clarification politely?', ['Could you explain that again?', 'Do it again.', 'I do not understand.'], 'Could you explain that again?', 'It is polite and clear.', 1),
                      ('fill_blank', 'The meeting ___ at 10 AM.', ['starts', 'starting'], 'starts', 'Use the present tense for a scheduled event.', 2),
                      ('mcq', 'What is an agenda?', ['A meeting plan', 'A vacation list', 'A payment'], 'A meeting plan', 'An agenda lists meeting topics.', 3),
                  ]),
                 ('Polite Requests & Email Etiquette', 'reading',
                  'Write and interpret clear, courteous workplace messages.',
                  {'explanation': 'A polite request includes context, a clear action, and a courteous closing.', 'examples': ['Could you send the report by Friday?', 'Thank you for your help.']},
                  [
                      ('mcq', 'Which closing is appropriate for a formal email?', ['Yours sincerely', 'See ya', 'Later'], 'Yours sincerely', 'It is standard for formal correspondence.', 1),
                      ('fill_blank', 'The strongest polite request is: ___ you send the file today?', ['Could', 'Do'], 'Could', 'Could makes the request more courteous.', 2),
                  ]),
             ]),
            ('expert', 1, 'Idioms, Phrasal Verbs & Nuance', 'idioms-phrasal-verbs-nuance',
             'Understand nuanced expressions and conditional language.',
             [
                 ('High-Impact Phrasal Verbs', 'vocabulary',
                  'Interpret and use common high-impact phrasal verbs.',
                  {'explanation': 'Phrasal verbs may change meaning according to context and particle.', 'examples': ['carry out', 'look into', 'follow up']},
                  [
                      ('mcq', 'What does "look into" mean?', ['Ignore', 'Investigate', 'Close'], 'Investigate', 'To look into something means to investigate it.', 1),
                      ('fill_blank', 'Please ___ the issue and report back.', ['look into', 'look after'], 'look into', 'Look into means investigate.', 2),
                      ('mcq', 'What does "carry out" mean?', ['Perform', 'Leave', 'Cancel'], 'Perform', 'Carry out means complete or perform an action.', 3),
                  ]),
                 ('Conditionals & Subjunctive Mood', 'grammar',
                  'Express hypotheses and formal recommendations.',
                  {'explanation': 'Mixed conditional structures distinguish hypothetical conditions and outcomes.', 'examples': ['If I were you, I would wait.', 'If he had prepared, he would succeed.']},
                  [
                      ('mcq', 'Which sentence uses the subjunctive mood?', ['If I am you.', 'If I were you.', 'If I was you.'], 'If I were you.', 'Were is used in the traditional conditional/subjunctive construction.', 1),
                      ('fill_blank', 'If she ___ prepared, the interview would be easier.', ['had', 'has'], 'had', 'Had prepares a past unreal condition.', 2),
                  ]),
             ]),
            ('expert', 2, 'Persuasive & Executive Communication', 'persuasive-executive-communication',
             'Build arguments, diplomatically challenge ideas, and communicate precisely.',
             [
                 ('Structuring Arguments & Tone', 'reading',
                  'Use evidence and executive tone to persuade.',
                  {'explanation': 'State the claim, support it with evidence, and explain the implication.', 'examples': ['We recommend...', 'The evidence suggests...']},
                  [
                      ('mcq', 'What should follow a clear claim?', ['Evidence', 'Silence', 'A joke'], 'Evidence', 'Evidence supports the claim.', 1),
                      ('fill_blank', 'The data ___ further review before the launch.', ['supports', 'support'], 'supports', 'The singular subject data in this context takes supports.', 2),
                      ('mcq', 'Which tone is most executive?', ['It might perhaps maybe work.', 'The evidence supports proceeding with phase one.', 'We guess this is okay.'], 'The evidence supports proceeding with phase one.', 'It is concise and evidence-based.', 3),
                  ]),
                 ('Hedging, Diplomacy & Precision', 'practice',
                  'Soften claims without reducing clarity.',
                  {'explanation': 'Use measured qualifiers such as tends to, appears to, and may indicate.', 'examples': ['The data appear to suggest...', 'We may need to reconsider.']},
                  [
                      ('mcq', 'Which sentence expresses a diplomatic concern?', ['This will fail.', 'It appears the timeline may need revision.', 'Fix it now.'], 'It appears the timeline may need revision.', 'It is measured and diplomatic.', 1),
                      ('fill_blank', 'The results ___ to indicate a trend.', ['appear', 'appears'], 'appear', 'Results is plural, so use appear.', 2),
                  ]),
             ]),
        ]

        module_count = 0
        lesson_count = 0
        exercise_count = 0

        for level, order, title, slug, description, lessons in curriculum:
            module, _ = Module.objects.update_or_create(
                slug=slug,
                defaults={
                    'level': level,
                    'title': title,
                    'description': description,
                    'order': order,
                    'is_active': True,
                },
            )
            module_count += 1

            for lesson_order, (lesson_title, lesson_type, summary, content, exercises) in enumerate(lessons, 1):
                lesson, _ = Lesson.objects.update_or_create(
                    module=module,
                    order=lesson_order,
                    defaults={
                        'title': lesson_title,
                        'lesson_type': lesson_type,
                        'summary': summary,
                        'content': content,
                        'xp_reward': 10,
                        'is_active': True,
                    },
                )
                lesson_count += 1

                for exercise_type, prompt, options, answer, explanation, exercise_order in exercises:
                    Exercise.objects.update_or_create(
                        lesson=lesson,
                        order=exercise_order,
                        defaults={
                            'question_type': exercise_type,
                            'prompt': prompt,
                            'options': options,
                            'correct_answer': answer,
                            'explanation': explanation,
                        },
                    )
                    exercise_count += 1

        for level in ('beginner', 'medium', 'expert'):
            first_lesson = (
                Lesson.objects.filter(module__level=level, is_active=True)
                .order_by('module__order', 'order', 'id')
                .first()
            )
            if first_lesson is None:
                continue

            listening, _ = Exercise.objects.update_or_create(
                lesson=first_lesson,
                order=4,
                defaults={
                    'question_type': 'listening',
                    'prompt': 'Listen and repeat: Good communication builds confidence.',
                    'options': [],
                    'correct_answer': 'Good communication builds confidence',
                    'explanation': 'Listen for each word and repeat the sentence clearly.',
                },
            )
            speaking, _ = Exercise.objects.update_or_create(
                lesson=first_lesson,
                order=5,
                defaults={
                    'question_type': 'speaking',
                    'prompt': 'Say: Good communication builds confidence.',
                    'options': [],
                    'correct_answer': 'Good communication builds confidence',
                    'explanation': 'Speak at a natural pace and include every key word.',
                },
            )
            exercise_count += 2

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {module_count} modules, {lesson_count} lessons, and {exercise_count} exercises.'
        ))
