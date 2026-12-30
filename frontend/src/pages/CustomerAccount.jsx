import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { UserRound, ShoppingBag, Save, Coffee } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ordersAPI } from '../services/api';
import { formatUSD, formatQueueLabel } from '../services/khmerUtils';

const CustomerAccount = ({ section = 'profile' }) => {
  const { user, isAuthenticated, isCustomer, updateProfile, loading } = useAuth();
  const [profile, setProfile] = useState({ full_name: user?.full_name || '', phone: user?.phone || '' });
  const [orders, setOrders] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    setProfile({ full_name: user?.full_name || '', phone: user?.phone || '' });
  }, [user?.full_name, user?.phone]);

  useEffect(() => {
    if (section !== 'orders' || !isAuthenticated || !isCustomer) return;
    ordersAPI.getMine().then(setOrders).catch(() => setError('We could not load your order history.'));
  }, [section, isAuthenticated, isCustomer]);

  if (!isAuthenticated) return <main className="account-page"><section className="account-card"><h1>Sign in to continue</h1><Link className="btn-primary" to="/login">Sign in</Link></section></main>;
  if (!isCustomer) return <main className="account-page"><section className="account-card"><h1>This page is for customer accounts.</h1><Link to={user?.role === 'SUPER_ADMIN' ? '/superadmin/dashboard' : user?.role === 'ADMIN' ? '/admin/dashboard' : '/staff/dashboard'}>Open your workspace</Link></section></main>;

  const saveProfile = async (event) => {
    event.preventDefault();
    setMessage('');
    setError('');
    const result = await updateProfile(profile);
    if (result.success) setMessage('Your profile was updated.');
    else setError(typeof result.error === 'string' ? result.error : 'We could not update your profile.');
  };

  return (
    <main className="account-page">
      <div className="account-heading"><p className="auth-eyebrow">COFFEE-404 ACCOUNT</p><h1>{section === 'orders' ? 'My orders' : 'Your profile'}</h1><p>Manage your details and keep track of your Coffee-404 orders.</p></div>
      <div className="account-tabs"><Link className={section === 'profile' ? 'active' : ''} to="/account"><UserRound size={17} /> Profile</Link><Link className={section === 'orders' ? 'active' : ''} to="/my-orders"><ShoppingBag size={17} /> My orders</Link></div>
      {section === 'profile' ? (
        <section className="account-card"><h2>Personal information</h2><form className="auth-form" onSubmit={saveProfile}>
          <div className="form-group"><label htmlFor="account-name">Full name</label><input id="account-name" minLength={2} maxLength={100} value={profile.full_name || ''} onChange={(event) => setProfile({ ...profile, full_name: event.target.value })} /></div>
          <div className="form-group"><label>Email address</label><input value={user.email} disabled readOnly /></div>
          <div className="form-group"><label htmlFor="account-phone">Phone number</label><input id="account-phone" maxLength={30} value={profile.phone || ''} onChange={(event) => setProfile({ ...profile, phone: event.target.value })} /></div>
          {error && <p className="auth-error-banner" role="alert">{error}</p>}{message && <p className="auth-success-banner" role="status">{message}</p>}
          <button className="btn-auth-submit" disabled={loading} type="submit"><span>{loading ? 'Saving…' : 'Save profile'}</span><Save size={17} /></button>
        </form></section>
      ) : (
        <section className="account-card"><h2>Order history</h2>{error && <p className="auth-error-banner" role="alert">{error}</p>}{orders.length ? <div className="account-order-list">{orders.map((order) => <article key={order.id} className="account-order-row"><div><strong>{order.queue_number != null ? formatQueueLabel(order.queue_number) : order.order_number}</strong><span>{order.order_number} · {new Date(order.created_at).toLocaleString('en-US')}</span></div><div><span className="account-order-status">{order.status}</span><strong>{formatUSD(order.total_amount)}</strong></div></article>)}</div> : !error ? <div className="account-empty"><Coffee size={25} /><p>You haven’t placed any orders yet.</p><Link to="/menu">Browse the menu</Link></div> : null}</section>
      )}
    </main>
  );
};

export default CustomerAccount;
