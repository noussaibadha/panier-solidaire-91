"""Audit d'accessibilité automatique (axe-core) des écrans principaux.

Prérequis : l'application lancée sur http://127.0.0.1:8000 avec les données de démonstration
(python manage.py seed_demo), Playwright pour Python et axe-core :
    pip install playwright && playwright install chromium
    npm install axe-core
Lancement :
    python scripts/audit_accessibilite.py resultat.json node_modules/axe-core/axe.min.js
La politique de sécurité du contenu est contournée dans le navigateur de test seulement,
pour injecter axe-core ; l'application n'est pas modifiée.
"""

import asyncio
import json
import sys

from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8000"
PASSWORD = "Demo-Panier-2026"  # noqa: S105 - compte de démonstration documenté
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
PAGES = {
    None: ["/connexion/", "/inscription/", "/inscription/merchant/", "/inscription/association/"],
    "ferrier@demo.fr": ["/commerce/lots/", "/commerce/declarer/etape-1/", "/mon-compte/"],
    "champtier@demo.fr": ["/association/lots/", "/association/reservations/"],
    "coordination@demo.fr": [
        "/coordination/",
        "/coordination/inscriptions/",
        "/coordination/lots/",
        "/coordination/attestations/",
    ],
}
RUN_AXE = """async (tags) => {
  const r = await axe.run(document, {runOnly: {type: 'tag', values: tags}});
  return r.violations.map(v => ({
    id: v.id, impact: v.impact, help: v.help,
    nodes: v.nodes.slice(0, 3).map(n => n.target.join(' ') + ' | ' + (n.failureSummary || '').slice(0, 160)),
  }));
}"""


async def run(output, axe_path):
    axe = open(axe_path, encoding="utf-8").read()  # noqa: SIM115
    results = {}
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for user, urls in PAGES.items():
            mobile = user != "coordination@demo.fr"
            viewport = {"width": 390, "height": 844} if mobile else {"width": 1280, "height": 800}
            context = await browser.new_context(viewport=viewport, locale="fr-FR", bypass_csp=True)
            page = await context.new_page()
            if user:
                await page.goto(BASE + "/connexion/")
                await page.fill("#id_username", user)
                await page.fill("#id_password", PASSWORD)
                await page.click("button[type=submit]")
                await page.wait_for_load_state()
            for url in urls:
                await page.goto(BASE + url)
                await page.wait_for_load_state()
                await page.add_script_tag(content=axe)
                results[url] = await page.evaluate(RUN_AXE, TAGS)
            await context.close()
        await browser.close()
    with open(output, "w", encoding="utf-8") as handle:
        json.dump(results, handle, ensure_ascii=False, indent=1)
    for url, violations in results.items():
        print(url, [(v["id"], v["impact"], len(v["nodes"])) for v in violations])


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "node_modules/axe-core/axe.min.js"))
