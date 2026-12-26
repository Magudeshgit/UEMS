from django.db.models.signals import post_save
from django.dispatch import receiver
from provision.models import Event, EventTrack, EventRound, RegistrationConfiguration
from django.utils import timezone

@receiver(post_save, sender=Event)
def create_default_consumables(sender, instance, created, **kwargs):
    if not created or instance.event_generic != "EXECUTION": return
    default_track = EventTrack.objects.create(event = instance,
                                              track_name = f"{instance.event_name} - Default Track",
                                              creator = instance.creator,
                                              default_track = True
                                              )
    default_round = EventRound.objects.create(track = default_track,
                                              round_name = f"{instance.event_name} - Default Public Round",
                                              round_generic = "PUBLIC",
                                              round_mode = "OFFLINE",
                                              round_start = instance.event_start,
                                              round_end = instance.event_end,
                                              round_venue = instance.event_venue,
                                              compulsory_participation = True,
                                              creator = instance.creator,
                                              default_round = True
                                              )
    
    unset_window = timezone.now()
    default_registration_config = RegistrationConfiguration.objects.create(round = default_round,
                                                                           registration_start = unset_window,
                                                                           registration_end = unset_window,
                                                                           max_participants = 100,
                                                                           
                                                                           creator = instance.creator,
                                                                           )
