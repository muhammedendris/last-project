import { ROLES } from "../../utils/roles.js";

// Sidebar items. Each role below gets its own menu, built from what the
// backend actually lets that role work with (see apps/common/enums.py and the
// role_permissions maps on the viewsets):
//
// * Workforce / Materials are the Contractor tenant's own records
//   (TenantScopedModelViewSet) — other tenants would only see empty lists.
// * Billing (subscribe / Chapa checkout) and managing team members are
//   tenant-administrator actions (IsTenantAdmin) — hidden from regular
//   members, e.g. a Site Engineer never sees Billing.
// * Bidding: Client Admin & Procurement Manager run/evaluate tenders,
//   Contractor Admin & Contractor PM submit proposals, and the Consultant
//   sees awarded bids for projects it supervises. Field/support roles never
//   tender.
// * The Consultants directory is a Client-tenant lookup (CLIENT_ROLES).
// * Consultant profile is the Consultant tenant's own editable page.
const ITEMS = {
  dashboard: { to: "/dashboard", label: "Dashboard", icon: "dashboard", group: "Workspace", end: true },
  projects: { to: "/projects", label: "Projects", icon: "building", group: "Workspace" },
  recommendations: { to: "/recommendations", label: "Recommendations", icon: "sparkles", group: "Workspace" },
  reports: { to: "/reports", label: "Reports", icon: "chart", group: "Workspace" },
  profile: { to: "/profile", label: "Profile", icon: "user", group: "Workspace" },
  consultantProfile: { to: "/consultant-profile", label: "Consultant profile", icon: "badgeCheck", group: "Workspace" },
  bidding: { to: "/bidding", label: "Bidding", icon: "document", group: "Project delivery" },
  consultants: { to: "/consultants", label: "Consultants", icon: "search", group: "Project delivery" },
  workforce: { to: "/workforce", label: "Workforce", icon: "users", group: "Project delivery" },
  materials: { to: "/materials", label: "Materials", icon: "cube", group: "Project delivery" },
  documents: { to: "/documents", label: "Documents", icon: "folder", group: "Project delivery" },
  expenses: { to: "/expenses", label: "Expenses", icon: "wallet", group: "Finance & team" },
  payments: { to: "/payments", label: "Payment certificates", icon: "badgeCheck", group: "Finance & team" },
  billing: { to: "/billing", label: "Billing", icon: "card", group: "Finance & team" },
  members: { to: "/users", label: "Team members", icon: "user", group: "Finance & team" },
};

// Shared by every member of a tenant: read/participate in the project record.
const WORKSPACE = ["dashboard", "projects", "recommendations", "reports", "profile"];

const ROLE_MENUS = {
  // --- Client tenant ------------------------------------------------------
  // Administers the organisation: full project control, tender evaluation,
  // finance views, billing and team management.
  [ROLES.CLIENT_ADMIN]: [
    ...WORKSPACE,
    "bidding", "consultants", "documents",
    "expenses", "payments", "billing", "members",
  ],
  // Runs tenders, appoints consultants — day-to-day budget/expense work
  // belongs to the Finance Controller, so those modules stay off this menu.
  [ROLES.PROCUREMENT_MANAGER]: [
    ...WORKSPACE,
    "bidding", "consultants", "documents",
  ],
  // Owns budgets and executes payments; bidding and tendering belong to the
  // Procurement Manager, so Bidding stays off this menu.
  [ROLES.FINANCE_CONTROLLER]: [
    ...WORKSPACE,
    "consultants", "documents",
    "expenses", "payments",
  ],
  // Read-only stakeholder: may browse shared project information.
  [ROLES.CLIENT_VIEWER]: [
    ...WORKSPACE,
    "consultants", "documents",
    "expenses", "payments",
  ],

  // --- Contractor tenant --------------------------------------------------
  // Administers the contractor workspace: proposals, delivery, finance views,
  // billing and team management.
  [ROLES.CONTRACTOR_ADMIN]: [
    ...WORKSPACE,
    "bidding", "workforce", "materials", "documents",
    "expenses", "payments", "billing", "members",
  ],
  // Day-to-day delivery and bidding; no admin-only pages.
  [ROLES.CONTRACTOR_PM]: [
    ...WORKSPACE,
    "bidding", "workforce", "materials", "documents",
    "expenses", "payments",
  ],
  // Field role: attendance, site material movements, expenses and payment
  // certificates. Never tenders, never sees Billing or Team members.
  [ROLES.SITE_ENGINEER]: [
    ...WORKSPACE,
    "workforce", "materials", "documents",
    "expenses", "payments",
  ],

  // --- Consultant tenant (single role, also the tenant administrator) -----
  [ROLES.CONSULTANT]: [
    ...WORKSPACE,
    "consultantProfile", "bidding", "documents",
    "expenses", "payments", "billing", "members",
  ],
};

export function getNavigation(user) {
  if (user?.role === ROLES.SUPER_ADMIN) {
    return [
      { to: "/platform", label: "Platform overview", icon: "dashboard", group: "Administration", end: true },
      { to: "/platform/users", label: "User administration", icon: "users", group: "Administration" },
      { to: "/platform/plans", label: "Subscription tiers", icon: "card", group: "Administration" },
      { to: "/platform/subscriptions", label: "Subscriptions", icon: "wallet", group: "Administration" },
      { to: "/platform/audit", label: "Audit log", icon: "document", group: "Administration" },
      { to: "/platform/system", label: "System status", icon: "chart", group: "Administration" },
    ];
  }
  const keys = ROLE_MENUS[user?.role] || WORKSPACE;
  return keys.map((key) => ITEMS[key]).filter(Boolean);
}
