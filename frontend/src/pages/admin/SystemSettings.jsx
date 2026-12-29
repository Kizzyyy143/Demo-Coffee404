import React, { useEffect, useState } from 'react';
import { KeyRound, ShieldCheck, MailCheck } from 'lucide-react';
import Header from '../../components/Header';
import { adminAPI } from '../../services/api';

const SystemSettings = () => {
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => { adminAPI.getSettings().then(setSettings).catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load system settings.')); }, []);
  return (
    <div className="admin-page-content"><Header title="System settings" /><div className="admin-body">
      {error && <p className="auth-error-banner" role="alert">{error}</p>}
      <div className="staff-welcome-card"><p className="auth-eyebrow">SECURITY</p><h2>Authentication configuration</h2><p>Credentials are read by FastAPI from backend environment variables. The settings endpoint returns status only; it never returns a secret value.</p><p>Environment: <strong>{settings?.app_environment || 'Loading…'}</strong></p></div>
      <div className="staff-module-grid">
        <article className="staff-module-card"><span><KeyRound size={22} /></span><h3>JWT sessions</h3><p>Access tokens use the app JWT and the user’s current database role.</p></article>
        <article className="staff-module-card"><span><MailCheck size={22} /></span><h3>Gmail SMTP</h3><p>Status: <strong>{settings ? settings.email_delivery_enabled ? 'Configured' : 'Not configured' : 'Loading…'}</strong>. Keep SMTP credentials in backend/.env.</p></article>
        <article className="staff-module-card"><span><ShieldCheck size={22} /></span><h3>Google OAuth</h3><p>Status: <strong>{settings ? settings.google_oauth_enabled ? 'Configured' : 'Not configured' : 'Loading…'}</strong>. The client secret stays on the backend.</p></article>
      </div>
      {settings && <section className="rbac-permission-reference"><h2>Roles and staff permissions</h2><p>Roles: {settings.role_names.join(' · ')}</p><div className="rbac-permission-chips">{settings.staff_permissions.map((key) => <span key={key}><strong>{key.replaceAll('_', ' ')}</strong></span>)}</div></section>}
    </div></div>
  );
};

export default SystemSettings;
