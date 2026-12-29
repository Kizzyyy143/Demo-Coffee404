import React, { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, Coffee, Eye, EyeOff, Lock, Shield, User } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import AccessDenied from '../../components/AccessDenied';
import DevelopmentDemoAccounts from '../../components/DevelopmentDemoAccounts';

const AdminLogin = ({ portal = 'admin' }) => {
  const isSuperAdminPortal = portal === 'superadmin';
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const { user, isAuthenticated, isAdmin, isSuperAdmin, authReady, adminLogin, superAdminLogin, loading } = useAuth();
  const roleAllowed = isSuperAdminPortal ? isSuperAdmin : isAdmin || isSuperAdmin;
  const navigate = useNavigate();
  const location = useLocation();

  if (!authReady) return <div className="loading-spinner auth-route-loading">Loading account…</div>;
  if (isAuthenticated && !roleAllowed) {
    return (
      <AccessDenied
        title={isSuperAdminPortal ? 'Super Admin access required' : 'Admin access required'}
        message={`You are signed in as ${user?.role || 'another role'}. This portal is not available to your account.`}
      />
    );
  }
  if (isAuthenticated && roleAllowed) {
    const requestedPath = location.state?.from?.pathname;
    const nextPath = user?.must_change_password
      ? '/change-password'
      : isSuperAdmin
        ? requestedPath?.startsWith('/superadmin') && requestedPath !== '/superadmin/login' ? requestedPath : '/superadmin/dashboard'
        : requestedPath?.startsWith('/admin') && requestedPath !== '/admin/login'
        ? requestedPath
        : '/admin/dashboard';
    return <Navigate to={nextPath} replace />;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (loading) return;
    setError('');
    const result = await (isSuperAdminPortal ? superAdminLogin : adminLogin)(username.trim(), password);
    if (!result.success) {
      setError(typeof result.error === 'string' ? result.error : 'Super Admin sign-in failed.');
      return;
    }
    if (result.user.must_change_password) {
      navigate('/change-password', { replace: true });
      return;
    }
    const requestedPath = location.state?.from?.pathname;
    const isSuperAdminUser = result.user.role === 'SUPER_ADMIN';
    const destination = isSuperAdminUser
      ? requestedPath?.startsWith('/superadmin') && requestedPath !== '/superadmin/login' ? requestedPath : '/superadmin/dashboard'
      : requestedPath?.startsWith('/admin') && requestedPath !== '/admin/login' ? requestedPath : '/admin/dashboard';
    navigate(destination, { replace: true });
  };

  return (
    <main className="auth-page login-page">
      <section className="auth-card login-card" aria-labelledby="admin-login-title">
        <Link to="/" className="auth-brand" aria-label="Coffee-404 home">
          <span className="auth-icon-wrap"><Coffee size={25} aria-hidden="true" /></span>
          <span>Coffee-404</span>
        </Link>

        <div className="auth-header">
          <p className="auth-eyebrow">
            <Shield size={13} aria-hidden="true" style={{ verticalAlign: 'text-bottom', marginRight: 5 }} />
            {isSuperAdminPortal ? 'SUPER ADMIN PORTAL' : 'ADMIN PORTAL'}
          </p>
          <h1 id="admin-login-title">{isSuperAdminPortal ? 'Super Admin sign in' : 'Admin sign in'}</h1>
          <p>Sign in with an authorized CoffeeWeb administrator account.</p>
        </div>

        {error && (
          <div className="auth-error-banner" role="alert">
            <AlertCircle size={18} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="auth-form">
          <div className="form-group">
            <label htmlFor="admin-login-username">Username or email</label>
            <div className="input-with-icon">
              <User size={18} className="input-icon" aria-hidden="true" />
              <input
                id="admin-login-username"
                type="text"
                autoComplete="username"
                required
                autoFocus
                placeholder={isSuperAdminPortal ? 'Enter your Super Admin username or email' : 'Enter your administrator username or email'}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="admin-login-password">Password</label>
            <div className="input-with-icon">
              <Lock size={18} className="input-icon" aria-hidden="true" />
              <input
                id="admin-login-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                required
                placeholder="Enter your password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword((visible) => !visible)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <button type="submit" disabled={loading} className="btn-auth-submit">
            <span>{loading ? 'Signing in…' : isSuperAdminPortal ? 'Sign in to Super Admin' : 'Sign in to Admin'}</span>
            {!loading && <ArrowRight size={18} aria-hidden="true" />}
          </button>
        </form>

        <DevelopmentDemoAccounts portal={isSuperAdminPortal ? 'superadmin' : 'admin'} />

        <div className="auth-footer-links">
          <span>Looking for another portal?</span>
          <Link to="/staff/login" className="auth-switch-link">Staff sign in</Link>
        </div>
        {!isSuperAdminPortal && <div className="auth-footer-links"><Link to="/superadmin" className="auth-switch-link">Super Admin portal</Link></div>}
      </section>
    </main>
  );
};

export default AdminLogin;
