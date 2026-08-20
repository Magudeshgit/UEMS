from django.db.models.signals import m2m_changed, post_save
from django.dispatch import receiver
from .models import CustomUser
from django.contrib.auth.models import Group
from django.contrib.auth import get_user_model


# user = get_user_model()
# @receiver(post_save, sender=user)
# def organizer_creation(sender, instance, created, **kwargs):
#     print("Signal Triggered", instance, created, instance.groups.all())
#     try:
#         event_creator_group = Group.objects.get(name="event_creator")
#         organizer_group = Group.objects.get(name="organizer")
#     except Group.DoesNotExist:
#         print("tst")
#         return

#     # If event_creator was just added
#     if event_creator_group.pk in instance.groups.all():
#         print("Adding organizer group")
#         if not instance.groups.filter(pk=organizer_group.pk).exists():
#             instance.groups.add(organizer_group)
