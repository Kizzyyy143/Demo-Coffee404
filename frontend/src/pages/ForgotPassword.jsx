import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, CheckCircle, Coffee, KeyRound, LoaderCircle, Mail } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const ForgotPassword = () => {
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [requested, setRequested] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState('');
  const { requestPasswordReset, confirmPasswordReset, loading } = useAuth();

  const handleRequest = async (event) => {
    event.preventDefault();
    setError('');
    const result = await requestPasswordReset(email.trim().toLowerCase());
    if (result.success) setRequested(true);
    else setError(typeof result.error === 'string' ? result.error : 'We could not process that request.');
  };

  const handleReset = async (event) => {
    event.preventDefault();
    setError('');
    const result = await confirmPasswordReset(email.trim().toLowerCase(), code, newPassword);
    if (result.success) setComplete(true);
    else setError(typeof result.error === 'string' ? result.error : 'The code could not be verified.');
  };

  return (
    <main className="auth-page email-flow-page">
      <section className="auth-card email-flow-card" aria-labelledby="forgot-password-title">
        <Link to="/" className="auth-brand"><span className="auth-icon-wrap"><Coffee size={25} /></span><span>Coffee-404</span></Link>
        <div className="email-flow-icon"><KeyRound size={25} /></div>
        <div className="auth-header">
          <p className="auth-eyebrow">ACCOUNT RECOVERY</p>
          <h1 id="forgot-password-title">Reset your password</h1>
          <p>{requested ? `Enter the code sent to ${email}.` : 'We’ll email a one-time code to your account.'}</p>
        </div>
        {error && <div className="auth-error-banner" role="alert">{error}</div>}
        {complete ? (
          <div className="auth-success-banner" role="status"><CheckCircle size={18} /><span>Password updated. <Link to="/login">Sign in</Link></span></div>
        ) : !requested ? (
          <form className="auth-form email-flow-form" onSubmit={handleRequest}>
            <div className="form-group"><label htmlFor="reset-email">Email address</label><div className="input-with-icon"><Mail size={18} className="input-icon" /><input id="reset-email" type="email" autoComplete="email" required maxLength={254} value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></div></div>
            <button type="submit" disabled={loading} className="btn-auth-submit"><span>{loading ? 'Sending code…' : 'Send reset code'}</span>{loading ? <LoaderCircle size={18} className="social-auth-spinner" /> : <Mail size={18} />}</button>
          </form>
        ) : (
          <form className="auth-form email-flow-form" onSubmit={handleReset}>
            <div className="form-group"><label htmlFor="reset-code">Six-digit code</label><input id="reset-code" className="otp-input" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))} /></div>
            <div className="form-group"><label htmlFor="new-password">New password</label><input id="new-password" type="password" autoComplete="new-password" required minLength={12} maxLength={72} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} placeholder="At least 12 characters" /></div>
            <button type="submit" disabled={loading || code.length !== 6} className="btn-auth-submit"><span>{loading ? 'Updating password…' : 'Update password'}</span>{loading ? <LoaderCircle size={18} className="social-auth-spinner" /> : <CheckCircle size={18} />}</button>
          </form>
        )}
        <div className="auth-footer-links"><Link to="/login"><ArrowLeft size={15} /> Back to sign in</Link></div>
      </section>
    </main>
  );
};

export default ForgotPassword;
