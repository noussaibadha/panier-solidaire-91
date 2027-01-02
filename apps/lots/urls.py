from django.urls import path

from . import views_association, views_coordination, views_merchant

app_name = "lots"

urlpatterns = [
    # Commerce
    path("commerce/lots/", views_merchant.my_lots, name="my_lots"),
    path("commerce/lots/<int:pk>/", views_merchant.merchant_lot_detail, name="merchant_detail"),
    path("commerce/declarer/etape-<int:step>/", views_merchant.declare_step, name="declare"),
    path("commerce/declarer/abandonner/", views_merchant.declare_cancel, name="declare_cancel"),
    path("commerce/redeclarer/", views_merchant.redeclare, name="redeclare"),
    path("commerce/lots/<int:pk>/remise/", views_merchant.confirm_handover, name="handover"),
    # Association
    path("association/lots/", views_association.available_lots, name="available"),
    path("association/lots/<int:pk>/", views_association.association_lot_detail, name="association_detail"),
    path("association/lots/<int:pk>/reserver/", views_association.reserve, name="reserve"),
    path("association/lots/<int:pk>/collecter/", views_association.collect, name="collect"),
    path("association/lots/<int:pk>/annuler/", views_association.cancel, name="cancel"),
    path("association/reservations/", views_association.my_reservations, name="my_reservations"),
    # Coordination
    path("coordination/lots/", views_coordination.all_lots, name="all"),
]
