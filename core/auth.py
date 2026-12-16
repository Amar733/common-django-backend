from ninja.security import HttpBearer
from ninja.errors import HttpError


class ProjectTokenAuth(HttpBearer):
    """
    Reusable token auth for any project.
    Each project passes its own User model.
    Usage: auth = ProjectTokenAuth(UserModel)
    """
    def __init__(self, user_model):
        self.user_model = user_model
        super().__init__()

    def authenticate(self, request, token):
        try:
            user = self.user_model.objects.get(token=token)
            request.project_user = user
            return user
        except self.user_model.DoesNotExist:
            raise HttpError(401, 'Invalid or expired token')
