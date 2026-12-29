import React, { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, Coffee, Eye, EyeOff, Lock, User, UserCheck } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import AccessDenied from '../../components/AccessDenied';
import DevelopmentDemoAccounts from '../../components/DevelopmentDemoAccounts';

const StaffLogin = () => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const { user, isAuthenticated, isStaff, authReady, staffLogin, loading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  if (!authReady) return <div className="loading-spinner auth-route-loading">Loading account…</div>;
  if (isAuthenticated && !isStaff) {
    return (
      <AccessDenied
        title="Staff access required"
        message={`You are signed in as ${user?.role || 'another role'}. This sign-in portal is restricted to STAFF accounts.`}
      />
    );
  }
  if (isAuthenticated && isStaff) {
    const requestedPath = location.state?.from?.pathname;
    const nextPath = user?.must_change_password
      ? '/change-password'
      : requestedPath?.startsWith('/staff') && requestedPath !== '/staff/login'
        ? requestedPath
        : '/staff/dashboard';
    return <Navigate to={nextPath} replace />;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (loading) return;
    setError('');
    const result = await staffLogin(username.trim(), password);
    if (!result.success) {
      setError(typeof result.error === 'string' ? result.error : 'Staff sign-in failed.');
      return;
    }
    if (result.user.must_change_password) {
      navigate('/change-password', { replace: true });
      return;
    }
    const requestedPath = location.state?.from?.pathname;
    const destination = requestedPath?.startsWith('/staff') && requestedPath !== '/staff/login'
      ? requestedPath
      : '/staff/dashboard';
    navigate(destination, { replace: true });
  };

  return (
    <main className="auth-page login-page">
      <section className="auth-card login-card" aria-labelledby="staff-login-title">
        <Link to="/" className="auth-brand" aria-label="Coffee-404 home">
          <span className="auth-icon-wrap"><Coffee size={25} aria-hidden="true" /></span>
          <span>Coffee-404</span>
        </Link>

        <div className="auth-header">
          <p className="auth-eyebrow">
            <UserCheck size={13} aria-hidden="true" style={{ verticalAlign: 'text-bottom', marginRight: 5 }} />
            STAFF WORKSPACE
          </p>
          <h1 id="staff-login-title">Staff sign in</h1>
          <p>Sign in with your assigned staff account to access your tools.</p>
        </div>

        {error && (
          <div className="auth-error-banner" role="alert">
            <AlertCircle size={18} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="auth-form">
          <div className="form-group">
            <label htmlFor="staff-login-username">Username or email</label>
            <div className="input-with-icon">
              <User size={18} className="input-icon" aria-hidden="true" />
              <input
                id="staff-login-username"
                type="text"
                autoComplete="username"
                required
                autoFocus
                placeholder="Enter your staff username or email"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="staff-login-password">Password</label>
            <div className="input-with-icon">
              <Lock size={18} className="input-icon" aria-hidden="true" />
              <input
                id="staff-login-password"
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
            <span>{loading ? 'Signing in…' : 'Sign in to Staff'}</span>
            {!loading && <ArrowRight size={18} aria-hidden="true" />}
          </button>
        </form>

        <DevelopmentDemoAccounts portal="staff" />

        <div className="auth-footer-links">
          <span>Are you a customer?</span>
          <Link to="/login" className="auth-switch-link">Customer sign in</Link>
        </div>
      </section>
    </main>
  );
};

export default StaffLogin;
