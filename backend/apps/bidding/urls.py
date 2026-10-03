from rest_framework.routers import DefaultRouter

from .views import BidProposalViewSet, BidViewSet, ContractViewSet

router = DefaultRouter()
router.register("proposals", BidProposalViewSet, basename="bid-proposal")
router.register("contracts", ContractViewSet, basename="contract")
router.register("", BidViewSet, basename="bid")

urlpatterns = router.urls
