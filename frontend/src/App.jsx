import { Routes, Route } from "react-router-dom";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import AppLayout from "./components/layout/AppLayout.jsx";
import Landing from "./pages/Landing.jsx";
import Login from "./pages/Login.jsx";
import Register from "./pages/Register.jsx";
import ForgotPassword from "./pages/ForgotPassword.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Recommendations from "./pages/Recommendations.jsx";
import Projects from "./pages/Projects.jsx";
import ProjectDetail from "./pages/ProjectDetail.jsx";
import Consultants from "./pages/Consultants.jsx";
import Expenses from "./pages/Expenses.jsx";
import Bidding from "./pages/Bidding.jsx";
import Payments from "./pages/Payments.jsx";
import Workforce from "./pages/Workforce.jsx";
import Materials from "./pages/Materials.jsx";
import Documents from "./pages/Documents.jsx";
import Billing from "./pages/Billing.jsx";
import Reports from "./pages/Reports.jsx";
import Users from "./pages/Users.jsx";
import PlatformConsole from "./pages/PlatformConsole.jsx";
import NotFound from "./pages/NotFound.jsx";
import Profile from "./pages/Profile.jsx";
import ConsultantProfile from "./pages/ConsultantProfile.jsx";
import { CLIENT_ROLES, ROLES } from "./utils/roles.js";

export default function App() {
  return (
    <Routes>
      {/* Public */}
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />

      {/* Authenticated app shell */}
      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="recommendations" element={<Recommendations />} />
        <Route path="profile" element={<Profile />} />
        <Route path="consultant-profile" element={
          <ProtectedRoute roles={[ROLES.CONSULTANT]}><ConsultantProfile /></ProtectedRoute>
        } />
        <Route path="projects" element={<Projects />} />
        <Route path="projects/:id" element={<ProjectDetail />} />
        <Route path="consultants" element={
          <ProtectedRoute roles={CLIENT_ROLES}><Consultants /></ProtectedRoute>
        } />
        <Route path="expenses" element={<Expenses />} />
        <Route path="bidding" element={<Bidding />} />
        <Route path="payments" element={<Payments />} />
        <Route path="payments/:id" element={<Payments />} />
        <Route path="workforce" element={<Workforce />} />
        <Route path="materials" element={<Materials />} />
        <Route path="documents" element={<Documents />} />
        <Route path="reports" element={<Reports />} />
        <Route path="billing" element={<Billing />} />
        <Route path="users" element={<Users />} />
        {/* Platform administration — Super Admin only (the backend enforces the
            same with IsSuperAdmin on every /platform/ endpoint). */}
        <Route
          path="platform/*"
          element={
            <ProtectedRoute roles={[ROLES.SUPER_ADMIN]}>
              <PlatformConsole />
            </ProtectedRoute>
          }
        />
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
