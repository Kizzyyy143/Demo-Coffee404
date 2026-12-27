import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, DollarSign, Search } from 'lucide-react';
import Header from '../../components/Header';
import { paymentsAPI } from '../../services/api';
import { formatUSD } from '../../services/khmerUtils';

const PAYMENT_METHODS = ['Cash', 'KHQR', 'Credit Card', 'Mobile Banking', 'Bank Transfer'];

const Payments = () => {
  const [payments, setPayments] = useState([]);
  const [search, setSearch] = useState('');
  const [methodFilter, setMethodFilter] = useState('All');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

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

  const totalVolume = payments.reduce((sum, payment) => sum + (payment.status === 'Completed' ? Number(payment.amount) : 0), 0);
  const settledCount = payments.filter((payment) => payment.status === 'Completed').length;
  const filtered = payments.filter((payment) => {
    const matchesMethod = methodFilter === 'All' || payment.payment_method === methodFilter;
    const normalizedSearch = search.trim().toLowerCase();
    const matchesSearch = !normalizedSearch
      || (payment.transaction_id || '').toLowerCase().includes(normalizedSearch)
      || String(payment.order_id).includes(normalizedSearch);
    return matchesMethod && matchesSearch;
  });

  return (
    <div className="admin-page-content">
      <Header title="Payment Transactions" />

      <div className="admin-body">
        <div className="payment-summary-banner">
          <div className="volume-metric">
            <DollarSign size={28} />
            <div>
              <span className="text-muted text-sm block">Total Settled Volume</span>
              <h2 className="text-2xl font-bold">{formatUSD(totalVolume)}</h2>
            </div>
          </div>
          <div className="volume-count">
            <span className="text-muted text-sm block">Processed Transactions</span>
            <h2 className="text-2xl font-bold">{settledCount}</h2>
          </div>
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
                <th>Transaction ID</th><th>Order ID</th><th>Method</th>
                <th>Amount</th><th>Status</th><th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => (
                <tr key={item.id}>
                  <td className="font-mono text-sm font-semibold">{item.transaction_id || `TXN-${item.id}`}</td>
                  <td>Order #{item.order_id}</td>
                  <td><span className="method-pill">{item.payment_method}</span></td>
                  <td className="font-semibold">{formatUSD(item.amount)}</td>
                  <td><span className={`status-badge ${item.status === 'Completed' ? 'status-completed' : ''}`}><CheckCircle2 size={13} /> {item.status}</span></td>
                  <td className="text-muted text-sm">{new Date(item.created_at).toLocaleString()}</td>
                </tr>
              ))}
              {!loading && filtered.length === 0 && <tr><td colSpan="6" className="text-muted">No matching payment transactions.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default Payments;
