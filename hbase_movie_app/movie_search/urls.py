# movie_search/urls.py

from django.urls import path
from . import views

app_name = 'movie_search' # 定义应用命名空间

urlpatterns = [
    path('', views.search_movies_view, name='search'),
]