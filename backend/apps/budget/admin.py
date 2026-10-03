from django.contrib import admin

from .models import BudgetCategory, BudgetPlan, Expense


class BudgetCategoryInline(admin.TabularInline):
    model = BudgetCategory
    extra = 0


@admin.register(BudgetPlan)
class BudgetPlanAdmin(admin.ModelAdmin):
    list_display = ["project", "total_amount", "currency", "is_approved", "tenant"]
    list_filter = ["is_approved", "tenant"]
    inlines = [BudgetCategoryInline]


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ["project", "category", "amount", "expense_date", "recorded_by"]
    list_filter = ["tenant", "expense_date"]
    search_fields = ["description"]
