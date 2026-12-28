from django.urls import path

from papadapi.crdt.views import MayEditView, YDocStateView

urlpatterns = [
    path("<uuid:media_uuid>/", YDocStateView.as_view(), name="crdt-doc-state"),
    path("<uuid:media_uuid>/may-edit/", MayEditView.as_view(), name="crdt-may-edit"),
]
