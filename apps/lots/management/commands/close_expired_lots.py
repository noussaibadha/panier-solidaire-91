"""RG-03 : passe en Non collecté les lots dont le créneau de retrait est terminé.

À lancer toutes les quinze minutes par une tâche planifiée de l'hébergeur :
    python manage.py close_expired_lots
"""

from django.core.management.base import BaseCommand

from apps.lots.models import Lot


class Command(BaseCommand):
    help = "Passe en Non collecté les lots Déclarés ou Réservés dont le créneau est terminé."

    def handle(self, *args, **options):
        count = Lot.objects.expire_past_slots()
        noun = "lot passé" if count == 1 else "lots passés"
        self.stdout.write(f"{count} {noun} en Non collecté.")
