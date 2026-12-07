from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("rewrite/stream", views.rewrite_stream, name="rewrite_stream"),
    path("login", views.login, name="login"),
    path("logout", views.logout, name="logout"),
    path("callback", views.callback, name="callback"),
    path("history", views.history, name="history"),
]
