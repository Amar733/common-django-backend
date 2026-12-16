from ninja import Schema


class RegisterIn(Schema):
    first_name: str
    last_name: str
    mobile: str
    current_level: str = 'beginner'


class LoginIn(Schema):
    mobile: str


class UpdateLevelIn(Schema):
    current_level: str


class AnswerIn(Schema):
    exercise_id: int
    answer: str


class LessonSubmitIn(Schema):
    answers: list[AnswerIn] = []


class SpeakIn(Schema):
    transcript: str = ''


class VoiceChatIn(Schema):
    scenario: str = ''
    transcript: str = ''
    turns: list[dict] = []
