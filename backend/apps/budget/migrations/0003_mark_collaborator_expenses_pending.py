from django.db import migrations


def mark_collaborator_expenses_pending(apps, schema_editor):
    """Expenses raised by a collaborating tenant keep awaiting consultant review."""
    Expense = apps.get_model("budget", "Expense")
    queryset = Expense.objects.select_related("recorded_by", "project").filter(
        status="approved",
        recorded_by__isnull=False,
        project__consultant_tenant__isnull=False,
    )
    pending_ids = [
        expense.pk
        for expense in queryset.iterator()
        if expense.recorded_by.tenant_id != expense.project.tenant_id
    ]
    if pending_ids:
        Expense.objects.filter(pk__in=pending_ids).update(status="pending")


class Migration(migrations.Migration):

    dependencies = [
        ("budget", "0002_expense_review"),
    ]

    operations = [
        migrations.RunPython(mark_collaborator_expenses_pending, migrations.RunPython.noop),
    ]
