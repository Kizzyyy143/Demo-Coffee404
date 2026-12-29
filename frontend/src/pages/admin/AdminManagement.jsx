import React, { useEffect, useState } from 'react';
import { KeyRound, Plus, ShieldCheck, UserRound, X } from 'lucide-react';
import Header from '../../components/Header';
import { adminAPI } from '../../services/api';

const EMPTY_ACCOUNT = { full_name: '', email: '', phone: '', password: '', confirm_password: '', is_active: true };
const EMPTY_RESET = { password: '', confirm_password: '' };

const requestMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
};

const AdminManagement = () => {
  const [admins, setAdmins] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [editing, setEditing] = useState(null);
  const [resetTarget, setResetTarget] = useState(null);
  const [form, setForm] = useState(EMPTY_ACCOUNT);
  const [resetForm, setResetForm] = useState(EMPTY_RESET);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  const load = async () => {
    setLoading(true);
    try { setAdmins(await adminAPI.getAdmins()); }
    catch (requestError) { setError(requestMessage(requestError, 'Could not load admin accounts.')); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const submitAccount = async (event) => {
    event.preventDefault();
    setError('');
    setFeedback('');
    if (!editing && form.password !== form.confirm_password) {
      setError('Passwords do not match.');
      return;
    }
    try {
      if (editing) {
        await adminAPI.updateAdmin(editing.id, {
          full_name: form.full_name.trim(),
          email: form.email.trim().toLowerCase(),
          phone: form.phone.trim(),
          is_active: form.is_active,
        });
        setFeedback('Admin account updated.');
      } else {
        await adminAPI.createAdmin({ ...form, full_name: form.full_name.trim(), email: form.email.trim().toLowerCase() });
        setFeedback('Admin account created. The administrator must change the temporary password on first sign in.');
      }
      setShowCreate(false);
      setEditing(null);
      setForm(EMPTY_ACCOUNT);
      await load();
    } catch (requestError) { setError(requestMessage(requestError, 'Could not save the admin account.')); }
  };

  const saveReset = async (event) => {
    event.preventDefault();
    setError('');
    if (resetForm.password !== resetForm.confirm_password) {
      setError('Passwords do not match.');
      return;
    }
    try {
      const result = await adminAPI.resetAdminPassword(resetTarget.id, resetForm);
      setFeedback(result.message);
      setResetTarget(null);
      setResetForm(EMPTY_RESET);
      await load();
    } catch (requestError) { setError(requestMessage(requestError, 'Could not reset the admin password.')); }
  };

  const openEdit = (person) => {
    setEditing(person);
    setForm({ full_name: person.full_name || '', email: person.email, phone: person.phone || '', password: '', confirm_password: '', is_active: person.is_active });
    setShowCreate(true);
  };

  return (
    <div className="admin-page-content">
      <Header title="Admin account management" />
      <div className="admin-body">
        <section className="rbac-permission-reference">
          <div><ShieldCheck size={21} /><div><h2>Administrator access</h2><p>Admins manage daily shop operations. Only Super Admins can create, activate, reset, or deactivate admin accounts.</p></div></div>
        </section>
        {error && <p className="auth-error-banner" role="alert">{error}</p>}
        {feedback && <p className="auth-success-banner" role="status">{feedback}</p>}
        <div className="admin-toolbar">
          <p>Admin accounts cannot access Super Admin settings or audit administration.</p>
          <button type="button" className="btn-primary" onClick={() => { setEditing(null); setForm(EMPTY_ACCOUNT); setShowCreate(true); }}><Plus size={18} /> Create admin</button>
        </div>
        {loading ? <div className="loading-spinner">Loading admin accounts…</div> : (
          <div className="table-responsive"><table className="custom-table">
            <thead><tr><th>Administrator</th><th>Role</th><th>Status</th><th>Password</th><th>Actions</th></tr></thead>
            <tbody>{admins.map((person) => <tr key={person.id}>
              <td><strong>{person.full_name || person.username}</strong><div>{person.email}</div></td>
              <td>ADMIN</td>
              <td><span className={`rbac-status ${person.is_active ? 'active' : 'inactive'}`}>{person.is_active ? 'Active' : 'Inactive'}</span></td>
              <td>{person.must_change_password ? 'Change required' : 'Set'}</td>
              <td><div className="admin-account-actions">
                <button className="btn-secondary admin-account-action" type="button" onClick={() => openEdit(person)}><UserRound size={16} aria-hidden="true" /> <span>Edit</span></button>
                <button className="btn-secondary admin-account-action" type="button" onClick={() => { setError(''); setResetTarget(person); setResetForm(EMPTY_RESET); }}><KeyRound size={16} aria-hidden="true" /> <span>Reset password</span></button>
              </div></td>
            </tr>)}</tbody>
          </table></div>
        )}
      </div>

      {showCreate && <div className="modal-overlay" onClick={() => setShowCreate(false)}><section className="admin-modal" onClick={(event) => event.stopPropagation()}>
        <div className="modal-header"><h2>{editing ? 'Edit admin account' : 'Create admin account'}</h2><button className="close-btn" type="button" onClick={() => setShowCreate(false)}><X size={20} /></button></div>
        <form className="admin-form" onSubmit={submitAccount}>
          <div className="form-group"><label htmlFor="admin-full-name">Full name</label><input id="admin-full-name" required minLength={2} maxLength={100} value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} /></div>
          <div className="form-group"><label htmlFor="admin-email">Email</label><input id="admin-email" type="email" required value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></div>
          <div className="form-group"><label htmlFor="admin-phone">Phone</label><input id="admin-phone" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} /></div>
          {!editing && <>
            <div className="form-group"><label htmlFor="admin-password">Temporary password</label><input id="admin-password" type="password" required minLength={12} maxLength={72} autoComplete="new-password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /></div>
            <div className="form-group"><label htmlFor="admin-password-confirm">Confirm password</label><input id="admin-password-confirm" type="password" required minLength={12} maxLength={72} autoComplete="new-password" value={form.confirm_password} onChange={(event) => setForm({ ...form, confirm_password: event.target.value })} /></div>
          </>}
          <label className="rbac-status-toggle"><input type="checkbox" checked={form.is_active} onChange={(event) => setForm({ ...form, is_active: event.target.checked })} /> Account active</label>
          <div className="modal-actions"><button className="btn-secondary" type="button" onClick={() => setShowCreate(false)}>Cancel</button><button className="btn-primary" type="submit">{editing ? 'Save changes' : 'Create admin'}</button></div>
        </form>
      </section></div>}

      {resetTarget && <div className="modal-overlay" onClick={() => setResetTarget(null)}><section className="admin-modal" onClick={(event) => event.stopPropagation()}>
        <div className="modal-header"><h2>Reset admin password</h2><button className="close-btn" type="button" onClick={() => setResetTarget(null)}><X size={20} /></button></div>
        <form className="admin-form" onSubmit={saveReset}>
          <div className="form-group"><label htmlFor="admin-reset-password">Temporary password</label><input id="admin-reset-password" type="password" required minLength={12} maxLength={72} autoComplete="new-password" value={resetForm.password} onChange={(event) => setResetForm({ ...resetForm, password: event.target.value })} /></div>
          <div className="form-group"><label htmlFor="admin-reset-confirm">Confirm password</label><input id="admin-reset-confirm" type="password" required minLength={12} maxLength={72} autoComplete="new-password" value={resetForm.confirm_password} onChange={(event) => setResetForm({ ...resetForm, confirm_password: event.target.value })} /></div>
          <div className="modal-actions"><button className="btn-secondary" type="button" onClick={() => setResetTarget(null)}>Cancel</button><button className="btn-primary" type="submit">Reset password</button></div>
        </form>
      </section></div>}
    </div>
  );
};

export default AdminManagement;
