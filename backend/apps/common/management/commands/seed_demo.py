"""
``seed_demo`` — populate a realistic, multi-tenant demo dataset.

Creates a self-contained scenario that exercises the whole product end to end:

* three tenants — a **Client**, a **Contractor** and a **Consultant** — each
  with a user per role and an active subscription;
* a rich Client portfolio (projects across the lifecycle, budgets + expenses,
  materials with low stock, workforce with idle workers) tuned to trigger every
  rule-based recommendation and to give the AI-insights layer real numbers;
* the cross-tenant collaboration path — a Client **bid** that a Contractor wins
  and which is awarded into a shared **project** supervised by the Consultant.

The command is **idempotent**: every row is created with
``update_or_create`` keyed on a natural key, so re-running it updates rather
than duplicates. Pass ``--flush`` to delete the demo tenants first.

All work runs inside ``bypass_tenant_scope()`` so the tenant-scoped default
managers see existing rows (lookups, cascade collection) while every create
still sets ``tenant`` explicitly — the sanctioned pattern for system code
(see ``apps/common/tenant_context.py``).
"""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.core.files.base import ContentFile
from django.utils import timezone

from apps.accounts.models import User
from apps.bidding.constants import BidStatus
from apps.bidding.models import Bid, BidProposal
from apps.bidding.services import award_bid, submit_proposal
from apps.budget.models import BudgetCategory, BudgetPlan, Expense
from apps.common.enums import Role, TenantType
from apps.common.tenant_context import bypass_tenant_scope
from apps.materials.models import Material, MaterialMovement, MovementType
from apps.projects.constants import MilestoneStatus, ProjectStatus, TaskStatus
from apps.projects.models import Milestone, Project, ProgressUpdate, Task
from apps.tenants.constants import PaymentProvider, PlanCode, SubscriptionStatus
from apps.tenants.models import ConsultantProfile, SubscriptionPlan, TenantSubscription, Tenant
from apps.tenants.services import ensure_plans_seeded
from apps.workforce.models import Attendance, AttendanceStatus, ProjectAssignment, Worker

# Stable slugs so --flush and re-runs target exactly the demo tenants.
DEMO_SLUGS = ["acme-developments", "buildright-contractors", "qualityfirst-consulting"]
SUPER_ADMIN_EMAIL = "admin@wcpms.local"


