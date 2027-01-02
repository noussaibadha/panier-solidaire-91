"""Créneaux de retrait proposés par l'application (RG-05).

Le commerce choisit un créneau parmi ceux d'aujourd'hui et de demain qui ne sont
pas encore terminés. Les plages sont fixes dans le MVP : elles pourront venir
d'un réglage par commerce en v2 sans changer le modèle (début et fin en base).
"""

from datetime import datetime, time, timedelta

from django.utils import timezone

DAILY_SLOTS = [
    (time(9), time(11)),
    (time(11), time(13)),
    (time(14), time(16)),
    (time(17), time(18)),
    (time(18), time(19)),
]


def slot_key(start: datetime) -> str:
    return timezone.localtime(start).strftime("%Y-%m-%dT%H:%M")


def available_slots(now=None, last_day=None):
    """Liste de (clé, début, fin, libellé) pour aujourd'hui et demain.

    last_day : dernier jour de retrait possible. B-08 : avec une DLC, le lot doit être
    retiré au plus tard le jour de la DLC ; les créneaux suivants ne sont pas proposés.
    """
    now = timezone.localtime(now or timezone.now())
    slots = []
    for day_offset, day_label in ((0, "Aujourd'hui"), (1, "Demain")):
        day = now.date() + timedelta(days=day_offset)
        if last_day is not None and day > last_day:
            continue
        for start_t, end_t in DAILY_SLOTS:
            start = timezone.make_aware(datetime.combine(day, start_t))
            end = timezone.make_aware(datetime.combine(day, end_t))
            if end <= now:
                continue
            label = f"{day_label}, {start_t.hour}h à {end_t.hour}h"
            slots.append((slot_key(start), start, end, label))
    return slots


def slot_from_key(key, now=None, last_day=None):
    for k, start, end, label in available_slots(now, last_day):
        if k == key:
            return start, end, label
    return None
