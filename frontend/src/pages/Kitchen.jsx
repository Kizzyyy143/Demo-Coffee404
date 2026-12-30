import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { ChefHat, Clock3, RefreshCw, Star, AlertCircle, CheckCircle2 } from 'lucide-react';
import Header from '../components/Header';
import { ordersAPI } from '../services/api';
import { useLanguage } from '../context/LanguageContext';
import { formatQueueLabel } from '../services/khmerUtils';

const nextStatus = { New: 'Accepted', Accepted: 'Preparing', Preparing: 'Ready', Ready: 'Completed' };

function createdDate(value) {
  return new Date(/(?:Z|[+-]\d{2}:\d{2})$/i.test(value || '') ? value : `${value}Z`);
}

export default function Kitchen() {
  const { t } = useLanguage();
  const [orders, setOrders] = useState([]);
  const [view, setView] = useState('active');
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState(null);
  const [lastSync, setLastSync] = useState(null);
  const [now, setNow] = useState(Date.now());

  const refresh = useCallback(async (quiet = false) => {
    try {
      const fresh = await ordersAPI.getKitchen();
      setOrders((current) => {
        const byId = new Map(fresh.map((order) => [order.id, order]));
        const ids = new Set(fresh.map((order) => order.id));
        for (const old of current) if (!ids.has(old.id) && ['Completed', 'Cancelled'].includes(old.status)) byId.set(old.id, old);
        return Array.from(byId.values()).sort((a, b) => Number(b.is_priority) - Number(a.is_priority) || createdDate(a.created_at) - createdDate(b.created_at));
      });
      setLastSync(Date.now());
      setError('');
    } catch (requestError) {
      if (!quiet) setError(requestError.response?.data?.detail || t('Kitchen orders could not be loaded.'));
    }
  }, [t]);

  useEffect(() => {
    refresh();
    const pollId = window.setInterval(() => refresh(true), 2500);
    const clockId = window.setInterval(() => setNow(Date.now()), 15000);
    return () => { window.clearInterval(pollId); window.clearInterval(clockId); };
  }, [refresh]);

  const activeOrders = useMemo(() => orders.filter((order) => !['Completed', 'Cancelled'].includes(order.status)), [orders]);
  const completedOrders = useMemo(() => orders.filter((order) => order.status === 'Completed'), [orders]);
  const shown = view === 'active' ? activeOrders : completedOrders;

  const advance = async (order) => {
    const status = nextStatus[order.status];
    if (!status || busyId === order.id) return;
    setBusyId(order.id);
    setError('');
    try {
      const changed = await ordersAPI.updateKitchenStatus(order.id, status);
      setOrders((current) => current.map((item) => item.id === changed.id ? changed : item));
    } catch (requestError) {
      setError(requestError.response?.data?.detail || t('Another kitchen user updated this order. The board has been refreshed.'));
      await refresh(true);
    } finally { setBusyId(null); }
  };

  const togglePriority = async (order) => {
    if (busyId === order.id) return;
    setBusyId(order.id);
    try {
      const changed = await ordersAPI.updateKitchenPriority(order.id, !order.is_priority);
      setOrders((current) => current.map((item) => item.id === changed.id ? changed : item).sort((a, b) => Number(b.is_priority) - Number(a.is_priority) || createdDate(a.created_at) - createdDate(b.created_at)));
    } catch (requestError) { setError(requestError.response?.data?.detail || t('Could not prioritize this order.')); }
    finally { setBusyId(null); }
  };

  return <div className="admin-page-content kitchen-page"><Header title="Kitchen display" /><main className="admin-body kitchen-body">
    <section className="kitchen-toolbar"><div className="kitchen-heading"><span className="kitchen-mark"><ChefHat size={23} /></span><div><p className="eyebrow">{t('LIVE ORDER QUEUE')}</p><h2>{t('Kitchen display')}</h2><small>{lastSync ? t('Synced {time}', { time: new Date(lastSync).toLocaleTimeString('en-US') }) : t('Connecting...')}</small></div></div><div className="kitchen-toolbar-actions"><div className="kitchen-view-switch"><button className={view === 'active' ? 'selected' : ''} onClick={() => setView('active')}>{t('Active')} <b>{activeOrders.length}</b></button><button className={view === 'completed' ? 'selected' : ''} onClick={() => setView('completed')}>{t('Completed')} <b>{completedOrders.length}</b></button></div><button className="kitchen-refresh" onClick={() => refresh()} aria-label={t('Refresh orders')}><RefreshCw size={19} /></button></div></section>
    {error && <div className="auth-error-banner kitchen-error" role="alert"><AlertCircle size={17} />{error}</div>}
    <section className="kitchen-grid" aria-live="polite">{shown.map((order) => {
      const created = createdDate(order.created_at);
      const minutes = Math.max(0, Math.floor((now - created.getTime()) / 60000));
      const action = nextStatus[order.status];
      return <article key={order.id} className={`kitchen-order-card status-${order.status.toLowerCase()}${order.is_priority ? ' is-priority' : ''}`}>
        <header className="kitchen-order-head"><div><span className="kitchen-order-number">{order.queue_number != null ? formatQueueLabel(order.queue_number) : order.order_number}</span><small className="kitchen-order-id">{order.order_number}</small><span className={`kitchen-status-pill ${order.status.toLowerCase()}`}>{t(order.status)}</span></div><button className={`kitchen-priority${order.is_priority ? ' active' : ''}`} disabled={busyId === order.id} onClick={() => togglePriority(order)} aria-label={t(order.is_priority ? 'Remove priority' : 'Prioritize order')} title={t(order.is_priority ? 'Remove priority' : 'Prioritize order')}><Star size={20} fill={order.is_priority ? 'currentColor' : 'none'} /></button></header>
        <div className="kitchen-order-time"><Clock3 size={16} /><span>{created.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })}</span><span>·</span><strong>{t('{minutes} min ago', { minutes })}</strong></div>
        <div className="kitchen-order-items">{order.items.map((item) => <div className="kitchen-order-item" key={item.id}><b>{item.quantity}×</b><span>{t(item.product_name)}</span></div>)}</div>
        {order.kitchen_notes && <div className="kitchen-special-notes"><strong>{t('Special instructions')}</strong><p>{order.kitchen_notes}</p></div>}
        {action && <button className="kitchen-advance-button" disabled={busyId === order.id} onClick={() => advance(order)}>{busyId === order.id ? t('Saving...') : <>{order.status === 'Ready' ? <CheckCircle2 size={18} /> : <ChefHat size={18} />}{t(`Mark ${action}`)}</>}</button>}
        {!action && order.status === 'Completed' && <div className="kitchen-complete-mark"><CheckCircle2 size={18} />{t('Completed')}</div>}
      </article>;
    })}{shown.length === 0 && <div className="kitchen-empty"><ChefHat size={34} /><strong>{t(view === 'active' ? 'No active orders' : 'No completed orders yet')}</strong><span>{t(view === 'active' ? 'New paid orders will appear here automatically.' : 'Completed kitchen orders will be listed here.')}</span></div>}</section>
  </main></div>;
}
