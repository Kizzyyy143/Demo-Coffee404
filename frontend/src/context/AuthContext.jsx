import React, { createContext, useContext, useState, useEffect } from 'react';
import { authAPI } from '../services/api';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(() => {
    try {
      const savedUser = localStorage.getItem('user');
      const parsedUser = savedUser ? JSON.parse(savedUser) : null;
      return parsedUser && typeof parsedUser === 'object' ? parsedUser : null;
    } catch {
      localStorage.removeItem('user');
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem('token'));
  const [loading, setLoading] = useState(false);
  const [authReady, setAuthReady] = useState(() => !localStorage.getItem('token'));

  useEffect(() => {
    const synchronizeToken = (event) => {
      if (typeof event.detail === 'string') setToken(event.detail);
    };
    window.addEventListener('coffeeweb:token-updated', synchronizeToken);
    return () => window.removeEventListener('coffeeweb:token-updated', synchronizeToken);
  }, []);

  useEffect(() => {
    if (!token) {
      setAuthReady(true);
      return undefined;
    }
    let cancelled = false;
    setAuthReady(false);
    authAPI.getMe().then((freshUser) => {
      if (cancelled) return;
      const userData = {
        id: freshUser.id,
        username: freshUser.username,
        role: freshUser.role,
        email: freshUser.email,
        full_name: freshUser.full_name,
        phone: freshUser.phone,
        profile_picture_url: freshUser.profile_picture_url,
        email_verified: freshUser.email_verified,
        is_active: freshUser.is_active,
        permissions: freshUser.permissions || [],
        must_change_password: !!freshUser.must_change_password,
      };
      localStorage.setItem('user', JSON.stringify(userData));
      setUser(userData);
    }).catch(() => {
      if (cancelled) return;
      localStorage.removeItem('token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user');
      setToken(null);
      setUser(null);
    }).finally(() => { if (!cancelled) setAuthReady(true); });
    return () => { cancelled = true; };
  }, [token]);

  const performPasswordLogin = async (loginFn, username, password) => {
    setLoading(true);
    try {
      const data = await loginFn(username, password);
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);
      const userData = {
        id: data.user_id,
        username: data.username,
        role: data.role,
        email: data.email,
        full_name: data.full_name,
        phone: data.phone,
        profile_picture_url: data.profile_picture_url,
        email_verified: data.email_verified,
        is_active: data.is_active,
        permissions: data.permissions || [],
        must_change_password: !!data.must_change_password,
      };
      localStorage.setItem('user', JSON.stringify(userData));
      setToken(data.access_token);
      setUser(userData);
      return { success: true, user: userData };
    } catch (err) {
      const errorMsg = err.response?.data?.detail || 'Login failed';
      return { success: false, error: errorMsg };
    } finally {
      setLoading(false);
    }
  };

  const login = (username, password) => performPasswordLogin(authAPI.login, username, password);
  const adminLogin = (username, password) => performPasswordLogin(authAPI.adminLogin, username, password);
  const superAdminLogin = (username, password) => performPasswordLogin(authAPI.superAdminLogin, username, password);
  const staffLogin = (username, password) => performPasswordLogin(authAPI.staffLogin, username, password);

  const register = async (userData) => {
    setLoading(true);
    try {
      await authAPI.register(userData);
      return { success: true };
    } catch (err) {
      const errorMsg = err.response?.data?.detail || 'Registration failed';
      return { success: false, error: errorMsg };
    } finally {
      setLoading(false);
    }
  };

  const runEmailAction = async (action) => {
    setLoading(true);
    try {
      return { success: true, data: await action() };
    } catch (err) {
      return { success: false, error: err.response?.data?.detail || 'We could not complete that request. Please try again.' };
    } finally {
      setLoading(false);
    }
  };

  const verifyEmail = (email, code) => runEmailAction(() => authAPI.verifyEmail(email, code));
  const resendVerification = (email) => runEmailAction(() => authAPI.resendVerification(email));
  const requestPasswordReset = (email) => runEmailAction(() => authAPI.requestPasswordReset(email));
  const confirmPasswordReset = (email, code, newPassword) => (
    runEmailAction(() => authAPI.confirmPasswordReset(email, code, newPassword))
  );
  const acceptStaffInvite = (inviteToken, password) => (
    runEmailAction(() => authAPI.acceptStaffInvite(inviteToken, password))
  );
  const updateProfile = (profile) => runEmailAction(async () => {
    const freshUser = await authAPI.updateProfile(profile);
    const updatedUser = { ...user, ...freshUser, permissions: freshUser.permissions || user?.permissions || [] };
    localStorage.setItem('user', JSON.stringify(updatedUser));
    setUser(updatedUser);
    return updatedUser;
  });

  const changePassword = (currentPassword, newPassword, confirmPassword) => runEmailAction(async () => {
    const data = await authAPI.changePassword(currentPassword, newPassword, confirmPassword);
    const updatedUser = user ? { ...user, must_change_password: false } : null;
    if (updatedUser) {
      localStorage.setItem('user', JSON.stringify(updatedUser));
      setUser(updatedUser);
    }
    return { ...data, user: updatedUser };
  });

  const socialLogin = async (provider, idToken) => {
    setLoading(true);
    try {
      const data = await authAPI.socialLogin(provider, idToken);
      const userData = {
        id: data.user_id,
        username: data.username,
        role: data.role,
        email: data.email,
        full_name: data.full_name,
        phone: data.phone,
        profile_picture_url: data.profile_picture_url,
        email_verified: data.email_verified,
        is_active: data.is_active,
        permissions: data.permissions || [],
        must_change_password: !!data.must_change_password,
      };
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);
      localStorage.setItem('user', JSON.stringify(userData));
      setToken(data.access_token);
      setUser(userData);
      return { success: true, user: userData };
    } catch (err) {
      return { success: false, error: err.response?.data?.detail || `${provider} sign-in failed` };
    } finally {
      setLoading(false);
    }
  };

  const logout = async () => {
    const refreshToken = localStorage.getItem('refresh_token');
    try {
      if (refreshToken) await authAPI.logout(refreshToken);
    } catch {
      // Clear local credentials even when the network is unavailable; server tokens expire independently.
    } finally {
      localStorage.removeItem('token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user');
      setToken(null);
      setUser(null);
    }
  };

  const isAdmin = user?.role === 'ADMIN';
  const isSuperAdmin = user?.role === 'SUPER_ADMIN';
  const hasAdminAccess = isAdmin || isSuperAdmin;
  const isStaff = user?.role === 'STAFF';
  const isCustomer = user?.role === 'CUSTOMER';

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        authReady,
        loading,
        isAuthenticated: !!token,
        isAdmin,
        isSuperAdmin,
        hasAdminAccess,
        isStaff,
        isCustomer,
        login,
        adminLogin,
        superAdminLogin,
        staffLogin,
        register,
        verifyEmail,
        resendVerification,
        requestPasswordReset,
        confirmPasswordReset,
        acceptStaffInvite,
        changePassword,
        updateProfile,
        socialLogin,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

