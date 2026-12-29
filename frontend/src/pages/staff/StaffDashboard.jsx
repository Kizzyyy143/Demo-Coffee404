import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowLeft, BarChart3, Coffee, CreditCard, KeyRound, Package,
  ShieldAlert, ShoppingBag, Users,
} from 'lucide-react';
import Header from '../../components/Header';
import { useAuth } from '../../context/AuthContext';

const modules = [
  { key: 'manage_orders', title: 'Orders', description: 'Review and update open customer orders.', to: '/staff/orders', Icon: ShoppingBag },
  { key: 'manage_orders', title: 'Payments', description: 'Record payments for orders.', to: '/staff/payments', Icon: CreditCard },
  { key: 'manage_products', title: 'Products', description: 'Maintain the drinks and pastry catalog.', to: '/staff/products', Icon: Coffee },
  { key: 'manage_inventory', title: 'Inventory', description: 'Review stock and update quantities.', to: '/staff/inventory', Icon: Package },
  { key: 'manage_customers', title: 'Customers', description: 'Maintain customer records.', to: '/staff/customers', Icon: Users },
  { key: 'view_reports', title: 'Reports', description: 'Review sales reports and analytics.', to: '/staff/reports', Icon: BarChart3 },
];

const StaffDashboard = () => {
  const { user } = useAuth();
  const permissions = new Set(user?.permissions || []);
  const available = modules.filter((module) => permissions.has(module.key));

  return (
    <div className="admin-page-content">
      <Header title="Staff dashboard" />
      <div className="admin-body">
        <div className="staff-welcome-card">
          <div className="staff-welcome-head">
            <div>
              <p className="auth-eyebrow">COFFEE-404 STAFF</p>
              <h2>Welcome, {user?.full_name || user?.username}</h2>
              <p>Your workspace shows the tools assigned by your Super Admin.</p>
            </div>
            <div className="staff-account-summary">
              <span className="rbac-small-chip">{user?.role || 'STAFF'}</span>
              {user?.email && <small>{user.email}</small>}
              <small>{available.length} {available.length === 1 ? 'tool' : 'tools'} assigned</small>
            </div>
          </div>
        </div>

        {available.length > 0 ? (
          <div className="staff-module-grid">
            {available.map(({ title, description, to, Icon }) => (
              <Link className="staff-module-card" to={to} key={to}>
                <span><Icon size={22} /></span>
                <h3>{title}</h3>
                <p>{description}</p>
              </Link>
            ))}
          </div>
        ) : (
          <section className="staff-no-access-card" role="status">
            <span className="staff-no-access-icon" aria-hidden="true">
              <ShieldAlert size={23} />
            </span>
            <div className="staff-no-access-content">
              <div className="staff-no-access-heading">
                <h3>No tools are assigned yet</h3>
                <span className="staff-access-pending">Permission setup</span>
              </div>
              <p>
                Your account (<strong>{user?.username || 'staff'}</strong>) currently has the{' '}
                <strong>STAFF</strong> role with no permissions enabled. Ask your Super Admin to
                grant permissions in <strong>Admin → Staff</strong>, then refresh this page.
              </p>
              <div className="staff-no-access-actions">
                <Link className="btn-secondary" to="/">
                  <ArrowLeft size={16} aria-hidden="true" />
                  <span>Back to storefront</span>
                </Link>
                <Link className="btn-secondary" to="/change-password">
                  <KeyRound size={16} aria-hidden="true" />
                  <span>Change password</span>
                </Link>
              </div>
            </div>
          </section>
        )}
      </div>
    </div>
  );
};

export default StaffDashboard;
