from django.db.models.signals import post_save
from django.dispatch import receiver
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from .models import Note


@receiver(post_save, sender=Note)
def broadcast_note_update(sender, instance, **kwargs):
    """Broadcast note updates to all connected clients"""
    if kwargs.get('created', False):
        return

    channel_layer = get_channel_layer()

    try:
        async_to_sync(channel_layer.group_send)(
            f'note_{instance.id}',
            {
                'type': 'note_updated',
                'note_id': str(instance.id),
                'title': instance.title,
                'content': instance.content,
                'current_version': instance.current_version,
                'updated_at': instance.updated_at.isoformat(),
                'updated_by': str(instance.updated_by.id) if instance.updated_by else None,
                'updated_by_name': instance.updated_by.get_full_name() if instance.updated_by else None
            }
        )
    except Exception as e:
        # Log the error but don't break the application
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"WebSocket broadcast failed: {e}")
