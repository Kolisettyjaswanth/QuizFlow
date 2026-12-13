from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from quizzes import views
from quizzes.signup import signup

urlpatterns = [
    path("signup/", signup, name="signup"),
    path("login/", LoginView.as_view(template_name="login.html")),
    path("logout/", LogoutView.as_view()),
    path("", views.home, name="home"),
    path("edit/<int:pk>/", views.edit, name="edit"),
    path("results/<int:pk>/", views.results, name="results"),
    path("results/<int:pk>/export.csv", views.export_results, name="export_results"),
    path("exam/<uuid:code>/", views.exam, name="exam"),
    path("exam/<uuid:code>/<uuid:receipt>/", views.exam, name="receipt"),
]
