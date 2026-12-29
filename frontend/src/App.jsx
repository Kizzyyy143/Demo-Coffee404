import React from 'react';
import { Routes, Route, Outlet, Navigate, useLocation } from 'react-router-dom';
import './App.css';


// Components
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import Cart from './components/Cart';
import Sidebar from './components/Sidebar';
import { useAuth } from './context/AuthContext';

// Customer Pages
import Home from './pages/Home';
import Menu from './pages/Menu';
import ProductDetail from './pages/ProductDetail';
import CartPage from './pages/CartPage';
import Checkout from './pages/Checkout';
import Login from './pages/Login';
import Register from './pages/Register';
import VerifyEmail from './pages/VerifyEmail';
import ForgotPassword from './pages/ForgotPassword';

// Admin Pages
import Dashboard from './pages/admin/Dashboard';
import AdminProducts from './pages/admin/Products';
import AdminCategories from './pages/admin/Categories';
import AdminOrders from './pages/admin/Orders';
import POS from './pages/admin/POS';
import AdminCustomers from './pages/admin/Customers';
import AdminEmployees from './pages/admin/Employees';
import AdminInventory from './pages/admin/Inventory';
import AdminPayments from './pages/admin/Payments';
import AdminReports from './pages/admin/Reports';
import StaffManagement from './pages/admin/StaffManagement';
import AdminManagement from './pages/admin/AdminManagement';
import AuditLogs from './pages/admin/AuditLogs';
import SystemSettings from './pages/admin/SystemSettings';
import StaffDashboard from './pages/staff/StaffDashboard';
import CustomerAccount from './pages/CustomerAccount';
import StaffInvite from './pages/StaffInvite';
import ChangePassword from './pages/ChangePassword';
import AdminLogin from './pages/admin/AdminLogin';
import StaffLogin from './pages/staff/StaffLogin';
import AccessDenied from './components/AccessDenied';

// Customer Layout with Navbar, slide-over Cart, and Footer
const CustomerLayout = () => (
  <div className="app-wrapper">
    <Navbar />
    <Cart />
    <main className="main-content">
      <Outlet />
    </main>
    <Footer />
  </div>
);

const AuthenticatedOnly = ({ children }) => {
  const { isAuthenticated, authReady } = useAuth();
  const location = useLocation();
  if (!authReady) return <div className="loading-spinner auth-route-loading">Loading account…</div>;
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location }} />;
  return children;
};

const CustomerOnly = ({ children }) => {
  const { isAuthenticated, isCustomer, isAdmin, isSuperAdmin, isStaff, user, authReady } = useAuth();
  const location = useLocation();
  if (!authReady) return <div className="loading-spinner auth-route-loading">Loading account…</div>;
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location }} />;
  if (user?.must_change_password) return <Navigate to="/change-password" replace />;
  if (!isCustomer) return <Navigate to={isSuperAdmin ? '/superadmin/dashboard' : isAdmin ? '/admin/dashboard' : isStaff ? '/staff/dashboard' : '/'} replace />;
  return children;
};

// Admin Layout with Sidebar
const WorkspaceLayout = ({ mode }) => {
  const { isAuthenticated, isAdmin, isSuperAdmin, isStaff, user, authReady } = useAuth();
  const location = useLocation();

  if (!authReady) return <div className="loading-spinner auth-route-loading">Loading account…</div>;
  if (!isAuthenticated) {
    const loginPath = mode === 'superadmin' ? '/superadmin/login' : mode === 'admin' ? '/admin/login' : '/staff/login';
    return <Navigate to={loginPath} replace state={{ from: location }} />;
  }
  if (user?.must_change_password) {
    return <Navigate to="/change-password" replace />;
  }
  if (mode === 'admin' && !(isAdmin || isSuperAdmin)) {
    return <AccessDenied title="Admin access required" message="This dashboard is restricted to Admin accounts." />;
  }
  if (mode === 'superadmin' && !isSuperAdmin) {
    return <AccessDenied title="Super Admin access required" message="This dashboard is restricted to Super Admin accounts." />;
  }
  if (mode === 'staff' && !isStaff) {
    return <AccessDenied title="Staff access required" message="This dashboard is restricted to Staff accounts." />;
  }

  const routePermissions = {
    '/staff/orders': 'manage_orders',
    '/staff/pos': 'manage_orders',
    '/staff/payments': 'manage_orders',
    '/staff/products': 'manage_products',
    '/staff/inventory': 'manage_inventory',
    '/staff/customers': 'manage_customers',
    '/staff/reports': 'view_reports',
  };
  const permission = routePermissions[location.pathname];
  if (mode === 'staff' && permission && !user?.permissions?.includes(permission)) {
    return <Navigate to="/staff/dashboard" replace />;
  }

  return (
    <div className="admin-layout-container">
      <Sidebar mode={mode} />
      <main className="admin-main-wrap">
        <Outlet />
      </main>
    </div>
  );
};

