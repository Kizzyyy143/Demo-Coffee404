import React, { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { Coffee, Lock, User, Mail, Phone, AlertCircle, CheckCircle, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import SocialAuthButtons from '../components/SocialAuthButtons';
import { useLanguage } from '../context/LanguageContext';

const formatError = (error) => {
  if (typeof error === 'string') return error;
  if (Array.isArray(error)) {
    return error.map((item) => {
      const message = item?.msg || item?.message;
      const field = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : null;
      return message ? `${field ? `${field}: ` : ''}${message}` : '';
    }).filter(Boolean).join(' ')
      || 'Please check the information you entered and try again.';
  }
  if (error && typeof error === 'object') {
    return formatError(error.detail || error.message);
  }
  return 'We could not create your account. Please try again.';
};

const Register = () => {
  const [formData, setFormData] = useState({ username: '', email: '', password: '', full_name: '', phone: '' });
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const { register, socialLogin, loading } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();

  useEffect(() => {
    if (!success) return undefined;
    const redirectTimer = window.setTimeout(() => {
      navigate(`/verify-email?email=${encodeURIComponent(formData.email.trim().toLowerCase())}`, { replace: true });
    }, 900);
    return () => window.clearTimeout(redirectTimer);
  }, [success, navigate, formData.email]);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setFormData((current) => ({ ...current, [name]: value }));
    if (error) setError('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (loading || success) return;
    setError('');

    const payload = {
      ...formData,
      username: formData.username.trim(),
      email: formData.email.trim().toLowerCase(),
      full_name: formData.full_name.trim(),
      phone: formData.phone.trim(),
    };
    if (payload.full_name.length < 2) {
      setError(t('Enter your full name using at least {count} characters.', { count: 2 }));
      return;
    }
    if (payload.password.length < 12) {
      setError(t('Use a password with at least {count} characters.', { count: 12 }));
      return;
    }

    const result = await register(payload);
    if (result.success) setSuccess(true);
    else setError(t(formatError(result.error)));
  };

  const handleSocialIdentity = async (provider, idToken) => {
    if (loading) return;
    setError('');
    const result = await socialLogin(provider, idToken);
    if (!result.success) {
      setError(t(formatError(result.error)));
      return;
    }
    const destination = result.user.role === 'SUPER_ADMIN' ? '/superadmin/dashboard' : result.user.role === 'ADMIN' ? '/admin/dashboard' : result.user.role === 'STAFF' ? '/staff/dashboard' : '/menu';
    navigate(destination, { replace: true });
  };

  return (
    <main className="auth-page register-page">
      <section className="auth-card register-card" aria-labelledby="register-title">
        <Link to="/" className="auth-brand" aria-label="Coffee-404 home">
          <span className="auth-icon-wrap"><Coffee size={25} aria-hidden="true" /></span>
          <span>Coffee-404</span>
        </Link>

        <div className="auth-header">
          <p className="auth-eyebrow">{t('JOIN COFFEE-404')}</p>
          <h1 id="register-title">{t('Create your account')}</h1>
          <p>{t('Save your details and make ordering easier.')}</p>
        </div>

        {error && <div className="auth-error-banner" role="alert"><AlertCircle size={18} aria-hidden="true" /><span>{error}</span></div>}
        {success && <div className="auth-success-banner" role="status"><CheckCircle size={18} aria-hidden="true" /><span>Account created. Taking you to sign in… <Link to="/login">Sign in now</Link></span></div>}

        <form onSubmit={handleSubmit} className="auth-form register-form">
          <div className="form-group">
            <label htmlFor="register-username">{t('Username')} *</label>
            <div className="input-with-icon"><User size={18} className="input-icon" aria-hidden="true" /><input id="register-username" type="text" name="username" autoComplete="username" required minLength={3} maxLength={50} placeholder={t('Choose a username')} value={formData.username} onChange={handleChange} disabled={success} /></div>
          </div>

          <div className="form-group">
            <label htmlFor="register-email">{t('Email address')} *</label>
            <div className="input-with-icon"><Mail size={18} className="input-icon" aria-hidden="true" /><input id="register-email" type="email" name="email" autoComplete="email" required maxLength={254} placeholder="you@example.com" value={formData.email} onChange={handleChange} disabled={success} /></div>
          </div>

          <div className="form-group">
            <label htmlFor="register-name">{t('Full name')} *</label>
            <input id="register-name" type="text" name="full_name" autoComplete="name" required minLength={2} maxLength={100} placeholder={t('Your full name')} value={formData.full_name} onChange={handleChange} disabled={success} />
          </div>

          <div className="form-group">
            <label htmlFor="register-phone">{t('Phone number')}</label>
            <div className="input-with-icon"><Phone size={18} className="input-icon" aria-hidden="true" /><input id="register-phone" type="tel" name="phone" autoComplete="tel" maxLength={30} placeholder="012 345 678" value={formData.phone} onChange={handleChange} disabled={success} /></div>
          </div>

          <div className="form-group register-password-group">
            <label htmlFor="register-password">{t('Password')} *</label>
            <div className="input-with-icon">
              <Lock size={18} className="input-icon" aria-hidden="true" />
              <input id="register-password" type={showPassword ? 'text' : 'password'} name="password" autoComplete="new-password" required minLength={12} maxLength={72} placeholder={t('At least {count} characters', { count: 12 })} value={formData.password} onChange={handleChange} disabled={success} />
              <button type="button" className="password-toggle" onClick={() => setShowPassword((visible) => !visible)} aria-label={t(showPassword ? 'Hide password' : 'Show password')}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button>
            </div>
            <span className="register-field-hint">{t('Use at least {count} characters.', { count: 12 })}</span>
          </div>

          <button type="submit" disabled={loading || success} className="btn-auth-submit">
            <span>{loading ? 'Creating account…' : success ? 'Account created' : 'Create account'}</span>
            {!loading && !success && <CheckCircle size={18} aria-hidden="true" />}
          </button>
        </form>

        <div className="social-auth-divider"><span>{t('or continue with')}</span></div>
        <SocialAuthButtons onIdentityToken={handleSocialIdentity} onError={(message) => setError(message)} disabled={loading || success} />

        <div className="auth-footer-links"><span>{t('Already have an account?')}</span><Link to="/login" className="auth-switch-link">{t('Sign in')}</Link></div>
      </section>
    </main>
  );
};

export default Register;
