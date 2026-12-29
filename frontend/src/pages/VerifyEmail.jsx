import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle, Coffee, LoaderCircle, Mail } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const VerifyEmail = () => {
  const [searchParams] = useSearchParams();
  const email = searchParams.get('email') || '';
  const [code, setCode] = useState('');
  const [seconds, setSeconds] = useState(60);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const { verifyEmail, resendVerification, loading } = useAuth();

  useEffect(() => {
    if (seconds <= 0) return undefined;
    const timer = window.setInterval(() => setSeconds((value) => Math.max(0, value - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [seconds]);

  const handleVerify = async (event) => {
    event.preventDefault();
    setError('');
    const result = await verifyEmail(email, code);
    if (result.success) setSuccess(true);
    else setError(typeof result.error === 'string' ? result.error : 'That code could not be verified.');
  };

  const handleResend = async () => {
    setError('');
    const result = await resendVerification(email);
    if (result.success) setSeconds(60);
    else setError(typeof result.error === 'string' ? result.error : 'We could not resend the code.');
  };

  return (
    <main className="auth-page email-flow-page">
      <section className="auth-card email-flow-card" aria-labelledby="verify-email-title">
        <Link to="/" className="auth-brand"><span className="auth-icon-wrap"><Coffee size={25} /></span><span>Coffee-404</span></Link>
        <div className="email-flow-icon"><Mail size={25} /></div>
        <div className="auth-header">
          <p className="auth-eyebrow">EMAIL VERIFICATION</p>
          <h1 id="verify-email-title">Check your inbox</h1>
          <p>Enter the six-digit code we sent to <strong>{email || 'your email address'}</strong>.</p>
        </div>
        {error && <div className="auth-error-banner" role="alert">{error}</div>}
        {success ? (
          <div className="auth-success-banner" role="status"><CheckCircle size={18} /><span>Your email is verified. <Link to="/login">Sign in</Link></span></div>
        ) : (
          <form className="auth-form email-flow-form" onSubmit={handleVerify}>
            <div className="form-group">
              <label htmlFor="email-otp">Verification code</label>
              <input id="email-otp" className="otp-input" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, '').slice(0, 6))} aria-label="Six-digit verification code" />
            </div>
            <button type="submit" disabled={loading || code.length !== 6} className="btn-auth-submit">
              <span>{loading ? 'Verifying…' : 'Verify email'}</span>{loading ? <LoaderCircle size={18} className="social-auth-spinner" /> : <CheckCircle size={18} />}
            </button>
            <div className="otp-resend-row">
              <span>{seconds > 0 ? `Resend code in ${seconds}s` : 'Didn’t receive a code?'}</span>
              <button type="button" disabled={loading || seconds > 0} onClick={handleResend}>Resend code</button>
            </div>
          </form>
        )}
        <div className="auth-footer-links"><Link to="/register"><ArrowLeft size={15} /> Back to create account</Link></div>
      </section>
    </main>
  );
};

export default VerifyEmail;
