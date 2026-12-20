"""Fichiers de la PWA servis à la racine du site (manifeste, service worker, page hors ligne)."""

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import cache_control


@cache_control(max_age=86400)
def manifest(request):
    data = {
        "name": "Le Panier Solidaire 91",
        "short_name": "Panier 91",
        "description": f"Dons alimentaires entre commerces et associations de {settings.NETWORK_TERRITORY}",
        "lang": "fr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#f6efe6",
        "theme_color": "#1b5e35",
        "icons": [
            {"src": static("icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("icons/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json", json_dumps_params={"ensure_ascii": False})


@cache_control(no_cache=True)
def service_worker(request):
    context = {"css": static("css/app.css"), "icon": static("icons/icon-192.png")}
    return render(request, "pwa/sw.js", context, content_type="application/javascript")


def offline(request):
    return render(request, "pwa/offline.html")