function App() {
  return (
    <Routes>
      <Route path="/admin/login" element={<AdminLogin />} />
      <Route path="/staff/login" element={<StaffLogin />} />
      <Route path="/superadmin/login" element={<AdminLogin portal="superadmin" />} />

      {/* Storefront Customer Routes */}
      <Route element={<CustomerLayout />}>
        <Route path="/" element={<Home />} />
        <Route path="/menu" element={<Menu />} />
        <Route path="/product/:id" element={<ProductDetail />} />
        <Route path="/cart" element={<CartPage />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/change-password" element={<AuthenticatedOnly><ChangePassword /></AuthenticatedOnly>} />
        <Route path="/staff/accept-invite" element={<StaffInvite />} />
        <Route path="/account" element={<CustomerOnly><CustomerAccount section="profile" /></CustomerOnly>} />
        <Route path="/my-orders" element={<CustomerOnly><CustomerAccount section="orders" /></CustomerOnly>} />
      </Route>

      {/* Admin workspace; Super Admins inherit this operational access. */}
      <Route path="/admin" element={<WorkspaceLayout mode="admin" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="products" element={<AdminProducts />} />
        <Route path="categories" element={<AdminCategories />} />
        <Route path="orders" element={<AdminOrders />} />
        <Route path="pos" element={<POS />} />
        <Route path="customers" element={<AdminCustomers />} />
        <Route path="inventory" element={<AdminInventory />} />
        <Route path="payments" element={<AdminPayments />} />
        <Route path="reports" element={<AdminReports />} />
        <Route path="staff" element={<StaffManagement />} />
      </Route>

      {/* Separate full-system Super Admin workspace. */}
      <Route path="/superadmin" element={<WorkspaceLayout mode="superadmin" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="admins" element={<AdminManagement />} />
        <Route path="staff" element={<StaffManagement />} />
        <Route path="permissions" element={<StaffManagement permissionsOnly />} />
        <Route path="products" element={<AdminProducts />} />
        <Route path="categories" element={<AdminCategories />} />
        <Route path="orders" element={<AdminOrders />} />
        <Route path="pos" element={<POS />} />
        <Route path="customers" element={<AdminCustomers />} />
        <Route path="employees" element={<AdminEmployees />} />
        <Route path="inventory" element={<AdminInventory />} />
        <Route path="payments" element={<AdminPayments />} />
        <Route path="reports" element={<AdminReports />} />
        <Route path="settings" element={<SystemSettings />} />
        <Route path="audit-logs" element={<AuditLogs />} />
      </Route>

      {/* Staff workspace; server dependencies repeat every permission check. */}
      <Route path="/staff" element={<WorkspaceLayout mode="staff" />}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<StaffDashboard />} />
        <Route path="orders" element={<AdminOrders />} />
        <Route path="pos" element={<POS />} />
        <Route path="payments" element={<AdminPayments />} />
        <Route path="products" element={<AdminProducts />} />
        <Route path="inventory" element={<AdminInventory />} />
        <Route path="customers" element={<AdminCustomers />} />
        <Route path="reports" element={<AdminReports />} />
      </Route>

      {/* Catch-all redirect */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;

