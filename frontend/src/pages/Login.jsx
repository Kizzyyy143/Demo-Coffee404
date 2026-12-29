import React, { useState } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { Coffee, Lock, User, AlertCircle, Eye, EyeOff, ArrowRight, Users, ShieldCheck, Shield } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import DevelopmentDemoAccounts from '../components/DevelopmentDemoAccounts';
import SocialAuthButtons from '../components/SocialAuthButtons';

const Login = () => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const { login, socialLogin, loading } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();

  const destinationFor = (account) => {
    if (account.must_change_password) return '/change-password';
    if (account.role === 'SUPER_ADMIN') return '/superadmin/dashboard';
    if (account.role === 'ADMIN') return '/admin/dashboard';
    if (account.role === 'STAFF') {
      const permissionRoutes = { manage_orders: '/staff/orders', manage_products: '/staff/products', manage_inventory: '/staff/inventory', manage_customers: '/staff/customers', view_reports: '/staff/reports' };
      return (account.permissions || []).map((permission) => permissionRoutes[permission]).find(Boolean) || '/staff/dashboard';
    }
    return '/menu';
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (loading) return;
    setError('');
    const result = await login(username.trim(), password);
    if (!result.success) { setError(typeof result.error === 'string' ? t(result.error) : t('We could not sign you in. Check your details and try again.')); return; }
    const requestedPath = location.state?.from?.pathname;
    const destination = result.user.must_change_password ? '/change-password'
      : result.user.role === 'SUPER_ADMIN' ? requestedPath?.startsWith('/superadmin') ? requestedPath : '/superadmin/dashboard'
        : result.user.role === 'ADMIN' ? requestedPath?.startsWith('/admin') ? requestedPath : '/admin/dashboard'
          : result.user.role === 'STAFF' && requestedPath?.startsWith('/staff') ? requestedPath : destinationFor(result.user);
    navigate(destination, { replace: true });
  };

  const handleSocialIdentity = async (provider, idToken) => {
    if (loading) return;
    setError('');
    const result = await socialLogin(provider, idToken);
    if (!result.success) { setError(typeof result.error === 'string' ? t(result.error) : t('Social sign-in failed. Please try again.')); return; }
    navigate(destinationFor(result.user), { replace: true });
  };

  return (
    <main className="auth-page login-page">
      <section className="auth-card login-card" aria-labelledby="login-title">
        <Link to="/" className="auth-brand" aria-label={t('Coffee-404 home')}><span className="auth-icon-wrap"><Coffee size={25} aria-hidden="true" /></span><span>Coffee-404</span></Link>
        <div className="auth-header"><p className="auth-eyebrow">{t('WELCOME BACK')}</p><h1 id="login-title">{t('Sign in to your account')}</h1><p>{t('Order your favorites and manage your Coffee-404 account.')}</p></div>
        {error && <div className="auth-error-banner" role="alert"><AlertCircle size={18} aria-hidden="true" /><span>{error}</span></div>}
        <form onSubmit={handleSubmit} className="auth-form">
          <div className="form-group"><label htmlFor="login-username">{t('Username')}</label><div className="input-with-icon"><User size={18} className="input-icon" aria-hidden="true" /><input id="login-username" type="text" autoComplete="username" required autoFocus placeholder={t('Enter your username')} value={username} onChange={(event) => setUsername(event.target.value)} /></div></div>
          <div className="form-group"><label htmlFor="login-password">{t('Password')}</label><div className="input-with-icon"><Lock size={18} className="input-icon" aria-hidden="true" /><input id="login-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required placeholder={t('Enter your password')} value={password} onChange={(event) => setPassword(event.target.value)} /><button type="button" className="password-toggle" onClick={() => setShowPassword((visible) => !visible)} aria-label={t(showPassword ? 'Hide password' : 'Show password')}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div></div>
          <div className="auth-inline-link"><Link to="/forgot-password">{t('Forgot your password?')}</Link></div>
          <button type="submit" disabled={loading} className="btn-auth-submit"><span>{loading ? t('Signing in…') : t('Sign in')}</span>{!loading && <ArrowRight size={18} aria-hidden="true" />}</button>
        </form>
        <DevelopmentDemoAccounts />
        <div className="social-auth-divider"><span>{t('or continue with')}</span></div>
        <SocialAuthButtons onIdentityToken={handleSocialIdentity} onError={(message) => setError(t(message))} disabled={loading} />
        <div className="auth-footer-links"><span>{t('New to Coffee-404?')}</span><Link to="/register" className="auth-switch-link">{t('Create an account')}</Link></div>
        <nav className="login-portal-navigation" aria-label={t('CoffeeWeb portals')}><p className="login-portal-heading">{t('Choose your portal')}</p><div className="login-portal-grid">
          <Link to="/staff" className="login-portal-card"><span className="login-portal-icon"><Users size={20} aria-hidden="true" /></span><span className="login-portal-copy"><strong>{t('Staff Portal')}</strong><small>{t('Staff workspace')}</small></span><ArrowRight className="login-portal-arrow" size={17} aria-hidden="true" /></Link>
          <Link to="/admin" className="login-portal-card"><span className="login-portal-icon"><ShieldCheck size={20} aria-hidden="true" /></span><span className="login-portal-copy"><strong>{t('Admin Portal')}</strong><small>{t('Admin sign in')}</small></span><ArrowRight className="login-portal-arrow" size={17} aria-hidden="true" /></Link>
          <Link to="/superadmin" className="login-portal-card"><span className="login-portal-icon"><Shield size={20} aria-hidden="true" /></span><span className="login-portal-copy"><strong>{t('Super Admin Portal')}</strong><small>{t('System management')}</small></span><ArrowRight className="login-portal-arrow" size={17} aria-hidden="true" /></Link>
        </div></nav>
      </section>
    </main>
  );
};

export default Login;
