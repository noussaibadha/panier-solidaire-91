from django.urls import path

from . import views_merchant

app_name = "lots"

urlpatterns = [
    # Commerce
    path("commerce/lots/", views_merchant.my_lots, name="my_lots"),
    path("commerce/lots/<int:pk>/", views_merchant.merchant_lot_detail, name="merchant_detail"),
    path("commerce/declarer/etape-<int:step>/", views_merchant.declare_step, name="declare"),
    path("commerce/declarer/abandonner/", views_merchant.declare_cancel, name="declare_cancel"),
    path("commerce/redeclarer/", views_merchant.redeclare, name="redeclare"),
]
