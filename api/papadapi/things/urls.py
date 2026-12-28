from django.urls import path

from .parts import PartsView
from .things import (
    RestoreThingView,
    StepsView,
    StepView,
    ThingsOfCollectionView,
    ThingsOfRecordingView,
    ThingView,
)
from .to_do import DoneView, RestoreToDoView, ToDoOfCollectionView, ToDoView

urlpatterns = [
    path("group/<int:id>/parts/", PartsView.as_view()),
    path("group/<int:id>/things/", ThingsOfCollectionView.as_view()),
    path("archive/<uuid:uuid>/things/", ThingsOfRecordingView.as_view()),
    path("things/<uuid:uuid>/", ThingView.as_view()),
    path("things/<uuid:uuid>/restore/", RestoreThingView.as_view()),
    path("things/<uuid:uuid>/steps/", StepsView.as_view()),
    path("things/<uuid:uuid>/steps/<int:pk>/", StepView.as_view()),
    path("group/<int:id>/to-do/", ToDoOfCollectionView.as_view()),
    path("to-do/<uuid:uuid>/", ToDoView.as_view()),
    path("to-do/<uuid:uuid>/restore/", RestoreToDoView.as_view()),
    path("to-do/<uuid:uuid>/done/", DoneView.as_view()),
]
