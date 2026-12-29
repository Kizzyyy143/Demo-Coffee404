import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Coffee, Lock, CheckCircle, AlertCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const StaffInvite = () => {
  const [params] = useSearchParams();
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [complete, setComplete] = useState(false);
  const { acceptStaffInvite, loading } = useAuth();
  const navigate = useNavigate();

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    if (password !== confirmPassword) {
      setError('The passwords do not match.');
      return;
    }
    const result = await acceptStaffInvite(params.get('token') || '', password);
    if (result.success) {
      setComplete(true);
      window.setTimeout(() => navigate('/login', { replace: true }), 1200);
    } else setError(typeof result.error === 'string' ? result.error : 'This invitation is invalid or expired.');
  };

  return (
    <main className="auth-page">
      <section className="auth-card email-flow-card">
        <Link to="/" className="auth-brand"><span className="auth-icon-wrap"><Coffee size={25} /></span><span>Coffee-404</span></Link>
        <div className="auth-header"><p className="auth-eyebrow">STAFF INVITATION</p><h1>Set your password</h1><p>Create a password to activate your staff account.</p></div>
        {error && <div className="auth-error-banner" role="alert"><AlertCircle size={18} />{error}</div>}
        {complete ? <div className="auth-success-banner" role="status"><CheckCircle size={18} />Staff access is ready. Opening sign in…</div> : (
          <form className="auth-form email-flow-form" onSubmit={submit}>
            <div className="form-group"><label htmlFor="invite-password">Password</label><div className="input-with-icon"><Lock size={18} className="input-icon" /><input id="invite-password" type="password" minLength={12} maxLength={72} required autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} /></div></div>
            <div className="form-group"><label htmlFor="invite-confirm-password">Confirm password</label><input id="invite-confirm-password" type="password" minLength={12} maxLength={72} required autoComplete="new-password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></div>
            <button className="btn-auth-submit" type="submit" disabled={loading || !params.get('token')}><span>{loading ? 'Activating…' : 'Activate staff account'}</span><CheckCircle size={18} /></button>
          </form>
        )}
      </section>
    </main>
  );
};

export default StaffInvite;
