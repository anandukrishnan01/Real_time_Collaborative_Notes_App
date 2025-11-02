from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from rest_framework import serializers
from api.v1.base.functions import get_auto_id
from api.v1.base.serializers import BaseModelSerializer
from notes.models import NoteVersion, Note


class NoteVersionSerializer(BaseModelSerializer):
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)

    class Meta:
        model = NoteVersion
        fields = BaseModelSerializer.COMMON_FIELDS + (
            'note', 'version_number', 'title', 'content', 'created_by', 'created_by_name'
        )


class NoteSerializer(BaseModelSerializer):
    versions = NoteVersionSerializer(many=True, read_only=True)
    owner_name = serializers.CharField(source='owner.get_full_name', read_only=True)
    collaborators_data = serializers.SerializerMethodField()

    class Meta:
        model = Note
        fields = BaseModelSerializer.COMMON_FIELDS + (
            'title', 'content', 'owner', 'owner_name', 'collaborators',
            'collaborators_data', 'versions', 'current_version'
        )
        read_only_fields = ('owner', 'current_version')

    def get_collaborators_data(self, obj):
        return [{'id': user.id, 'name': user.get_full_name()} for user in obj.collaborators.all()]

    def create(self, validated_data):
        request = self.context.get('request')
        collaborators = validated_data.pop('collaborators', [])

        # Create note
        note = Note.objects.create(
            **validated_data,
            owner=request.user,
            auto_id=get_auto_id(Note),
            created_by=request.user,
        )

        if collaborators:
            note.collaborators.set(collaborators)

        NoteVersion.objects.create(
            note=note,
            version_number=1,
            title=note.title,
            content=note.content,
            created_by=request.user,
            auto_id=get_auto_id(NoteVersion)
        )

        return note

    def update(self, instance, validated_data):
        request = self.context.get('request')

        # Store old data for comparison
        old_title = instance.title
        old_content = instance.content

        # Update the note instance
        instance.title = validated_data.get('title', instance.title)
        instance.content = validated_data.get('content', instance.content)

        # Create new version only if content or title changed
        if old_title != instance.title or old_content != instance.content:
            new_version_number = instance.current_version + 1

            NoteVersion.objects.create(
                note=instance,
                version_number=new_version_number,
                title=instance.title,
                content=instance.content,
                updated_by=request.user,
                auto_id=get_auto_id(NoteVersion)
            )

            # Update current version
            instance.current_version = new_version_number

        instance.save()

        # Broadcast update via WebSocket
        self.broadcast_note_update(instance)

        return instance

    def broadcast_note_update(self, instance):
        """Broadcast note update to all connected clients"""
        try:
            channel_layer = get_channel_layer()
            async_to_sync(channel_layer.group_send)(
                f'note_{instance.id}',
                {
                    'type': 'note_saved',
                    'note_id': str(instance.id),
                    'title': instance.title,
                    'content': instance.content,
                    'current_version': instance.current_version,
                    'updated_at': instance.updated_at.isoformat(),
                    'updated_by': str(instance.updated_by.id) if instance.updated_by else None
                }
            )
        except Exception as e:
            # Don't break the API if WebSocket fails
            print(f"WebSocket broadcast failed: {e}")