class Command(BaseCommand):
    help = "Seed a rich multi-tenant demo dataset (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--flush",
            action="store_true",
            help="Delete the demo tenants (and their data) before seeding.",
        )
        parser.add_argument(
            "--password",
            default="Demo1234!",
            help="Password assigned to every demo user (default: Demo1234!).",
        )

    def handle(self, *args, **options):
        self.password = options["password"]
        self.now = timezone.now()
        self.today = self.now.date()

        with bypass_tenant_scope(), transaction.atomic():
            if options["flush"]:
                self._flush()
            ensure_plans_seeded()
            self._seed_super_admin()
            self._seed_tenants()
            self._seed_users()
            self._seed_client_portfolio()
            self._seed_contractor_portfolio()
            self._seed_bidding_flow()
            self._summary()

    # ------------------------------------------------------------------ flush
    def _flush(self):
        self.stdout.write("Flushing existing demo data...")
        # Deleting a Tenant cascades to all its tenant-owned rows (FK CASCADE).
        Tenant.objects.filter(slug__in=DEMO_SLUGS).delete()
        User.objects.filter(email=SUPER_ADMIN_EMAIL).delete()

    # ------------------------------------------------------------- foundations
    def _seed_super_admin(self):
        if not User.objects.filter(email=SUPER_ADMIN_EMAIL).exists():
            User.objects.create_superuser(SUPER_ADMIN_EMAIL, self.password, full_name="Platform Admin")

    def _seed_tenants(self):
        self.client = self._tenant(
            "Acme Developments", "acme-developments", TenantType.CLIENT,
            contact_email="info@acme.demo", phone="+251-11-000-0001",
            plan_code=PlanCode.PROFESSIONAL,
        )
        self.contractor = self._tenant(
            "BuildRight Contractors", "buildright-contractors", TenantType.CONTRACTOR,
            contact_email="info@buildright.demo", phone="+251-11-000-0002",
            plan_code=PlanCode.FREE,  # 2-project quota -> demonstrates upgrade nudge
        )
        self.consultant = self._tenant(
            "QualityFirst Consulting", "qualityfirst-consulting", TenantType.CONSULTANT,
            contact_email="info@qualityfirst.demo", phone="+251-11-000-0003",
            plan_code=PlanCode.STANDARD,
        )
        ConsultantProfile.objects.update_or_create(
            tenant=self.consultant,
            defaults={
                "specialization": "Structural Engineering & Quality Assurance",
                "years_of_experience": 14,
                "license_number": "CONS-ET-2048",
                "bio": (
                    "Independent construction supervision, structural review, "
                    "quality assurance and payment-certificate verification."
                ),
                "average_rating": Decimal("4.80"),
            },
        )

    def _tenant(self, name, slug, ttype, *, plan_code, **extra):
        tenant, _ = Tenant.objects.update_or_create(
            slug=slug,
            defaults={"name": name, "tenant_type": ttype, "is_active": True, **extra},
        )
        plan = SubscriptionPlan.objects.get(code=plan_code)
        TenantSubscription.objects.update_or_create(
            tenant=tenant,
            defaults={
                "plan": plan,
                "status": SubscriptionStatus.ACTIVE,
                "provider": PaymentProvider.MANUAL,
                "started_at": self.now,
                "current_period_end": self.now + timedelta(days=30),
            },
        )
        return tenant

    def _seed_users(self):
        # (attribute, email, full name, role, tenant)
        specs = [
            # Client — Acme
            ("acme_admin", "admin@acme.demo", "Aida Bekele", Role.CLIENT_ADMIN, self.client),
            ("acme_proc", "procurement@acme.demo", "Pawlos Tadesse", Role.PROCUREMENT_MANAGER, self.client),
            ("acme_fin", "finance@acme.demo", "Feven Alemu", Role.FINANCE_CONTROLLER, self.client),
            ("acme_view", "viewer@acme.demo", "Veronica Hailu", Role.CLIENT_VIEWER, self.client),
            # Contractor — BuildRight
            ("br_admin", "admin@buildright.demo", "Bereket Girma", Role.CONTRACTOR_ADMIN, self.contractor),
            ("br_pm", "pm@buildright.demo", "Marta Solomon", Role.CONTRACTOR_PM, self.contractor),
            ("br_eng", "engineer@buildright.demo", "Samuel Negash", Role.SITE_ENGINEER, self.contractor),
            # Consultant — QualityFirst
            ("qf_lead", "lead@qualityfirst.demo", "Liya Kassa", Role.CONSULTANT, self.consultant),
        ]
        for attr, email, name, role, tenant in specs:
            setattr(self, attr, self._user(email, name, role, tenant))

    def _user(self, email, full_name, role, tenant):
        user = User.objects.filter(email=email).first()
        if user is None:
            return User.objects.create_user(
                email=email, password=self.password,
                full_name=full_name, role=role, tenant=tenant,
            )
        user.full_name, user.role, user.tenant, user.is_active = full_name, role, tenant, True
        user.set_password(self.password)
        user.save()
        return user

    # --------------------------------------------------------- client portfolio
    def _seed_client_portfolio(self):
        t = self.client

        # Materials — two are below threshold to trigger reorder recommendations.
        cement = self._material(t, "Cement (OPC 42.5)", "bag", 40, 100, "780.00")
        rebar = self._material(t, "Reinforcement bar 16mm", "ton", 2, 5, "82000.00")
        sand = self._material(t, "Washed sand", "m3", 120, 40, "650.00")
        gravel = self._material(t, "Crushed gravel", "m3", 95, 30, "720.00")
        self._material(t, "Hollow blocks", "pcs", 5400, 2000, "28.00")
        self._movement(t, cement, MovementType.STOCK_IN, 200, "Initial delivery")
        self._movement(t, cement, MovementType.STOCK_OUT, 160, "Issued to Bole Tower")

        # Competing-supplier purchase history -> supplier_preference recs.
        # Abay and Ethio Steel are cheapest *and* have repeat purchases, so they
        # win their material's card; the single-purchase suppliers are priced
        # higher and only widen the spread.
        for note, supplier, cost, qty in (
            ("PO-1001 cement", "Abay Trading", "742.00", 120),
            ("PO-1004 cement", "Abay Trading", "748.00", 100),
            ("PO-1002 cement", "Sheger Cement Depot", "805.00", 80),
            ("PO-1003 cement", "Zenith Building Supply", "835.00", 60),
        ):
            self._movement(t, cement, MovementType.STOCK_IN, qty, note,
                           supplier=supplier, unit_cost=cost)
        for note, supplier, cost, qty in (
            ("PO-2001 rebar", "Ethio Steel", "79500.00", 4),
            ("PO-2004 rebar", "Ethio Steel", "80100.00", 3),
            ("PO-2002 rebar", "Habesha Metals", "89500.00", 5),
        ):
            self._movement(t, rebar, MovementType.STOCK_IN, qty, note,
                           supplier=supplier, unit_cost=cost)

        # Projects spanning the lifecycle (one completed -> budget_reference rec).
        tower = self._project(
            t, "Bole Riverside Tower", ProjectStatus.IN_PROGRESS,
            self.today - timedelta(days=70), self.today + timedelta(days=160),
            "8500000.00", progress=42, manager=self.acme_admin, engineer=self.acme_proc,
        )
        complex_ = self._project(
            t, "Sarbet Office Complex", ProjectStatus.COMPLETED,
            self.today - timedelta(days=320), self.today - timedelta(days=25),
            "5200000.00", progress=100, manager=self.acme_admin,
        )
        villas = self._project(
            t, "Ayat Residential Villas", ProjectStatus.IN_PROGRESS,
            self.today - timedelta(days=40), self.today + timedelta(days=210),
            "6800000.00", progress=18, manager=self.acme_admin, engineer=self.acme_proc,
        )
        self._project(
            t, "CMC Warehouse", ProjectStatus.PLANNED,
            self.today + timedelta(days=15), self.today + timedelta(days=240),
            "3100000.00", progress=0, manager=self.acme_admin,
        )

        # Budgets + expenses for the active/completed projects.
        # Tower is deliberately at ~92% spend on 42% progress -> the
        # "approaching budget limit" warning (SRS §6.3 warning-on-overspend).
        self._budget(t, tower, "8500000.00", [
            ("Materials", "3500000.00", [("Cement & aggregates", "1200000.00"),
                                         ("Imported finishes — variation order", "2360000.00")]),
            ("Labour", "2500000.00", [("Site crew — March", "780000.00"),
                                      ("Overtime — formwork recovery", "2820000.00")]),
            ("Equipment", "1500000.00", [("Crane rental", "640000.00")]),
        ])
        self._budget(t, villas, "6800000.00", [
            ("Materials", "3000000.00", [("Rebar order", "410000.00")]),
            ("Labour", "2200000.00", []),
        ])
        # A finished project that came in over budget -> the critical overrun card.
        self._budget(t, complex_, "5200000.00", [
            ("Materials", "2600000.00", [("Structure & envelope", "2810000.00")]),
            ("Labour", "1800000.00", [("Crew — full duration", "1930000.00")]),
            ("Equipment", "800000.00", [("Plant hire", "640000.00")]),
        ])

        # Workforce — six workers, two left idle (workforce_balance rec).
        masons = [
            self._worker(t, "Yonas Tesfaye", "Mason", "1200.00"),
            self._worker(t, "Dawit Mekonnen", "Mason", "1200.00"),
            self._worker(t, "Henok Girma", "Carpenter", "1400.00"),
            self._worker(t, "Selam Abebe", "Electrician", "1600.00"),
        ]
        self._worker(t, "Robel Tariku", "Plumber", "1500.00")   # idle
        self._worker(t, "Naod Worku", "Steel fixer", "1700.00")  # idle
        for w in masons[:2]:
            self._assign(t, w, tower)
            self._attendance(t, w, tower)
        for w in masons[2:]:
            self._assign(t, w, villas)

        # Tasks, milestones and a progress update on the flagship project.
        self._task(t, tower, "Excavation & foundation", TaskStatus.COMPLETED, self.acme_proc, 100)
        self._task(t, tower, "Superstructure — floors 1-5", TaskStatus.IN_PROGRESS, self.acme_proc, 55)
        self._task(t, tower, "MEP rough-in", TaskStatus.PENDING, None, 0)
        self._milestone(t, tower, "Foundation sign-off", MilestoneStatus.COMPLETED,
                        self.today - timedelta(days=30))
        self._milestone(t, tower, "Topping out", MilestoneStatus.PENDING,
                        self.today + timedelta(days=90))
        self._progress(t, tower, 42, "Floors 1-3 cast; floor 4 formwork in progress.", self.acme_proc)

    # ----------------------------------------------------- contractor portfolio
    def _seed_contractor_portfolio(self):
        t = self.contractor
        # Two own projects -> hits the Free plan's 2-project quota (upgrade nudge).
        self._project(t, "BuildRight Depot Renovation", ProjectStatus.IN_PROGRESS,
                      self.today - timedelta(days=30), self.today + timedelta(days=60),
                      "1400000.00", progress=35, manager=self.br_admin, engineer=self.br_eng)
        self._project(t, "Kazanchis Fit-out", ProjectStatus.PLANNED,
                      self.today + timedelta(days=20), self.today + timedelta(days=150),
                      "900000.00", progress=0, manager=self.br_admin)
        self._worker(t, "Abel Mulugeta", "Foreman", "2000.00")
        self._worker(t, "Kalkidan Desta", "Surveyor", "1800.00")

    # --------------------------------------------------------- bidding workflow
    def _seed_bidding_flow(self):
        """Client posts a bid; contractor wins; award creates a shared project."""
        # A second bid that stays OPEN, so the contractor-side flow (browse →
        # view details → submit proposal) is demonstrable after the first is awarded.
        Bid.all_objects.get_or_create(
            tenant=self.client,
            title="Bole Commercial Complex - MEP Package",
            defaults={
                "scope_summary": "Mechanical, electrical and plumbing installation for a "
                                 "G+8 commercial complex, including generators and HVAC.",
                "evaluation_criteria": "Price 40%, schedule 30%, technical capacity 30%.",
                "estimated_budget": Decimal("2750000.00"),
                "submission_deadline": self.now + timedelta(days=21),
                "status": BidStatus.OPEN,
                "created_by": self.acme_proc,
            },
        )

        # get_or_create (not update_or_create): never reset an awarded bid's
        # status on re-run, which would otherwise re-trigger the award path.
        bid, _ = Bid.all_objects.get_or_create(
            tenant=self.client,
            title="Riverside Apartments - Phase 2 Construction",
            defaults={
                "scope_summary": "Construction of a 6-storey, 48-unit residential block "
                                 "including site works, MEP and finishing.",
                "evaluation_criteria": "Price 50%, schedule 25%, technical capacity 25%.",
                "estimated_budget": Decimal("4500000.00"),
                "submission_deadline": self.now + timedelta(days=30),
                "status": BidStatus.OPEN,
                "created_by": self.acme_proc,
            },
        )
        # Only run the (non-idempotent) submit/award path when still open.
        if bid.status == BidStatus.AWARDED:
            return

        submit_proposal(
            bid=bid, user=self.br_pm,
            data={
                "proposed_price": Decimal("4200000.00"),
                "completion_schedule": "10 months",
                "technical_narrative": "Phased construction with off-site precast stairs.",
                "team_qualifications": "G+6 experience; 3 comparable projects delivered.",
            },
        )
        proposal = BidProposal.all_objects.filter(bid=bid, tenant_id=self.contractor.id).first()
        # Demonstrate evaluation only after the tender has actually closed.
        bid.submission_deadline = self.now - timedelta(days=1)
        bid.save(update_fields=["submission_deadline", "updated_at"])
        award_bid(
            bid=bid, proposal_id=proposal.id,
            contract_value=Decimal("4200000.00"),
            consultant_tenant_id=self.consultant.id,
            signed_date=self.today,
            user=self.acme_proc,
            contract_file=ContentFile(b"Demonstration contract only - not a legal agreement.", name="demo-contract.txt"),
            project_start_date=self.today,
            project_end_date=self.today + timedelta(days=300),
        )

    # --------------------------------------------------------------- row helpers
    def _material(self, tenant, name, unit, balance, min_threshold, unit_price):
        obj, _ = Material.all_objects.update_or_create(
            tenant=tenant, name=name,
            defaults={"unit": unit, "balance": Decimal(balance),
                      "min_threshold": Decimal(min_threshold), "unit_price": Decimal(unit_price)},
        )
        return obj

    def _movement(self, tenant, material, mtype, qty, note, supplier="", unit_cost=None):
        # ``note`` and ``supplier`` are part of the lookup so repeat purchases
        # stay distinct rows — the supplier recommendation needs the history,
        # and collapsing them would make every supplier look like a one-off.
        MaterialMovement.all_objects.update_or_create(
            tenant=tenant, material=material, movement_type=mtype, note=note,
            supplier=supplier,
            defaults={"quantity": Decimal(qty),
                      "unit_cost": Decimal(unit_cost) if unit_cost else None},
        )

    def _project(self, tenant, name, status, start, end, budget_total, *,
                 progress=0, manager=None, engineer=None):
        obj, _ = Project.all_objects.update_or_create(
            tenant=tenant, name=name,
            defaults={
                "status": status, "start_date": start, "end_date": end,
                "budget_total": Decimal(budget_total), "progress_percent": Decimal(progress),
                "manager": manager, "site_engineer": engineer,
                "description": f"Demo project: {name}", "location": "Addis Ababa",
            },
        )
        return obj

    def _budget(self, tenant, project, total, categories):
        plan, _ = BudgetPlan.all_objects.update_or_create(
            tenant=tenant, project=project,
            defaults={"total_amount": Decimal(total), "currency": "ETB",
                      "alert_threshold_percent": 90, "is_approved": True},
        )
        for cat_name, planned, expenses in categories:
            category, _ = BudgetCategory.all_objects.update_or_create(
                tenant=tenant, plan=plan, name=cat_name,
                defaults={"planned_amount": Decimal(planned)},
            )
            for desc, amount in expenses:
                Expense.all_objects.update_or_create(
                    tenant=tenant, project=project, description=desc,
                    defaults={"amount": Decimal(amount), "category": category,
                              "expense_date": self.today - timedelta(days=14),
                              "recorded_by": self.acme_fin},
                )
        return plan

    def _worker(self, tenant, name, skill, rate):
        obj, _ = Worker.all_objects.update_or_create(
            tenant=tenant, full_name=name,
            defaults={"skill": skill, "daily_rate": Decimal(rate), "is_active": True},
        )
        return obj

    def _assign(self, tenant, worker, project):
        ProjectAssignment.all_objects.update_or_create(
            tenant=tenant, worker=worker, project=project,
            defaults={"assigned_date": self.today - timedelta(days=20), "is_active": True},
        )

    def _attendance(self, tenant, worker, project):
        for offset, status in ((2, AttendanceStatus.PRESENT), (1, AttendanceStatus.LATE),
                               (0, AttendanceStatus.PRESENT)):
            Attendance.all_objects.update_or_create(
                tenant=tenant, worker=worker, project=project,
                date=self.today - timedelta(days=offset),
                defaults={"status": status},
            )

    def _task(self, tenant, project, title, status, assignee, completion):
        Task.all_objects.update_or_create(
            tenant=tenant, project=project, title=title,
            defaults={"status": status, "assignee": assignee, "completion_percent": completion,
                      "planned_start": self.today - timedelta(days=20),
                      "planned_end": self.today + timedelta(days=40)},
        )

    def _milestone(self, tenant, project, title, status, due_date):
        Milestone.all_objects.update_or_create(
            tenant=tenant, project=project, title=title,
            defaults={"status": status, "due_date": due_date},
        )

    def _progress(self, tenant, project, percent, narrative, user):
        ProgressUpdate.all_objects.update_or_create(
            tenant=tenant, project=project, report_date=self.today,
            defaults={"percent_complete": Decimal(percent), "narrative": narrative,
                      "reported_by": user},
        )

    # ------------------------------------------------------------------ summary
    def _summary(self):
        tenants = Tenant.objects.filter(slug__in=DEMO_SLUGS)
        counts = {
            "tenants": tenants.count(),
            "users": User.objects.filter(tenant__in=tenants).count(),
            "projects": Project.all_objects.filter(tenant__in=tenants).count(),
            "materials": Material.all_objects.filter(tenant__in=tenants).count(),
            "workers": Worker.all_objects.filter(tenant__in=tenants).count(),
            "bids": Bid.all_objects.filter(tenant__in=tenants).count(),
        }
        self.stdout.write(self.style.SUCCESS("\nDemo data seeded successfully."))
        self.stdout.write("  " + ", ".join(f"{v} {k}" for k, v in counts.items()))
        self.stdout.write("\nLogin credentials (password: %s):" % self.password)
        for email in (SUPER_ADMIN_EMAIL, "admin@acme.demo", "procurement@acme.demo",
                      "finance@acme.demo", "admin@buildright.demo", "pm@buildright.demo",
                      "lead@qualityfirst.demo"):
            self.stdout.write(f"    {email}")
