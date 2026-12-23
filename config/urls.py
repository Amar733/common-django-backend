from django.contrib import admin
from django.urls import path
from ninja import NinjaAPI
from projects.creator.api import router as creator_router
from projects.english_app.api import router as english_app_router
from projects.rms.api import rms_api

api = NinjaAPI(title='Common Backend API', version='1.0.0')
api.add_router('/creator/', creator_router)
#api/creator/..

api.add_router('/english-app/', english_app_router)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/rms/', rms_api.urls),
    path('api/', api.urls),
]

