from django.db import models
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from base.models import BaseModel


class Note(BaseModel):
    title = models.CharField(max_length=255)
    content = models.TextField(blank=True)
    owner = models.ForeignKey("accounts.User", related_name="owned_notes", on_delete=models.CASCADE)
    collaborators = models.ManyToManyField("accounts.User", related_name="collaborated_notes", blank=True)
    current_version = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "notes_note"
        verbose_name = _("note")
        verbose_name_plural = _("notes")
        ordering = ("-updated_at", "title")

    def __str__(self):
        return self.title


class NoteVersion(BaseModel):
    note = models.ForeignKey(Note, related_name="versions", on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    version_number = models.PositiveIntegerField()
    content = models.TextField()

    class Meta:
        db_table = "notes_note_version"
        verbose_name = _("note_version")
        verbose_name_plural = _("note_versions")
        ordering = ("-version_number",)
        unique_together = ('note', 'version_number')

    def __str__(self):
        return f"{self.note.title} (v{self.version_number})"
