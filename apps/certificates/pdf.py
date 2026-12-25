"""Rendu PDF d'une attestation de don émise (arbitrage D-06 : ReportLab).

ReportLab est écrit en Python et ne demande aucune bibliothèque système : l'image
Docker reste légère. Le texte du PDF est sélectionnable. Le PDF est construit
uniquement à partir des valeurs figées de l'attestation (RG-08).
"""

from datetime import date
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.utils import formats, timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .templatetags.dates_fr import date_longue

GREEN = colors.HexColor("#1b5e35")


def _num(value, decimals) -> str:
    return formats.number_format(Decimal(value), decimal_pos=decimals, use_l10n=True, force_grouping=True)


def _lots(count: int) -> str:
    """« 1 lot », « 2 lots » (B-03 : pas de « lot(s) » dans un document officiel)."""
    return f"{count} lot" if count == 1 else f"{count} lots"


def _date(value) -> str:
    return date_longue(value)


def render_certificate(certificate) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Attestation de don, {certificate.merchant.name}",
        author="Le Panier Solidaire 91",
        lang="fr-FR",
    )
    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    body.fontSize = 11
    body.leading = 15
    small = styles["BodyText"].clone("small", fontSize=9, leading=12, textColor=colors.HexColor("#5c534a"))
    title = styles["Title"].clone("title", textColor=GREEN, alignment=0)
    merchant = certificate.merchant
    issued = timezone.localtime(certificate.issued_at)

    story = [
        Paragraph("Le Panier Solidaire 91", styles["Heading3"]),
        Paragraph("Attestation de don", title),
        Spacer(1, 4 * mm),
        Paragraph(
            f"La coordination du Panier Solidaire 91 atteste que <b>{merchant.name}</b> "
            f"({merchant.address}, {merchant.commune}) a effectué des dons alimentaires au bénéfice "
            f"d'associations d'aide alimentaire de {settings.NETWORK_TERRITORY}, "
            f"du <b>{_date(certificate.period_start)}</b> "
            f"au <b>{_date(certificate.period_end)}</b>.",
            body,
        ),
        Spacer(1, 6 * mm),
    ]
    totals = Table(
        [
            ["Lots collectés", "Poids total", "Valeur des lots"],
            [
                str(certificate.lot_count),
                f"{_num(certificate.total_weight_kg, 1)} kg",
                f"{_num(certificate.total_value, 2)} €",
            ],
        ],
        colWidths=[56 * mm, 56 * mm, 56 * mm],
    )
    totals.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 14),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#5c534a")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story += [totals, Spacer(1, 6 * mm)]

    rows = [["Date de collecte", "Lot", "Poids (kg)", "Valeur (€)", "Remise"]]
    for line in certificate.lines:
        rows.append(
            [
                formats.date_format(date.fromisoformat(line["collected_on"]), "d/m/Y"),
                line["nature"],
                _num(line["weight_kg"], 1),
                _num(line["value"], 2),
                "confirmée" if line["handover"] else "non confirmée",
            ]
        )
    detail = Table(rows, colWidths=[32 * mm, 52 * mm, 26 * mm, 28 * mm, 30 * mm], repeatRows=1)
    detail.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efe5d8")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (2, 1), (3, -1), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#d9cdbd")),
            ]
        )
    )
    story += [Paragraph("Détail des lots", styles["Heading4"]), detail, Spacer(1, 6 * mm)]
    if certificate.lots_without_handover:
        story.append(
            Paragraph(
                f"{_lots(certificate.lots_without_handover)} sans remise confirmée : la valeur retenue "
                "est la valeur déclarée par le commerce.",
                small,
            )
        )
    story += [
        Spacer(1, 4 * mm),
        Paragraph(f"Fait à {settings.NETWORK_SIGNATURE_CITY}, le {_date(issued.date())}.", body),
        Paragraph(f"Attestation n° {certificate.pk}, émise par la coordination du Panier Solidaire 91.", small),
    ]
    doc.build(story)
    return buffer.getvalue()
