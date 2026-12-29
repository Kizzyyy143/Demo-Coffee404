import React, { useEffect, useRef, useState } from 'react';
import { LoaderCircle } from 'lucide-react';

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '';
const APPLE_CLIENT_ID = import.meta.env.VITE_APPLE_CLIENT_ID || '';
const APPLE_REDIRECT_URI = import.meta.env.VITE_APPLE_REDIRECT_URI || `${window.location.origin}/register`;

const SocialAuthButtons = ({ onIdentityToken, onError, disabled = false }) => {
  const googleCodeClientRef = useRef(null);
  const callbackRef = useRef({ onIdentityToken, onError });
  const [googleReady, setGoogleReady] = useState(false);
  const [appleReady, setAppleReady] = useState(false);

  useEffect(() => {
    callbackRef.current = { onIdentityToken, onError };
  }, [onIdentityToken, onError]);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return undefined;
    let cancelled = false;
    const initialize = () => {
      if (cancelled || !window.google?.accounts?.oauth2) return;
      googleCodeClientRef.current = window.google.accounts.oauth2.initCodeClient({
        client_id: GOOGLE_CLIENT_ID,
        scope: 'openid email profile',
        ux_mode: 'popup',
        redirect_uri: window.location.origin,
        callback: (response) => {
          if (response.code) callbackRef.current.onIdentityToken('google', response.code);
          else callbackRef.current.onError('Google sign-in did not return an authorization code.');
        },
        error_callback: (error) => {
          if (error?.type !== 'popup_closed') callbackRef.current.onError('Google sign-in could not open. Please try again.');
        },
      });
      setGoogleReady(true);
    };
    const handleScriptError = () => callbackRef.current.onError('Google sign-in could not load. Check your connection and try again.');

    if (window.google?.accounts?.id) {
      initialize();
      return () => { cancelled = true; };
    }

    let script = document.getElementById('google-identity-services');
    if (!script) {
      script = document.createElement('script');
      script.id = 'google-identity-services';
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    script.addEventListener('load', initialize);
    script.addEventListener('error', handleScriptError);
    return () => {
      cancelled = true;
      script.removeEventListener('load', initialize);
      script.removeEventListener('error', handleScriptError);
    };
  }, []);

  const handleGoogleSignIn = () => {
    if (!GOOGLE_CLIENT_ID) {
      onError('Google sign-in needs VITE_GOOGLE_CLIENT_ID configured in the frontend environment.');
      return;
    }
    if (!googleReady || !googleCodeClientRef.current) {
      onError('Google sign-in is still loading. Try again in a moment.');
      return;
    }
    try {
      googleCodeClientRef.current.requestCode();
    } catch {
      onError('Google sign-in could not start. Please try again.');
    }
  };

  useEffect(() => {
    if (!APPLE_CLIENT_ID) return undefined;
    let cancelled = false;
    const initialize = () => {
      if (cancelled || !window.AppleID?.auth) return;
      window.AppleID.auth.init({
        clientId: APPLE_CLIENT_ID,
        scope: 'name email',
        redirectURI: APPLE_REDIRECT_URI,
        usePopup: true,
      });
      setAppleReady(true);
    };
    const handleScriptError = () => callbackRef.current.onError('Apple sign-in could not load. Check your connection and try again.');
    if (window.AppleID?.auth) {
      initialize();
      return () => { cancelled = true; };
    }
    let script = document.getElementById('apple-sign-in-js');
    if (!script) {
      script = document.createElement('script');
      script.id = 'apple-sign-in-js';
      script.src = 'https://appleid.cdn-apple.com/appleauth/static/jsapi/appleid/1/en_US/appleid.auth.js';
      script.async = true;
      document.head.appendChild(script);
    }
    script.addEventListener('load', initialize);
    script.addEventListener('error', handleScriptError);
    return () => {
      cancelled = true;
      script.removeEventListener('load', initialize);
      script.removeEventListener('error', handleScriptError);
    };
  }, []);

  const handleAppleSignIn = async () => {
    if (!APPLE_CLIENT_ID) {
      onError('Apple sign-in needs VITE_APPLE_CLIENT_ID configured in the frontend environment.');
      return;
    }
    if (!appleReady || !window.AppleID?.auth) {
      onError('Apple sign-in is still loading. Try again in a moment.');
      return;
    }
    try {
      const response = await window.AppleID.auth.signIn();
      const identityToken = response?.authorization?.id_token;
      if (!identityToken) throw new Error('Apple did not return an identity token.');
      onIdentityToken('apple', identityToken);
    } catch (error) {
      if (error?.error === 'popup_closed_by_user') return;
      onError(error?.message || 'Apple sign-in did not complete. Please try again.');
    }
  };

  return (
    <div className="social-auth-buttons">
      <button type="button" className="social-auth-button google-auth-button" disabled={disabled} onClick={handleGoogleSignIn} aria-busy={disabled}>
          {disabled ? <><LoaderCircle size={18} className="social-auth-spinner" /> Signing in…</> : <><svg viewBox="0 0 48 48" aria-hidden="true"><path fill="#4285F4" d="M43.6 24.5c0-1.4-.1-2.8-.4-4.1H24v7.8h11a9.4 9.4 0 0 1-4.1 6.2v5.1h6.7c3.9-3.6 6-8.8 6-15Z"/><path fill="#34A853" d="M24 44c5.5 0 10.1-1.8 13.5-4.8l-6.7-5.1c-1.9 1.3-4.1 2-6.8 2-5.2 0-9.6-3.5-11.2-8.2H5.9v5.2A20 20 0 0 0 24 44Z"/><path fill="#FBBC05" d="M12.8 27.9a12 12 0 0 1 0-7.8v-5.2H5.9a20 20 0 0 0 0 18.2l6.9-5.2Z"/><path fill="#EA4335" d="M24 12c3 0 5.7 1 7.8 3.1l5.9-5.9C34.1 6 29.5 4 24 4A20 20 0 0 0 5.9 14.9l6.9 5.2C14.4 15.5 18.8 12 24 12Z"/></svg>Continue with Google</>}
      </button>
      <button type="button" className="social-auth-button apple-auth-button" disabled={disabled} onClick={handleAppleSignIn}>
        {disabled ? <><LoaderCircle size={18} className="social-auth-spinner" /> Signing in…</> : <><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M16.7 12.8c0-2.1 1.7-3.1 1.8-3.2a4 4 0 0 0-3.1-1.7c-1.3-.1-2.5.8-3.1.8-.7 0-1.7-.8-2.8-.7a4.2 4.2 0 0 0-3.5 2.2c-1.5 2.6-.4 6.5 1.1 8.6.7 1 1.5 2.1 2.6 2.1 1 0 1.4-.7 2.7-.7 1.2 0 1.6.7 2.7.7 1.1 0 1.8-1 2.5-2 .8-1.1 1.1-2.2 1.1-2.3-.1 0-2-.8-2-3.8ZM14.7 6.6a3.8 3.8 0 0 0 .9-2.7 3.8 3.8 0 0 0-2.5 1.3 3.5 3.5 0 0 0-.9 2.6 3.2 3.2 0 0 0 2.5-1.2Z"/></svg>Continue with Apple</>}
      </button>
    </div>
  );
};

export default SocialAuthButtons;
