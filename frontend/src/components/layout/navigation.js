import { CLIENT_ROLES, ROLES } from "../../utils/roles.js";

const NAVIGATION = [
  { to: "/dashboard", label: "Dashboard", icon: "dashboard", group: "Workspace", end: true },
  { to: "/projects", label: "Projects", icon: "building", group: "Workspace" },
  { to: "/recommendations", label: "Recommendations", icon: "sparkles", group: "Workspace" },
  { to: "/reports", label: "Reports", icon: "chart", group: "Workspace" },
  { to: "/profile", label: "Profile", icon: "user", group: "Workspace" },
  { to: "/consultant-profile", label: "Consultant profile", icon: "badgeCheck", group: "Workspace", roles: [ROLES.CONSULTANT] },
  { to: "/bidding", label: "Bidding", icon: "document", group: "Project delivery" },
  { to: "/consultants", label: "Consultants", icon: "search", group: "Project delivery", roles: CLIENT_ROLES },
  { to: "/workforce", label: "Workforce", icon: "users", group: "Project delivery" },
  { to: "/materials", label: "Materials", icon: "cube", group: "Project delivery" },
  { to: "/documents", label: "Documents", icon: "folder", group: "Project delivery" },
  { to: "/expenses", label: "Expenses", icon: "wallet", group: "Finance & team" },
  { to: "/payments", label: "Payment certificates", icon: "badgeCheck", group: "Finance & team" },
  { to: "/billing", label: "Billing", icon: "card", group: "Finance & team" },
  { to: "/users", label: "Team members", icon: "user", group: "Finance & team" },
];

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
  return NAVIGATION.filter((item) => !item.roles || item.roles.includes(user?.role));
}
