from django.core.cache import cache
from django.db import models
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from notes.models import Note, NoteVersion
from .pagination import VersionHistoryPagination
from .serializers import NoteSerializer, NoteVersionSerializer
from ..base.functions import create_response_data


@method_decorator(csrf_exempt, name='dispatch')
class NoteListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Get all notes where user is owner or collaborator"""
        notes = Note.objects.filter(
            is_deleted=False
        ).filter(
            models.Q(owner=request.user) | models.Q(collaborators=request.user)
        ).distinct()

        serializer = NoteSerializer(notes, many=True, context={'request': request})
        return Response(create_response_data(200, "OK", serializer.data, {}, "Notes fetched successfully."))

    def post(self, request):
        """Create a new note"""
        serializer = NoteSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            return Response(create_response_data(201, "Created", serializer.data, {}, "Note created successfully."))
        return Response(create_response_data(400, "Error", {}, serializer.errors, "Invalid data."))


class NoteDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get_note_with_permission(self, pk, user):
        """Helper method to get note with permission check"""
        return Note.objects.filter(
            pk=pk,
            is_deleted=False
        ).filter(
            models.Q(owner=user) | models.Q(collaborators=user)
        ).distinct().first()

    def get(self, request, pk):
        """Get note details"""
        note = self.get_note_with_permission(pk, request.user)
        if not note:
            return Response(create_response_data(404, "Not Found", {}, {}, "Note not found or no permission."))

        serializer = NoteSerializer(note, context={'request': request})
        return Response(create_response_data(200, "OK", serializer.data, {}, "Note details fetched successfully."))

    def put(self, request, pk):
        """Update note (full update)"""
        note = self.get_note_with_permission(pk, request.user)
        if not note:
            return Response(create_response_data(404, "Not Found", {}, {}, "Note not found or no permission."))

        serializer = NoteSerializer(note, data=request.data, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            return Response(create_response_data(200, "Updated", serializer.data, {}, "Note updated successfully."))
        return Response(create_response_data(400, "Error", {}, serializer.errors, "Invalid data."))

    def patch(self, request, pk):
        """Partial update note"""
        note = self.get_note_with_permission(pk, request.user)
        if not note:
            return Response(create_response_data(404, "Not Found", {}, {}, "Note not found or no permission."))

        serializer = NoteSerializer(note, data=request.data, partial=True, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            return Response(create_response_data(200, "Updated", serializer.data, {}, "Note updated successfully."))
        return Response(create_response_data(400, "Error", {}, serializer.errors, "Invalid data."))

    def delete(self, request, pk):
        """Soft delete note (only owner can delete)"""
        note = self.get_note_with_permission(pk, request.user)
        if not note or note.owner != request.user:
            return Response(
                create_response_data(403, "Forbidden", {}, {}, "Note not found or no permission to delete."))

        note.is_deleted = True
        note.deleted_by = request.user
        note.save()

        return Response(create_response_data(200, "Deleted", {}, {}, "Note deleted successfully."))


class NoteVersionHistoryAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = VersionHistoryPagination

    def get_note_with_permission(self, pk, user):
        return Note.objects.filter(
            pk=pk,
            is_deleted=False
        ).filter(
            models.Q(owner=user) | models.Q(collaborators=user)
        ).distinct().first()

    def get(self, request, pk):
        note = self.get_note_with_permission(pk, request.user)
        if not note:
            return Response(
                create_response_data(404, "Not Found", {}, {}, "Note not found or no permission.")
            )

        # Get pagination parameters with validation
        try:
            page = max(1, int(request.GET.get('page', 1)))
            page_size = min(
                int(request.GET.get('page_size', self.pagination_class.page_size)),
                self.pagination_class.max_page_size
            )
        except (ValueError, TypeError):
            page = 1
            page_size = self.pagination_class.page_size

        # Generate cache key
        cache_key = f"note_versions:{pk}:page:{page}:size:{page_size}"

        # Check cache for recent pages
        if page <= 5:
            cached_data = cache.get(cache_key)
            if cached_data:
                return Response(
                    create_response_data(
                        200, "OK", cached_data, {}, "Version history fetched from cache."
                    )
                )

        # Get versions from database with optimized query
        versions = NoteVersion.objects.filter(
            note=note
        ).select_related(
            'created_by'
        ).only(
            'version_number', 'title', 'content', 'created_at', 'created_by__id', 'created_by__first_name', 'created_by__last_name'
        ).order_by('-created_at', '-version_number')

        paginator = self.pagination_class()
        paginator.page_size = page_size
        result_page = paginator.paginate_queryset(versions, request)

        serializer = NoteVersionSerializer(
            result_page,
            many=True,
            context={'request': request}
        )

        paginated_data = paginator.get_paginated_response(
            serializer.data,
            cache_key if page <= 5 else None
        )

        return Response(
            create_response_data(
                200, "OK", paginated_data, {}, "Version history fetched successfully."
            )
        )


class AddCollaboratorAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        """Add collaborator to note (only owner can add)"""
        note = Note.objects.filter(pk=pk, owner=request.user, is_deleted=False).first()
        if not note:
            return Response(create_response_data(404, "Not Found", {}, {}, "Note not found or no permission."))

        collaborator_id = request.data.get('user_id')
        if not collaborator_id:
            return Response(create_response_data(400, "Error", {}, {}, "User ID is required."))

        try:
            collaborator = User.objects.get(pk=collaborator_id, is_active=True)

            if collaborator == request.user:
                return Response(create_response_data(400, "Error", {}, {}, "Cannot add yourself as collaborator."))

            if note.collaborators.filter(pk=collaborator_id).exists():
                return Response(create_response_data(400, "Error", {}, {}, "User is already a collaborator."))

            note.collaborators.add(collaborator)
            return Response(create_response_data(200, "Success", {}, {}, "Collaborator added successfully."))

        except User.DoesNotExist:
            return Response(create_response_data(404, "Not Found", {}, {}, "User not found."))


class RemoveCollaboratorAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        """Remove collaborator from note (only owner can remove)"""
        note = Note.objects.filter(pk=pk, owner=request.user, is_deleted=False).first()
        if not note:
            return Response(create_response_data(404, "Not Found", {}, {}, "Note not found or no permission."))

        collaborator_id = request.data.get('user_id')
        if not collaborator_id:
            return Response(create_response_data(400, "Error", {}, {}, "User ID is required."))

        try:
            from accounts.models import User
            collaborator = User.objects.get(pk=collaborator_id, is_active=True)

            if not note.collaborators.filter(pk=collaborator_id).exists():
                return Response(create_response_data(400, "Error", {}, {}, "User is not a collaborator."))

            note.collaborators.remove(collaborator)
            return Response(create_response_data(200, "Success", {}, {}, "Collaborator removed successfully."))

        except User.DoesNotExist:
            return Response(create_response_data(404, "Not Found", {}, {}, "User not found."))
