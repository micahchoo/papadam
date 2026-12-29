from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve as serve_static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenRefreshView,
    TokenVerifyView,
)

from papadapi.annotate.changes import ChangesView, ChangeView, ProposeChangeView
from papadapi.annotate.merge_tags import MergeTagsView
from papadapi.annotate.news import NewsView
from papadapi.annotate.reactions import ReactionsView, ReactionView
from papadapi.annotate.to_recording import ToRecordingView
from papadapi.annotate.views import (
    AnnotationAddTag,
    AnnotationByMediaRetreiveSet,
    AnnotationCreateSet,
    AnnotationRemoveTag,
    AnnotationRetreiveSet,
    GroupAnnotationStats,
    InstanceAnnotationStats,
)
from papadapi.archive.change_many import ChangeManyView
from papadapi.archive.from_link import FromLinkView
from papadapi.archive.guests import (
    GroupGuestLinkView,
    GuestUndoView,
    GuestView,
)
from papadapi.archive.places import MapView, PlaceView
from papadapi.archive.play_lists import (
    AddToListView,
    GreetingView,
    PlayListsView,
    PlayListView,
    ProgrammeView,
)
from papadapi.archive.receipts import ReceiptOfRecordingView, ReceiptView
from papadapi.archive.saved_searches import SavedSearchesView, SavedSearchView
from papadapi.archive.similar import SimilarView
from papadapi.archive.take_back import AskView, TakeBackListView, TakeBackView
from papadapi.archive.versions import (
    ChaptersView,
    CleanSoundView,
    ClipView,
    HideFacesView,
    HideVoiceView,
    TurnsView,
)
from papadapi.archive.views import (
    ConsentView,
    CoverView,
    FavouriteView,
    GroupMediaStats,
    InstanceMediaStats,
    LanguagesView,
    MediaStoreAddTag,
    MediaStoreCopySet,
    MediaStoreCreateSet,
    MediaStoreRemoveTag,
    MediaStoreTranscriptView,
    MediaStoreUpdateSet,
    ProofView,
    SpeakersView,
)
from papadapi.archive.whatsapp import WhatsAppView
from papadapi.archive.when import YearsView
from papadapi.archive.words import WordsView
from papadapi.common.activity import ActivityView
from papadapi.common.asks import AskToJoinView, JoinRequestsView, JoinRequestView
from papadapi.common.files import serve_file
from papadapi.common.invites import GroupInviteView, InviteView
from papadapi.common.marks import MarkView
from papadapi.common.own_words import LanguagesOfWordsView, OwnWordsView
from papadapi.common.throttling import ReadThrottle, RenewalThrottle
from papadapi.common.uiconfig_views import UIConfigView
from papadapi.common.uploads import (
    PartialUploadsView,
    PartialUploadView,
    UploadPartView,
)
from papadapi.common.views import (
    GroupManagementViewSet,
    GroupTagGraphView,
    GroupViewSet,
    HealthCheck,
    InstanceGroupStats,
    RuntimeConfigView,
    TagPictureView,
    TagsViewSet,
)
from papadapi.embed import embed_note, embed_page
from papadapi.health import HealthReportView
from papadapi.importexport.sync import (
    GroupSyncDoorView,
    GroupSyncPartnerView,
    GroupSyncView,
    SyncDoorView,
)
from papadapi.importexport.table import TableView
from papadapi.importexport.views import (
    ExportGroupCreateListSet,
    ImportExportGroupViewSet,
    ImportGroupCreateSet,
    UserImportExportViewer,
)
from papadapi.numbers import (
    HelpedArchivesView,
    HelpedArchiveView,
    NumbersLinkView,
    NumbersView,
)
from papadapi.oai import oai
from papadapi.podcast import podcast_feed
from papadapi.sharing import open_file, share_page, share_picture
from papadapi.update import UpdateView
from papadapi.users.hello import HellosView, HelloView
from papadapi.users.login_card import CardLoginView, MyCardView
from papadapi.users.password_reset import PasswordResetRequestView
from papadapi.users.second_step import LoginView, MySecondStepView
from papadapi.users.views import InstanceUserStats, SearchUserView

