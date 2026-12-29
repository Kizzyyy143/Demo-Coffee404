import React, { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard, Coffee, Layers, ShoppingBag, Users, UserCheck,
  Package, CreditCard, BarChart3, ArrowLeft, Menu, X, Shield, Settings, ScrollText, LogOut, UserCog,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';

const Sidebar = ({ mode = 'admin' }) => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const { isAdmin, isSuperAdmin, user, logout } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const base = mode === 'staff' ? '/staff' : mode === 'superadmin' ? '/superadmin' : '/admin';
  const managerItems = [
    { label: 'Overview', suffix: 'dashboard', icon: LayoutDashboard },
    { label: 'Customers', suffix: 'customers', icon: Users },
    { label: 'Staff', suffix: 'staff', icon: UserCheck },
    { label: 'Products', suffix: 'products', icon: Coffee },
    { label: 'Categories', suffix: 'categories', icon: Layers },
    { label: 'Inventory', suffix: 'inventory', icon: Package },
    { label: 'Orders', suffix: 'orders', icon: ShoppingBag },
    { label: 'Point of Sale', suffix: 'pos', icon: CreditCard },
    { label: 'Payments', suffix: 'payments', icon: CreditCard },
    { label: 'Reports', suffix: 'reports', icon: BarChart3 },
  ];
  const superAdminItems = [
    ...managerItems,
    { label: 'Admin accounts', suffix: 'admins', icon: UserCog },
    { label: 'Role permissions', suffix: 'permissions', icon: Shield },
    { label: 'System settings', suffix: 'settings', icon: Settings },
    { label: 'Audit logs', suffix: 'audit-logs', icon: ScrollText },
  ];
  const staffPermissionLinks = [
    { key: 'manage_orders', label: 'Orders', suffix: 'orders', icon: ShoppingBag },
    { key: 'manage_orders', label: 'Point of Sale', suffix: 'pos', icon: CreditCard },
    { key: 'manage_orders', label: 'Payments', suffix: 'payments', icon: CreditCard },
    { key: 'manage_products', label: 'Products', suffix: 'products', icon: Coffee },
    { key: 'manage_inventory', label: 'Inventory', suffix: 'inventory', icon: Package },
    { key: 'manage_customers', label: 'Customers', suffix: 'customers', icon: Users },
    { key: 'view_reports', label: 'Reports', suffix: 'reports', icon: BarChart3 },
  ];
  const permissions = new Set(user?.permissions || []);
  const items = isSuperAdmin
    ? superAdminItems
    : isAdmin
      ? managerItems
    : [{ label: 'Dashboard', suffix: 'dashboard', icon: LayoutDashboard }, ...staffPermissionLinks.filter((item) => permissions.has(item.key))];

  return (
    <aside className={`admin-sidebar${mobileNavOpen ? ' mobile-open' : ''}`}>
      <div className="sidebar-brand">
        <span className="sidebar-brand-mark"><Coffee size={21} aria-hidden="true" /></span>
        <div className="sidebar-brand-copy">
          <strong>Coffee-404</strong>
          <span className="badge-admin">{t(isSuperAdmin ? 'SUPER ADMIN WORKSPACE' : isAdmin ? 'ADMIN WORKSPACE' : 'STAFF WORKSPACE')}</span>
        </div>
        <button type="button" className="sidebar-mobile-toggle" onClick={() => setMobileNavOpen((open) => !open)} aria-label={mobileNavOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={mobileNavOpen}>
          {mobileNavOpen ? <X size={21} /> : <Menu size={21} />}
        </button>
      </div>

      <nav className="sidebar-nav" aria-label={`${t(isSuperAdmin ? 'Super Admin' : isAdmin ? 'Admin' : 'Staff')} ${t('navigation')}`}>
        <p className="sidebar-section-label">{t('WORKSPACE')}</p>
        {items.map(({ label, suffix, icon: Icon }) => (
          <NavLink key={suffix} to={`${base}/${suffix}`} onClick={() => setMobileNavOpen(false)} className={({ isActive }) => `sidebar-link${isActive ? ' active' : ''}`}>
            <Icon size={18} aria-hidden="true" />
            <span>{t(label)}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        <NavLink to="/" className="back-store-link" onClick={() => setMobileNavOpen(false)}>
          <ArrowLeft size={17} aria-hidden="true" />
          <span>{t('Back to storefront')}</span>
        </NavLink>
        <button type="button" className="back-store-link sidebar-logout" onClick={() => { logout(); navigate(mode === 'superadmin' ? '/superadmin/login' : mode === 'admin' ? '/admin/login' : '/staff/login', { replace: true }); }}>
          <LogOut size={17} aria-hidden="true" />
          <span>{t('Sign out')}</span>
        </button>
      </div>
    </aside>
  );
};

export default Sidebar;
