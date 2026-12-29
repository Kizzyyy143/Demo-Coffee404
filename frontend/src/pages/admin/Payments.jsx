import React, { useCallback, useEffect, useState } from 'react';
import { ArrowDownLeft, CheckCircle2, DollarSign, RotateCcw, Search, Wallet } from 'lucide-react';
import Header from '../../components/Header';
import { paymentsAPI } from '../../services/api';
import { formatUSD } from '../../services/khmerUtils';
import { useAuth } from '../../context/AuthContext';

const PAYMENT_METHODS = ['Cash', 'KHQR', 'Credit Card', 'Mobile Banking', 'Bank Transfer'];

const Payments = () => {
  const [payments, setPayments] = useState([]);
  const [search, setSearch] = useState('');
  const [methodFilter, setMethodFilter] = useState('All');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refundTarget, setRefundTarget] = useState(null);
  const [correctionType, setCorrectionType] = useState('REFUND');
  const [refundReason, setRefundReason] = useState('');
  const [refundBusy, setRefundBusy] = useState(false);
  const { isAdmin, isSuperAdmin } = useAuth();
  const canRefund = isAdmin || isSuperAdmin;

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const paymentData = await paymentsAPI.getAll();
      setPayments(Array.isArray(paymentData) ? paymentData : []);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load payment data. Please try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchData(); }, [fetchData]);

  const completed = payments.filter((payment) => payment.status === 'Completed');
  const grossSales = completed.reduce((sum, payment) => sum + (payment.entry_type === 'PAYMENT' ? Number(payment.amount) : 0), 0);
  const totalRefunds = completed.reduce((sum, payment) => sum + (payment.entry_type === 'REFUND' ? Number(payment.amount) : 0), 0);
  const totalReversals = completed.reduce((sum, payment) => sum + (payment.entry_type === 'REVERSAL' ? Number(payment.amount) : 0), 0);
  const netSales = grossSales - totalRefunds - totalReversals;
  const filtered = payments.filter((payment) => {
    const matchesMethod = methodFilter === 'All' || payment.payment_method === methodFilter;
    const normalizedSearch = search.trim().toLowerCase();
    const matchesSearch = !normalizedSearch
      || (payment.transaction_id || '').toLowerCase().includes(normalizedSearch)
      || String(payment.order_id).includes(normalizedSearch);
    return matchesMethod && matchesSearch;
  });

  const submitRefund = async (event) => {
    event.preventDefault();
    if (!refundTarget || refundReason.trim().length < 3) return;
    setRefundBusy(true);
    setError('');
    try {
      if (correctionType === 'REFUND') await paymentsAPI.refund(refundTarget.id, refundReason.trim());
      else await paymentsAPI.reverse(refundTarget.id, refundReason.trim());
      setRefundTarget(null);
      setRefundReason('');
      await fetchData();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not process the refund.');
    } finally {
      setRefundBusy(false);
    }
  };

  return (
    <div className="admin-page-content">
      <Header title="Payment Transactions" />

      <div className="admin-body">
        <div className="payment-summary-grid">
          {[
            { label: 'Gross sales', amount: grossSales, Icon: DollarSign },
            { label: 'Total refunds', amount: totalRefunds, Icon: ArrowDownLeft },
            { label: 'Total reversals', amount: totalReversals, Icon: RotateCcw },
            { label: 'Net sales', amount: netSales, Icon: Wallet },
          ].map(({ label, amount, Icon }) => <div className="payment-summary-card" key={label}>
            <div className="payment-summary-card-heading"><h3>{label}</h3><span className="payment-summary-icon"><Icon size={19} aria-hidden="true" /></span></div>
            <strong className="payment-summary-amount">{formatUSD(amount)}</strong>
          </div>)}
        </div>

        {error && <p className="payment-feedback error" role="alert">{error}</p>}

        <div className="admin-toolbar payments-toolbar">
          <div className="admin-search-wrap">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search by transaction ID or Order #..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <div className="filter-pill-group">
            {['All', ...PAYMENT_METHODS].map((method) => (
              <button
                key={method}
                type="button"
                className={`filter-pill ${methodFilter === method ? 'active' : ''}`}
                aria-pressed={methodFilter === method}
                onClick={() => setMethodFilter(method)}
              >
                {method}
              </button>
            ))}
          </div>
        </div>

        <div className="table-responsive">
          <table className="custom-table">
            <thead>
              <tr>
                <th>Transaction ID</th><th>Type</th><th>Original payment</th><th>Order ID</th><th>Method</th>
                <th>Amount</th><th>Status</th><th>Actor</th><th>Reason</th><th>Timestamp</th>{canRefund && <th>Action</th>}
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => (
                <tr key={item.id}>
                  <td className="font-mono text-sm font-semibold">{item.transaction_id || `TXN-${item.id}`}</td>
                  <td>{item.entry_type}</td>
                  <td>{item.original_payment_id ? `#${item.original_payment_id}` : '—'}</td>
                  <td>Order #{item.order_id}</td>
                  <td><span className="method-pill">{item.payment_method}</span></td>
                  <td className="font-semibold">{formatUSD(item.amount)}</td>
                  <td><span className={`status-badge ${item.status === 'Completed' ? 'status-completed' : ''}`}><CheckCircle2 size={13} /> {item.status}</span></td>
                  <td>{item.actor_role || 'Guest'}{item.actor_user_id ? ` #${item.actor_user_id}` : ''}</td><td>{item.reason || '—'}</td>
                  <td className="text-muted text-sm">{new Date(item.created_at).toLocaleString('en-US')}</td>
                  {canRefund && <td>{item.entry_type === 'PAYMENT' && item.status === 'Completed' && <div className="table-actions">
                    <button className="btn-secondary" type="button" onClick={() => { setRefundTarget(item); setCorrectionType('REFUND'); setRefundReason(''); }}>Refund</button>
                    <button className="btn-secondary" type="button" onClick={() => { setRefundTarget(item); setCorrectionType('REVERSAL'); setRefundReason(''); }}>Reverse</button>
                  </div>}</td>}
                </tr>
              ))}
              {!loading && filtered.length === 0 && <tr><td colSpan={canRefund ? 11 : 10} className="text-muted">No matching payment transactions.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
      {refundTarget && <div className="modal-overlay" onClick={() => setRefundTarget(null)}><section className="admin-modal" onClick={(event) => event.stopPropagation()}>
        <div className="modal-header"><h2>{correctionType === 'REFUND' ? 'Refund transaction' : 'Reverse transaction'}</h2><button className="close-btn" type="button" onClick={() => setRefundTarget(null)} aria-label="Close">×</button></div>
        <p>A {correctionType.toLowerCase()} entry for transaction {refundTarget.transaction_id || `TXN-${refundTarget.id}`} will be appended to the history. The original {formatUSD(refundTarget.amount)} payment remains unchanged.</p>
        <form className="admin-form" onSubmit={submitRefund}>
          <label htmlFor="refund-reason">Reason</label>
          <textarea id="refund-reason" required minLength={3} maxLength={500} value={refundReason} onChange={(event) => setRefundReason(event.target.value)} />
          <div className="modal-actions"><button className="btn-secondary" type="button" onClick={() => setRefundTarget(null)}>Cancel</button><button className="btn-primary" type="submit" disabled={refundBusy || refundReason.trim().length < 3}>{refundBusy ? 'Processing…' : `Confirm ${correctionType.toLowerCase()}`}</button></div>
        </form>
      </section></div>}
    </div>
  );
};

export default Payments;
