from django.contrib import admin
from django.urls import path
from catalog import registration_views, review_views, session_views, profile_views
from catalog.analytics_views import CuratorAnalyticsExportView, CuratorAnalyticsView
from catalog.application_views import StudentApplications
from catalog.notification_views import Notifications, UnreadNotificationCount, NotificationReadState
from catalog.workflow_views import CuratorApplications, CuratorDecision, ResubmitApplication
from catalog.matching import PlacementMatches
from catalog.views import PlacementDetail, PlacementList

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/csrf/", session_views.csrf_cookie, name="auth-csrf"),
    path("api/auth/session/", session_views.current_session, name="auth-session"),
    path("api/auth/login/", session_views.session_login, name="auth-login"),
    path("api/auth/register/", registration_views.register_student, name="auth-register"),
    path("api/auth/logout/", session_views.session_logout, name="auth-logout"),
    path("api/student/profile/", profile_views.StudentProfileView.as_view(), name="student-profile"),
    path("api/student/favorites/", profile_views.StudentFavoritesView.as_view(), name="student-favorites"),
    path("api/student/favorites/<int:pk>/", profile_views.StudentFavoriteView.as_view(), name="student-favorite"),
    path("api/student/match/", profile_views.StudentMatchesView.as_view(), name="student-match"),
    path("api/notifications/", Notifications.as_view(), name="notifications"),
    path("api/notifications/unread-count/", UnreadNotificationCount.as_view(), name="notification-unread-count"),
    path("api/notifications/<int:pk>/", NotificationReadState.as_view(), name="notification-read-state"),
    path("api/applications/", StudentApplications.as_view(), name="student-applications"),
    path("api/applications/<int:pk>/resubmit/", ResubmitApplication.as_view(), name="application-resubmit"),
    path("api/curator/applications/", CuratorApplications.as_view(), name="curator-applications"),
    path("api/curator/applications/<int:pk>/return/", CuratorDecision.as_view(), {"action": "return"}, name="application-return"),
    path("api/curator/applications/<int:pk>/approve/", CuratorDecision.as_view(), {"action": "approve"}, name="application-approve"),
    path("api/curator/applications/<int:pk>/complete/", CuratorDecision.as_view(), {"action": "complete"}, name="application-complete"),
    path("api/reviews/", review_views.StudentReviews.as_view(), name="student-reviews"),
    path("api/reviews/<int:pk>/resubmit/", review_views.CorrectReview.as_view(), name="review-resubmit"),
    path("api/curator/reviews/", review_views.CuratorReviews.as_view(), name="curator-reviews"),
    path("api/curator/reviews/<int:pk>/publish/", review_views.ModerateReview.as_view(), {"action": "publish"}, name="review-publish"),
    path("api/curator/reviews/<int:pk>/return/", review_views.ModerateReview.as_view(), {"action": "return"}, name="review-return"),
    path("api/curator/reviews/<int:pk>/recall/", review_views.ModerateReview.as_view(), {"action": "recall"}, name="review-recall"),
    path("api/curator/analytics/", CuratorAnalyticsView.as_view(), name="curator-analytics"),
    path("api/curator/analytics/export/", CuratorAnalyticsExportView.as_view(), name="curator-analytics-export"),
    path("api/organizations/<int:pk>/reviews/", review_views.PublishedReviews.as_view(), {"scope": "organization"}, name="organization-reviews"),
    path("api/organizations/<int:pk>/stats/", review_views.ReviewStatistics.as_view(), {"scope": "organization"}, name="organization-stats"),
    path("api/placements/<int:pk>/reviews/", review_views.PublishedReviews.as_view(), {"scope": "placement"}, name="placement-reviews"),
    path("api/placements/<int:pk>/stats/", review_views.ReviewStatistics.as_view(), {"scope": "placement"}, name="placement-stats"),
    path("api/placements/match/", PlacementMatches.as_view(), name="placement-match"),
    path("api/placements/", PlacementList.as_view(), name="placement-list"),
    path("api/placements/<int:pk>/", PlacementDetail.as_view(), name="placement-detail"),
]
