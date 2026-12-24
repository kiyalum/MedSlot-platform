from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from apps.bookings.models import Booking

from .cache import bump_slots_version
from .models import TimeSlot


def _slot_cache_targets(slot: TimeSlot) -> set[tuple[int, str]]:
    start_local = timezone.localtime(slot.start_at)
    date_str = start_local.strftime("%Y-%m-%d")
    return {(slot.procedure_id, date_str)}


def _schedule_bump(targets: set[tuple[int, str]]) -> None:
    if not targets:
        return

    def _run():
        for procedure_id, date_str in targets:
            bump_slots_version(procedure_id, date_str)

    transaction.on_commit(_run)


@receiver(pre_save, sender=TimeSlot)
def timeslot_pre_save(sender, instance: TimeSlot, **kwargs):
    if not instance.pk:
        instance._prev_slot_target = None
        return
    try:
        previous = sender.objects.only("procedure_id", "start_at").get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._prev_slot_target = None
        return
    instance._prev_slot_target = _slot_cache_targets(previous)


@receiver(post_save, sender=TimeSlot)
def timeslot_post_save(sender, instance: TimeSlot, **kwargs):
    targets = _slot_cache_targets(instance)
    prev_targets = getattr(instance, "_prev_slot_target", None)
    if prev_targets:
        targets |= prev_targets
    _schedule_bump(targets)


@receiver(post_delete, sender=TimeSlot)
def timeslot_post_delete(sender, instance: TimeSlot, **kwargs):
    _schedule_bump(_slot_cache_targets(instance))


@receiver(pre_save, sender=Booking)
def booking_pre_save(sender, instance: Booking, **kwargs):
    if not instance.pk:
        instance._prev_booking_slot_id = None
        return
    try:
        previous = sender.objects.only("slot_id").get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._prev_booking_slot_id = None
        return
    instance._prev_booking_slot_id = previous.slot_id


@receiver(post_save, sender=Booking)
def booking_post_save(sender, instance: Booking, **kwargs):
    slot_ids = {instance.slot_id}
    prev_slot_id = getattr(instance, "_prev_booking_slot_id", None)
    if prev_slot_id and prev_slot_id != instance.slot_id:
        slot_ids.add(prev_slot_id)

    slots = TimeSlot.objects.filter(pk__in=slot_ids).only("procedure_id", "start_at")
    targets: set[tuple[int, str]] = set()
    for slot in slots:
        targets |= _slot_cache_targets(slot)
    _schedule_bump(targets)


@receiver(post_delete, sender=Booking)
def booking_post_delete(sender, instance: Booking, **kwargs):
    slot = getattr(instance, "slot", None)
    if slot is None:
        slot = (
            TimeSlot.objects.filter(pk=instance.slot_id)
            .only("procedure_id", "start_at")
            .first()
        )
    if slot is not None:
        _schedule_bump(_slot_cache_targets(slot))
