from ninja import Schema


class RegisterIn(Schema):
    first_name: str
    last_name: str
    mobile: str
    current_level: str = 'beginner'
    pin: str = ''


class LoginIn(Schema):
    mobile: str
    pin: str = ''


class SetPinIn(Schema):
    pin: str


class UpdateLevelIn(Schema):
    current_level: str


class AnswerIn(Schema):
    exercise_id: int
    answer: str


class LessonSubmitIn(Schema):
    answers: list[AnswerIn] = []


class ExerciseCheckIn(Schema):
    answer: str = ''


class SpeakIn(Schema):
    transcript: str = ''


class VoiceChatIn(Schema):
    scenario: str = ''
    transcript: str = ''
    turns: list[dict] = []


class QuickDrillSubmitIn(Schema):
    answers: list[AnswerIn] = []


class PlacementSubmitIn(Schema):
    target_level: str
    answers: list[AnswerIn] = []
