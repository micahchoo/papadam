from django.urls import path

from papadapi.media_relation.bin import BinView
from papadapi.media_relation.views import AnnotationRepliesView, MediaRefAnnotationsView

urlpatterns = [
    path("bin/<int:group_id>/", BinView.as_view(), name="bin"),
    path(
        "replies/<uuid:annotation_uuid>/",
        AnnotationRepliesView.as_view(),
        name="annotation-replies",
    ),
    path(
        "media-refs/<uuid:media_uuid>/",
        MediaRefAnnotationsView.as_view(),
        name="media-ref-annotations",
    ),
]
