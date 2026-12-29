import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, LogOut, ShieldAlert } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const homeForRole = (role) => {
  if (role === 'SUPER_ADMIN') return { to: '/superadmin/dashboard', label: 'Go to Super Admin dashboard' };
  if (role === 'ADMIN') return { to: '/admin/dashboard', label: 'Go to Admin dashboard' };
  if (role === 'STAFF') return { to: '/staff/dashboard', label: 'Go to Staff dashboard' };
  return { to: '/', label: 'Back to storefront' };
};

const loginForRole = (role) => {
  if (role === 'SUPER_ADMIN') return '/superadmin/login';
  if (role === 'ADMIN') return '/admin/login';
  if (role === 'STAFF') return '/staff/login';
  return '/login';
};

const AccessDenied = ({
  title = 'Access denied',
  message = 'Your current account does not have permission to view this page.',
}) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const target = homeForRole(user?.role);

  const handleSignOut = () => {
    const nextLogin = loginForRole(user?.role);
    logout();
    navigate(nextLogin, { replace: true });
  };

  return (
    <main className="auth-page">
      <section className="auth-card email-flow-card" role="alert" aria-labelledby="access-denied-title">
        <div className="email-flow-icon" aria-hidden="true">
          <ShieldAlert size={28} />
        </div>
        <div className="auth-header">
          <p className="auth-eyebrow">403 · UNAUTHORIZED</p>
          <h1 id="access-denied-title">{title}</h1>
          <p>{message}</p>
        </div>
        <div className="auth-form email-flow-form">
          <Link className="btn-auth-submit" to={target.to}>
            <ArrowLeft size={18} aria-hidden="true" />
            <span>{target.label}</span>
          </Link>
          <button type="button" className="btn-secondary" onClick={handleSignOut}>
            <LogOut size={16} aria-hidden="true" />
            <span>Sign out and switch account</span>
          </button>
        </div>
      </section>
    </main>
  );
};

export default AccessDenied;
