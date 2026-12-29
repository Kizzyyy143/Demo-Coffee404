import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, CheckCircle, Coffee, Eye, EyeOff, Lock, Shield } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const destinationFor = (account) => {
  if (account?.role === 'SUPER_ADMIN') return '/superadmin/dashboard';
  if (account?.role === 'ADMIN') return '/admin/dashboard';
  if (account?.role === 'STAFF') {
    const permRoute = {
      manage_orders: '/staff/orders',
      manage_products: '/staff/products',
      manage_inventory: '/staff/inventory',
      manage_customers: '/staff/customers',
      view_reports: '/staff/reports',
    };
    return (account.permissions || []).map((permission) => permRoute[permission]).find(Boolean) || '/staff/dashboard';
  }
  return '/account';
};

const validateStrongPassword = (password) => {
  if (password.length < 12 || password.length > 72) return 'Password must be 12–72 characters.';
  if (!/[a-z]/.test(password) || !/[A-Z]/.test(password) || !/\d/.test(password)) {
    return 'Password must include uppercase, lowercase, and numeric characters.';
  }
  return '';
};

const ChangePassword = () => {
  const { user, changePassword, logout, loading } = useAuth();
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPasswords, setShowPasswords] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');

    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.');
      return;
    }
    const strengthError = validateStrongPassword(newPassword);
    if (strengthError) {
      setError(strengthError);
      return;
    }

    const result = await changePassword(currentPassword, newPassword, confirmPassword);
    if (!result.success) {
      setError(typeof result.error === 'string' ? result.error : 'Could not update your password.');
      return;
    }

    setSuccess('Password updated. Redirecting to your workspace…');
    window.setTimeout(() => navigate(destinationFor(result.data?.user || user), { replace: true }), 800);
  };

  return (
    <main className="auth-page">
      <section className="auth-card email-flow-card" aria-labelledby="change-password-title">
        <Link to="/" className="auth-brand" aria-label="Coffee-404 home">
          <span className="auth-icon-wrap"><Coffee size={25} aria-hidden="true" /></span>
          <span>Coffee-404</span>
        </Link>

        <div className="auth-header">
          <p className="auth-eyebrow">
            <Shield size={14} aria-hidden="true" style={{ verticalAlign: 'text-bottom', marginRight: 4 }} />
            {user?.must_change_password ? 'PASSWORD CHANGE REQUIRED' : 'ACCOUNT SECURITY'}
          </p>
          <h1 id="change-password-title">Update your password</h1>
          <p>
            {user?.must_change_password
              ? 'You signed in with a temporary password. Set a strong personal password before continuing.'
              : 'Choose a strong password with 12–72 characters, uppercase, lowercase, and numbers.'}
          </p>
        </div>

        {error && (
          <div className="auth-error-banner" role="alert">
            <AlertCircle size={18} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}
        {success && (
          <div className="auth-success-banner" role="status">
            <CheckCircle size={18} aria-hidden="true" />
            <span>{success}</span>
          </div>
        )}

        <form className="auth-form email-flow-form" onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="current-password">Current or temporary password</label>
            <div className="input-with-icon">
              <Lock size={18} className="input-icon" aria-hidden="true" />
              <input
                id="current-password"
                type={showPasswords ? 'text' : 'password'}
                required
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
              />
              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPasswords((visible) => !visible)}
                aria-label={showPasswords ? 'Hide passwords' : 'Show passwords'}
              >
                {showPasswords ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="new-password">New password</label>
            <div className="input-with-icon">
              <Lock size={18} className="input-icon" aria-hidden="true" />
              <input
                id="new-password"
                type={showPasswords ? 'text' : 'password'}
                required
                minLength={12}
                maxLength={72}
                autoComplete="new-password"
                placeholder="Min 12 chars, upper, lower & number"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
              />
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="confirm-new-password">Confirm new password</label>
            <div className="input-with-icon">
              <Lock size={18} className="input-icon" aria-hidden="true" />
              <input
                id="confirm-new-password"
                type={showPasswords ? 'text' : 'password'}
                required
                minLength={12}
                maxLength={72}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
              />
            </div>
          </div>

          <button className="btn-auth-submit" type="submit" disabled={loading}>
            <span>{loading ? 'Updating…' : 'Save new password'}</span>
            {!loading && <CheckCircle size={18} aria-hidden="true" />}
          </button>
        </form>

        <div className="auth-footer-links">
          <button
            type="button"
            className="auth-switch-link"
            style={{ background: 'none', border: 'none', cursor: 'pointer', font: 'inherit' }}
            onClick={() => { logout(); navigate('/login', { replace: true }); }}
          >
            Sign out instead
          </button>
        </div>
      </section>
    </main>
  );
};

export default ChangePassword;
