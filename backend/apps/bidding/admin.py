from django.contrib import admin

from .models import Bid, BidProposal, Contract


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ["title", "tenant", "status", "submission_deadline", "created_by"]
    list_filter = ["status", "tenant"]
    search_fields = ["title"]


@admin.register(BidProposal)
class BidProposalAdmin(admin.ModelAdmin):
    list_display = ["bid", "tenant", "proposed_price", "status", "score"]
    list_filter = ["status", "tenant"]


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ["bid", "project", "contract_value", "signed_date", "tenant"]
    list_filter = ["tenant"]