router = DefaultRouter(trailing_slash=True)

# Users
router.register(r"users/search", SearchUserView, basename="SearchUserRoute")

# Archive
router.register(r"archive", MediaStoreUpdateSet, basename="MediaStoreUpdateRoute")
router.register(r"archive", MediaStoreCreateSet, basename="MediaStoreCreateRoute")
router.register(r"archive/copy", MediaStoreCopySet, basename="MediaStoreCopyRoute")
router.register(
    r"archive/remove_tag", MediaStoreRemoveTag, basename="MediaStoreRemoveTagRoute"
)
router.register(
    r"archive/add_tag", MediaStoreAddTag, basename="MediaStoreAddTagRoute"
)

# Common
router.register(r"tags", TagsViewSet, basename="TagsRoute")
router.register(r"group", GroupViewSet, basename="GroupRoute")
router.register(r"group", GroupManagementViewSet, basename="GroupManagementRoute")
router.register(
    r"group/taggraph", GroupTagGraphView, basename="GroupTagGraphRoute"
)

# Annotations
router.register(r"annotate", AnnotationCreateSet, basename="CreateAnnotationRoute")
router.register(
    r"annotate", AnnotationRetreiveSet, basename="RetrieveAnnotationRoute"
)
router.register(
    r"annotate/search",
    AnnotationByMediaRetreiveSet,
    basename="SearchAnnotationRoute",
)
router.register(
    r"annotate/remove_tag",
    AnnotationRemoveTag,
    basename="RemoveTagFromAnnotationRoute",
)
router.register(
    r"annotate/add_tag", AnnotationAddTag, basename="AddTagToAnnotationRoute"
)

# Import / Export
router.register(r"export", ExportGroupCreateListSet, basename="CreateExportRoute")
router.register(r"export", ImportExportGroupViewSet, basename="ExportRoute")
router.register(r"import", ImportGroupCreateSet, basename="CreateImportRoute")
router.register(r"import", ImportExportGroupViewSet, basename="ImportRoute")
router.register(
    r"myierequests", UserImportExportViewer, basename="UserImportExportRoute"
)

# Stats
router.register(
    r"instancegroupstats", InstanceGroupStats, basename="InstanceGroupStatsRoute"
)
router.register(
    r"instanceuserstats", InstanceUserStats, basename="InstanceUserStatsRoute"
)
router.register(
    r"instancemediastats", InstanceMediaStats, basename="InstanceMediaStatsRoute"
)
router.register(
    r"instanceannotationstats",
    InstanceAnnotationStats,
    basename="InstanceAnnotationStatsRoute",
)
router.register(
    r"groupannotationstats",
    GroupAnnotationStats,
    basename="GroupAnnotationStatsRoute",
)
router.register(
    r"groupmediastats", GroupMediaStats, basename="GroupMediaStatsRoute"
)


