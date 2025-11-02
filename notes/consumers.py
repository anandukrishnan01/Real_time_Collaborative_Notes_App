import json
import redis
from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth.models import AnonymousUser
from django.db import models
from django.db.models import Q


class NoteConsumer(AsyncWebsocketConsumer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.note_id = None
        self.user = None
        self.redis_client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)

    async def connect(self):
        self.note_id = self.scope['url_route']['kwargs']['note_id']
        self.user = self.scope['user']

        if self.user == AnonymousUser():
            await self.close()
            return

        # Check if user has permission to access this note
        if not await self.has_note_permission():
            await self.close()
            return

        # Join note group
        await self.channel_layer.group_add(
            f"note_{self.note_id}",
            self.channel_name
        )

        await self.accept()

        # Add user to active users set
        await self.add_active_user()

        # Send current active users and edit locks
        await self.send_active_users()
        await self.send_current_locks()

    async def disconnect(self, close_code):
        if self.note_id and self.user != AnonymousUser():
            # Remove user from active users
            await self.remove_active_user()

            # Leave note group
            await self.channel_layer.group_discard(
                f"note_{self.note_id}",
                self.channel_name
            )

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
            message_type = data.get('type')

            if message_type == 'typing_start':
                await self.handle_typing_start(data)
            elif message_type == 'typing_stop':
                await self.handle_typing_stop(data)
            elif message_type == 'content_update':
                await self.handle_content_update(data)
            elif message_type == 'lock_request':
                await self.handle_lock_request(data)
            elif message_type == 'lock_release':
                await self.handle_lock_release(data)

        except json.JSONDecodeError:
            await self.send_error("Invalid JSON format")

    async def handle_typing_start(self, data):
        """Handle typing indicator start"""
        await self.channel_layer.group_send(
            f"note_{self.note_id}",
            {
                'type': 'typing_indicator',
                'user_id': str(self.user.id),
                'user_name': self.user.get_full_name(),
                'is_typing': True
            }
        )

    async def handle_typing_stop(self, data):
        """Handle typing indicator stop"""
        await self.channel_layer.group_send(
            f"note_{self.note_id}",
            {
                'type': 'typing_indicator',
                'user_id': str(self.user.id),
                'user_name': self.user.get_full_name(),
                'is_typing': False
            }
        )

    async def handle_content_update(self, data):
        """Handle real-time content updates"""
        content = data.get('content', '')
        version = data.get('version', 1)

        # Broadcast update to all users in the group
        await self.channel_layer.group_send(
            f"note_{self.note_id}",
            {
                'type': 'content_update',
                'user_id': str(self.user.id),
                'user_name': self.user.get_full_name(),
                'content': content,
                'version': version,
                'timestamp': data.get('timestamp')
            }
        )

    async def handle_lock_request(self, data):
        """Handle edit lock request"""
        section = data.get('section', 'content')
        lock_key = f"note_lock:{self.note_id}:{section}"

        # Try to acquire lock
        acquired = await self.acquire_lock(lock_key)

        if acquired:
            await self.channel_layer.group_send(
                f"note_{self.note_id}",
                {
                    'type': 'lock_acquired',
                    'user_id': str(self.user.id),
                    'user_name': self.user.get_full_name(),
                    'section': section
                }
            )
        else:
            # Send lock status
            current_locker = await self.get_current_locker(lock_key)
            await self.send(json.dumps({
                'type': 'lock_denied',
                'section': section,
                'current_user': current_locker
            }))

    async def handle_lock_release(self, data):
        """Handle edit lock release"""
        section = data.get('section', 'content')
        lock_key = f"note_lock:{self.note_id}:{section}"

        await self.release_lock(lock_key)

        await self.channel_layer.group_send(
            f"note_{self.note_id}",
            {
                'type': 'lock_released',
                'user_id': str(self.user.id),
                'section': section
            }
        )

    # WebSocket event handlers
    async def note_updated(self, event):
        """Handle note update broadcasts from Django signals"""
        await self.send(text_data=json.dumps({
            'type': 'note_updated',
            'note_id': event['note_id'],
            'title': event['title'],
            'content': event['content'],
            'updated_at': event['updated_at'],
            'updated_by': event['updated_by']
        }))

    async def typing_indicator(self, event):
        """Handle typing indicator broadcasts"""
        await self.send(text_data=json.dumps({
            'type': 'typing_indicator',
            'user_id': event['user_id'],
            'user_name': event['user_name'],
            'is_typing': event['is_typing']
        }))

    async def content_update(self, event):
        """Handle content update broadcasts"""
        # Only send to other users
        if event['user_id'] != str(self.user.id):
            await self.send(text_data=json.dumps({
                'type': 'content_update',
                'user_id': event['user_id'],
                'user_name': event['user_name'],
                'content': event['content'],
                'version': event['version'],
                'timestamp': event['timestamp']
            }))

    async def lock_acquired(self, event):
        """Handle lock acquired broadcasts"""
        await self.send(text_data=json.dumps({
            'type': 'lock_acquired',
            'user_id': event['user_id'],
            'user_name': event['user_name'],
            'section': event['section']
        }))

    async def lock_released(self, event):
        """Handle lock released broadcasts"""
        await self.send(text_data=json.dumps({
            'type': 'lock_released',
            'user_id': event['user_id'],
            'section': event['section']
        }))

    # Redis operations
    @database_sync_to_async
    def has_note_permission(self):
        """Check if user has permission to access the note"""
        from notes.models import Note
        return Note.objects.filter(
            pk=self.note_id,
            is_deleted=False
        ).filter(
            Q(owner=self.user) | Q(collaborators=self.user)
        ).exists()

    async def add_active_user(self):
        """Add user to active users set"""
        key = f"note_active_users:{self.note_id}"
        await sync_to_async(self.redis_client.sadd)(key, str(self.user.id))
        await sync_to_async(self.redis_client.expire)(key, 3600)  # 1 hour expiry

    async def remove_active_user(self):
        """Remove user from active users set"""
        key = f"note_active_users:{self.note_id}"
        await sync_to_async(self.redis_client.srem)(key, str(self.user.id))

    async def send_active_users(self):
        """Send list of active users to the client"""
        key = f"note_active_users:{self.note_id}"
        active_users = await sync_to_async(self.redis_client.smembers)(key)

        # Get user details
        from accounts.models import User
        users = await sync_to_async(list)(
            User.objects.filter(id__in=active_users).values('id', 'first_name', 'last_name')
        )

        await self.send(json.dumps({
            'type': 'active_users',
            'users': [
                {
                    'id': str(user['id']),  # <-- convert UUID to string
                    'first_name': user['first_name'],
                    'last_name': user['last_name']
                }
                for user in users
            ]
        }))

    async def send_current_locks(self):
        """Send current edit locks to the client"""
        lock_pattern = f"note_lock:{self.note_id}:*"
        locks = await sync_to_async(self.redis_client.keys)(lock_pattern)

        current_locks = {}
        for lock_key in locks:
            section = lock_key.split(':')[-1]
            user_id = await sync_to_async(self.redis_client.get)(lock_key)
            if user_id:
                from accounts.models import User
                user = await sync_to_async(User.objects.filter(id=user_id).first)()
                if user:
                    current_locks[section] = {
                        'user_id': user_id,
                        'user_name': user.get_full_name()
                    }

        await self.send(json.dumps({
            'type': 'current_locks',
            'locks': current_locks
        }))

    async def acquire_lock(self, lock_key):
        """Acquire edit lock using Redis"""
        return await sync_to_async(self.redis_client.setnx)(
            lock_key,
            str(self.user.id)
        )

    async def release_lock(self, lock_key):
        """Release edit lock"""
        # Only release if this user owns the lock
        current_owner = await sync_to_async(self.redis_client.get)(lock_key)
        if current_owner == str(self.user.id):
            await sync_to_async(self.redis_client.delete)(lock_key)

    async def get_current_locker(self, lock_key):
        """Get current lock owner"""
        user_id = await sync_to_async(self.redis_client.get)(lock_key)
        if user_id:
            from accounts.models import User
            user = await sync_to_async(User.objects.filter(id=user_id).first)()
            return {
                'user_id': user_id,
                'user_name': user.get_full_name() if user else 'Unknown'
            }
        return None

    async def send_error(self, message):
        """Send error message to client"""
        await self.send(json.dumps({
            'type': 'error',
            'message': message
        }))
