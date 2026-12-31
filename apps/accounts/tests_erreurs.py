"""B-06 : les pages d'erreur sont en français et ramènent vers l'application."""

from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse

from apps.accounts.testing import make_merchant


class ErrorPagesTests(TestCase):
    def test_404_is_in_french_with_way_back(self):
        response = self.client.get("/cette-page-n-existe-pas/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page introuvable", status_code=404)
        self.assertContains(response, "Retour à l'accueil", status_code=404)

    def test_403_is_in_french_with_way_back(self):
        self.client.force_login(make_merchant().user)
        response = self.client.get(reverse("accounts:registrations"))
        self.assertContains(response, "Accès refusé", status_code=403)
        self.assertContains(response, "Retour à l'accueil", status_code=403)

    def test_500_page_renders_without_context(self):
        html = render_to_string("500.html")
        self.assertIn("Erreur du serveur", html)
        self.assertIn('lang="fr"', html)