urlpatterns = [
    # ── API v1 ────────────────────────────────────────────────────────────────
    path("api/v1/", include(router.urls)),
    path("api/v1/group/<int:id>/speakers/", SpeakersView.as_view()),
    path("api/v1/lists/", PlayListsView.as_view()),
    path("api/v1/lists/<uuid:uuid>/", PlayListView.as_view()),
    path("api/v1/lists/<uuid:uuid>/add/", AddToListView.as_view()),
    path("api/v1/lists/<uuid:uuid>/greeting/", GreetingView.as_view()),
    path("api/v1/lists/<uuid:uuid>/programme/", ProgrammeView.as_view()),
    path("api/v1/languages/", LanguagesView.as_view()),
    path("api/v1/group/<int:id>/change-many/", ChangeManyView.as_view()),
    path("api/v1/archive/<uuid:uuid>/receipt/", ReceiptOfRecordingView.as_view()),
    path("api/v1/receipt/<str:key>/", ReceiptView.as_view()),
    path("api/v1/group/<int:id>/years/", YearsView.as_view()),
    path("api/v1/group/<int:id>/map/", MapView.as_view()),
    path("api/v1/archive/<uuid:uuid>/place/", PlaceView.as_view()),
    path("api/v1/group/<int:id>/merge-tags/", MergeTagsView.as_view()),
    path("api/v1/saved-searches/", SavedSearchesView.as_view()),
    path("api/v1/saved-searches/<int:pk>/", SavedSearchView.as_view()),
    path("api/v1/group/<int:id>/tag-picture/", TagPictureView.as_view()),
    path("api/v1/group/<int:id>/mark/", MarkView.as_view()),
    path("api/v1/group/<int:group_id>/invite/", GroupInviteView.as_view()),
    path("api/v1/invite/<str:token>/", InviteView.as_view()),
    path("api/v1/group/<int:group_id>/activity/", ActivityView.as_view()),
    path("api/v1/group/<int:group_id>/ask/", AskToJoinView.as_view()),
    path("api/v1/group/<int:group_id>/hellos/", HellosView.as_view()),
    path("api/v1/group/<int:group_id>/guest-link/", GroupGuestLinkView.as_view()),
    path("api/v1/whatsapp/", WhatsAppView.as_view()),
    path("api/v1/guest/undo/", GuestUndoView.as_view()),
    path("api/v1/guest/<str:token>/", GuestView.as_view()),
    path("api/v1/join-requests/", JoinRequestsView.as_view()),
    path("api/v1/join-requests/<int:pk>/", JoinRequestView.as_view()),
    path("api/v1/me/hello/", HelloView.as_view()),
    path("api/v1/me/card/", MyCardView.as_view()),
    path("api/v1/me/second-step/", MySecondStepView.as_view()),
    path("api/v1/numbers-link/", NumbersLinkView.as_view()),
    path("api/v1/numbers/<str:token>/", NumbersView.as_view()),
    path("api/v1/helped-archives/", HelpedArchivesView.as_view()),
    path("api/v1/helped-archives/<int:pk>/", HelpedArchiveView.as_view()),
    path("api/v1/own-words/", LanguagesOfWordsView.as_view()),
    path("api/v1/own-words/<str:language>/", OwnWordsView.as_view()),
    path("api/v1/card-login/", CardLoginView.as_view()),
    path("api/v1/embed/<uuid:uuid>/", embed_page),
    path("api/v1/embed/note/<uuid:uuid>/", embed_note),
    path("api/v1/group/<int:group_id>/podcast.xml", podcast_feed),
    path("api/v1/open-file/<uuid:uuid>/", open_file),
    path("api/v1/oai/", oai),
    path("api/v1/sync/", SyncDoorView.as_view()),
    path("api/v1/group/<int:group_id>/sync/", GroupSyncView.as_view()),
    path("api/v1/group/<int:group_id>/sync/door/", GroupSyncDoorView.as_view()),
    path("api/v1/group/<int:group_id>/sync/partner/", GroupSyncPartnerView.as_view()),
    path("api/v1/health-report/", HealthReportView.as_view()),
    path("api/v1/update/", UpdateView.as_view()),
    path("api/v1/uploads/", PartialUploadsView.as_view()),
    path("api/v1/uploads/<uuid:upload_id>/", PartialUploadView.as_view()),
    path("api/v1/uploads/<uuid:upload_id>/<int:number>/", UploadPartView.as_view()),
    path("api/v1/crdt/", include("papadapi.crdt.urls")),
    path("api/v1/events/", include("papadapi.events.urls")),
    path("api/v1/exhibit/", include("papadapi.exhibit.urls")),
    path("api/v1/", include("papadapi.things.urls")),
    path("api/v1/media-relation/", include("papadapi.media_relation.urls")),
    path("api/v1/files/<str:token>/<path:name>", serve_file, name="file"),
    path("api/v1/share/<str:kind>/<uuid:uuid>/", share_page),
    path("api/v1/share/<str:kind>/<uuid:uuid>/picture/", share_picture),
    path("api/v1/uiconfig/", UIConfigView.as_view(), name="uiconfig"),
    path("api/v1/news/", NewsView.as_view()),
    path("api/v1/take-back/", TakeBackListView.as_view()),
    path("api/v1/take-back/<uuid:uuid>/", TakeBackView.as_view()),
    path("api/v1/archive/<uuid:uuid>/take-back/", AskView.as_view()),
    path("api/v1/archive/<uuid:uuid>/reactions/", ReactionsView.as_view()),
    path("api/v1/reactions/<int:pk>/", ReactionView.as_view()),
    path("api/v1/annotate/<uuid:uuid>/change/", ProposeChangeView.as_view()),
    path("api/v1/annotate/<uuid:uuid>/to-recording/", ToRecordingView.as_view()),
    path("api/v1/note-changes/", ChangesView.as_view()),
    path("api/v1/note-changes/<uuid:uuid>/", ChangeView.as_view()),
    path("api/v1/archive/<uuid:uuid>/words/", WordsView.as_view()),
    path("api/v1/archive/<uuid:uuid>/similar/", SimilarView.as_view()),
    path("api/v1/from-link/", FromLinkView.as_view()),
    path("api/v1/archive/<uuid:uuid>/proof/", ProofView.as_view()),
    path("api/v1/archive/<uuid:uuid>/clean-sound/", CleanSoundView.as_view()),
    path("api/v1/archive/<uuid:uuid>/hide-voice/", HideVoiceView.as_view()),
    path("api/v1/archive/<uuid:uuid>/hide-faces/", HideFacesView.as_view()),
    path("api/v1/archive/<uuid:uuid>/clip/", ClipView.as_view()),
    path("api/v1/archive/<uuid:uuid>/chapters/", ChaptersView.as_view()),
    path("api/v1/archive/<uuid:uuid>/turns/", TurnsView.as_view()),
    path("api/v1/group/<int:id>/table/", TableView.as_view()),
    path("api/v1/archive/<uuid:uuid>/favourite/", FavouriteView.as_view()),
    path("api/v1/archive/<uuid:uuid>/consent/", ConsentView.as_view()),
    path("api/v1/archive/<uuid:uuid>/cover/", CoverView.as_view()),
    path(
        "api/v1/archive/<str:uuid>/transcript/",
        MediaStoreTranscriptView.as_view(),
        name="archive-transcript",
    ),

    # ── Auth — djoser (user management) + simplejwt (tokens) ─────────────────
    path(
        "auth/users/reset_password/",
        PasswordResetRequestView.as_view(),
        name="password-reset-request",
    ),
    re_path(r"^auth/", include("djoser.urls")),
    path("auth/jwt/create/", LoginView.as_view(), name="jwt-create"),
    path(
        "auth/jwt/refresh/",
        TokenRefreshView.as_view(throttle_classes=[ReadThrottle, RenewalThrottle]),
        name="jwt-refresh",
    ),
    path("auth/jwt/verify/", TokenVerifyView.as_view(), name="jwt-verify"),

    # ── OpenAPI schema & docs ─────────────────────────────────────────────────
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),

    # ── Admin ─────────────────────────────────────────────────────────────────
    path("nimda/", admin.site.urls),

    # ── Health ────────────────────────────────────────────────────────────────
    path("healthcheck/", HealthCheck.as_view(), name="healthcheck"),

    # ── Runtime config (fetched by SvelteKit SPA on startup) ─────────────────
    path("config.json", RuntimeConfigView.as_view(), name="runtime-config"),
]

if settings.DEBUG:
    from django.contrib.staticfiles.urls import staticfiles_urlpatterns

    urlpatterns += staticfiles_urlpatterns()
else:
    # Only the pages for administrators need these few files
    urlpatterns += [
        re_path(
            r"^static/(?P<path>.*)$",
            serve_static,
            {"document_root": settings.STATIC_ROOT},
        )
    ]
