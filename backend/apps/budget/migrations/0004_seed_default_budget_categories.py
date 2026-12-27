from django.db import migrations


def seed_default_categories(apps, schema_editor):
    """Give every existing budget plan at least one spendable category.

    Plans created from a project/contract value (or awarded bids) started with
    no categories, leaving field staff unable to pick one when recording an
    expense. Also approve plans auto-created by a bid award: the contract is
    signed at award, so the plan is already approved for expenditure.
    """
    BudgetPlan = apps.get_model("budget", "BudgetPlan")
    BudgetCategory = apps.get_model("budget", "BudgetCategory")
    Project = apps.get_model("projects", "Project")

    for plan in BudgetPlan.objects.all().iterator():
        if not BudgetCategory.objects.filter(plan=plan).exists():
            BudgetCategory.objects.create(
                tenant_id=plan.tenant_id,
                plan=plan,
                name="General",
                planned_amount=plan.total_amount,
            )

    awarded_project_ids = Project.objects.filter(
        contractor_tenant__isnull=False
    ).values_list("id", flat=True)
    BudgetPlan.objects.filter(
        project_id__in=awarded_project_ids,
        is_approved=False,
        approved_by__isnull=True,
    ).update(is_approved=True)


class Migration(migrations.Migration):

    dependencies = [
        ("budget", "0003_mark_collaborator_expenses_pending"),
        ("projects", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_default_categories, migrations.RunPython.noop),
    ]
