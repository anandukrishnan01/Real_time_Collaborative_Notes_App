from django.urls import path
from . import views

app_name = 'notes'

urlpatterns = [
    path('', views.NoteListCreateAPIView.as_view(), name='note-list-create'),
    path('<uuid:pk>/', views.NoteDetailAPIView.as_view(), name='note-detail'),
    path('<uuid:pk>/versions/', views.NoteVersionHistoryAPIView.as_view(), name='note-version-history'),
    path('<uuid:pk>/add-collaborator/', views.AddCollaboratorAPIView.as_view(), name='add-collaborator'),
    path('<uuid:pk>/remove-collaborator/', views.RemoveCollaboratorAPIView.as_view(), name='remove-collaborator'),

   ]
