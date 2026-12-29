import React, { useEffect, useState } from 'react';
import { ScrollText } from 'lucide-react';
import Header from '../../components/Header';
import { adminAPI } from '../../services/api';

const AuditLogs = () => {
  const [entries, setEntries] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => { adminAPI.getAuditLogs().then(setEntries).catch((requestError) => setError(requestError.response?.data?.detail || 'Could not load audit logs.')); }, []);
  return (
    <div className="admin-page-content">
      <Header title="Audit logs" />
      <div className="admin-body">
        {error && <p className="auth-error-banner" role="alert">{error}</p>}
        <div className="table-responsive"><table className="custom-table">
          <thead><tr><th>Time</th><th>Actor</th><th>Role</th><th>Action</th><th>Order</th><th>Transaction</th><th>Amount</th><th>Reason</th><th>Details</th></tr></thead>
          <tbody>{entries.map((entry) => <tr key={entry.id}>
            <td>{new Date(entry.created_at).toLocaleString('en-US')}</td>
            <td>{entry.actor_username || 'Guest/System'}</td>
            <td>{entry.actor_role || '—'}</td>
            <td><span className="rbac-small-chip"><ScrollText size={13} /> {entry.action}</span></td>
            <td>{entry.order_id ? `#${entry.order_id}` : '—'}</td>
            <td className="font-mono">{entry.transaction_id || '—'}</td>
            <td>{entry.amount == null ? '—' : `$${Number(entry.amount).toFixed(2)}`}</td>
            <td>{entry.reason || '—'}</td>
            <td>{entry.details || '—'}</td>
          </tr>)}{!entries.length && !error && <tr><td colSpan="9">No administrative actions recorded yet.</td></tr>}</tbody>
        </table></div>
      </div>
    </div>
  );
};

export default AuditLogs;
