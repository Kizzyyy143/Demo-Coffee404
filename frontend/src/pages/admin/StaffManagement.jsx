import React, { useEffect, useMemo, useState } from 'react';
import { Edit2, KeyRound, Plus, Search, Shield, UserCheck, X } from 'lucide-react';
import Header from '../../components/Header';
import { adminAPI } from '../../services/api';

const emptyForm = {
  full_name: '',
  email: '',
  phone: '',
  password: '',
  confirm_password: '',
  permissions: [],
  is_active: true,
};

const emptyResetForm = {
  password: '',
  confirm_password: '',
};

const validateStrongPassword = (password) => {
  if (password.length < 12 || password.length > 72) return 'Password must be 12–72 characters.';
  if (!/[a-z]/.test(password) || !/[A-Z]/.test(password) || !/\d/.test(password)) {
    return 'Password must include uppercase, lowercase, and numeric characters.';
  }
  return '';
};

const formatApiError = (requestError, fallback) => {
  const detail = requestError?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg).filter(Boolean).join(' ') || fallback;
  }
  return fallback;
};

const StaffManagement = ({ permissionsOnly = false }) => {
  const [staff, setStaff] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [search, setSearch] = useState('');
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [resetTarget, setResetTarget] = useState(null);
  const [resetForm, setResetForm] = useState(emptyResetForm);
  const [activity, setActivity] = useState(null);
  const [feedback, setFeedback] = useState('');
  const [error, setError] = useState('');
  const [modalError, setModalError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [staffRows, permissionRows] = await Promise.all([
        adminAPI.getStaff(),
        adminAPI.getPermissions(),
      ]);
      setStaff(staffRows);
      setPermissions(permissionRows);
    } catch (requestError) {
      setError(formatApiError(requestError, 'Could not load staff management data.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const filteredStaff = useMemo(
    () => staff.filter((person) => `${person.full_name} ${person.email}`.toLowerCase().includes(search.toLowerCase())),
    [staff, search]
  );

  const openAdd = () => {
    setEditing(null);
    setForm(emptyForm);
    setModalError('');
    setShowModal(true);
  };

  const openEdit = (person) => {
    setEditing(person);
    setForm({
      full_name: person.full_name || '',
      email: person.email,
      phone: person.phone || '',
      password: '',
      confirm_password: '',
      permissions: person.permissions || [],
      is_active: !!person.is_active,
    });
    setModalError('');
    setShowModal(true);
  };

  const openResetPassword = (person) => {
    setResetTarget(person);
    setResetForm(emptyResetForm);
    setModalError('');
  };

  const togglePermission = (key) => setForm((current) => ({
    ...current,
    permissions: current.permissions.includes(key)
      ? current.permissions.filter((item) => item !== key)
      : [...current.permissions, key],
  }));

  const save = async (event) => {
    event.preventDefault();
    setModalError('');
    setFeedback('');

    try {
      if (editing) {
        await adminAPI.updateStaff(editing.id, {
          full_name: form.full_name.trim(),
          email: form.email.trim().toLowerCase(),
          phone: form.phone.trim(),
          permissions: form.permissions,
          is_active: form.is_active,
        });
        setFeedback('Staff account and permissions updated.');
      } else {
        if (form.password !== form.confirm_password) {
          setModalError('Passwords do not match.');
          return;
        }
        const strengthError = validateStrongPassword(form.password);
        if (strengthError) {
          setModalError(strengthError);
          return;
        }
        await adminAPI.createStaff({
          full_name: form.full_name.trim(),
          email: form.email.trim().toLowerCase(),
          phone: form.phone.trim() || null,
          password: form.password,
          confirm_password: form.confirm_password,
          permissions: form.permissions,
          is_active: form.is_active,
        });
        setFeedback('Staff account created. They must change their temporary password on first sign in.');
      }
      setShowModal(false);
      setForm(emptyForm);
      await load();
    } catch (requestError) {
      setModalError(formatApiError(requestError, 'Could not save this staff account.'));
    }
  };

  const submitPasswordReset = async (event) => {
    event.preventDefault();
    setModalError('');
    setFeedback('');

    if (resetForm.password !== resetForm.confirm_password) {
      setModalError('Passwords do not match.');
      return;
    }
    const strengthError = validateStrongPassword(resetForm.password);
    if (strengthError) {
      setModalError(strengthError);
      return;
    }

    try {
      const result = await adminAPI.resetStaffPassword(resetTarget.id, resetForm);
      setFeedback(result.message || 'Staff password reset. They must change it on next sign in.');
      setResetTarget(null);
      setResetForm(emptyResetForm);
      await load();
    } catch (requestError) {
      setModalError(formatApiError(requestError, 'Could not reset this staff password.'));
    }
  };

  const updateStatus = async (person, isActive) => {
    setError('');
    setFeedback('');
    try {
      await adminAPI.updateStaff(person.id, { is_active: isActive });
      setFeedback(`Staff account ${isActive ? 'activated' : 'deactivated'}.`);
      await load();
    } catch (requestError) {
      setError(formatApiError(requestError, 'Could not update staff access.'));
    }
  };

  const showActivity = async (person) => {
    try {
      setActivity({ person, entries: await adminAPI.getStaffActivity(person.id) });
    } catch (requestError) {
      setError(formatApiError(requestError, 'Could not load staff activity.'));
    }
  };

  return (
    <div className="admin-page-content">
      <Header title={permissionsOnly ? 'Role & permission management' : 'Staff management'} />
      <div className="admin-body">
        {error && <p className="auth-error-banner" role="alert">{error}</p>}
        {feedback && <p className="auth-success-banner" role="status">{feedback}</p>}

        <section className="rbac-permission-reference">
          <div>
            <Shield size={21} />
            <div>
              <h2>Staff permissions</h2>
              <p>Only Super Admins can create STAFF accounts, reset passwords, or grant and revoke permissions.</p>
            </div>
          </div>
          <div className="rbac-permission-chips">
            {permissions.map((permission) => (
              <span key={permission.key}>
                <strong>{permission.label}</strong>
                <small>{permission.key}</small>
              </span>
            ))}
          </div>
        </section>

        {!permissionsOnly && (
          <>
            <div className="admin-toolbar">
              <label className="admin-search-wrap">
                <Search size={18} />
                <input
                  type="search"
                  placeholder="Search staff name or email"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </label>
              <button className="btn-primary" type="button" onClick={openAdd}>
                <Plus size={18} /> Create staff account
              </button>
            </div>

            {loading ? (
              <div className="loading-spinner">Loading staff accounts…</div>
            ) : (
              <div className="table-responsive">
                <table className="custom-table">
                  <thead>
                    <tr>
                      <th>Staff member</th>
                      <th>Role</th>
                      <th>Permissions</th>
                      <th>Account status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredStaff.map((person) => (
                      <tr key={person.id}>
                        <td>
                          <strong>{person.full_name || person.username}</strong>
                          <div>{person.email}</div>
                        </td>
                        <td><span className="rbac-small-chip">{person.role}</span></td>
                        <td>
                          {person.permissions.length
                            ? person.permissions.map((key) => (
                              <span className="rbac-small-chip" key={key}>{key.replaceAll('_', ' ')}</span>
                            ))
                            : 'No permissions'}
                        </td>
                        <td>
                          <span className={`rbac-status ${person.is_active ? 'active' : 'inactive'}`}>
                            {person.is_active ? 'Active' : 'Inactive'}
                          </span>
                          {person.must_change_password && (
                            <small className="rbac-unverified">Temp password change required</small>
                          )}
                          {!person.email_verified && (
                            <small className="rbac-unverified">Email verification pending</small>
                          )}
                        </td>
                        <td>
                          <div className="table-actions">
                            <button className="btn-icon-edit" type="button" onClick={() => openEdit(person)} title="Edit staff & permissions">
                              <Edit2 size={15} />
                            </button>
                            <button className="btn-icon-edit" type="button" onClick={() => openResetPassword(person)} title="Reset temporary password">
                              <KeyRound size={15} />
                            </button>
                            <button className="btn-icon-edit" type="button" onClick={() => showActivity(person)} title="View staff activity">
                              <UserCheck size={15} />
                            </button>
                            <button className="btn-secondary" type="button" onClick={() => updateStatus(person, !person.is_active)}>
                              {person.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {activity && (
              <section className="admin-card rbac-activity">
                <div className="modal-header">
                  <h3>Activity: {activity.person.full_name || activity.person.username}</h3>
                  <button className="close-btn" type="button" onClick={() => setActivity(null)}>
                    <X size={18} />
                  </button>
                </div>
                {activity.entries.length
                  ? activity.entries.map((entry) => (
                    <p key={entry.id}>
                      <strong>{entry.action}</strong> · {entry.target_type} {entry.target_id || ''} · {new Date(entry.created_at).toLocaleString('en-US')}
                    </p>
                  ))
                  : <p>No recorded staff activity yet.</p>}
              </section>
            )}
          </>
        )}
      </div>

      {showModal && (
        <div className="modal-overlay" onClick={() => setShowModal(false)}>
          <section className="admin-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-header">
              <h2>{editing ? 'Edit staff account' : 'Create staff account'}</h2>
              <button className="close-btn" type="button" onClick={() => setShowModal(false)}>
                <X size={20} />
              </button>
            </div>
            <form className="admin-form" onSubmit={save}>
              <div className="form-group">
                <label htmlFor="staff-name">Full Name</label>
                <input
                  id="staff-name"
                  required
                  minLength={2}
                  maxLength={100}
                  value={form.full_name}
                  onChange={(event) => setForm({ ...form, full_name: event.target.value })}
                />
              </div>

              <div className="form-group">
                <label htmlFor="staff-email">Email</label>
                <input
                  id="staff-email"
                  type="email"
                  required
                  value={form.email}
                  onChange={(event) => setForm({ ...form, email: event.target.value })}
                />
              </div>

              <div className="form-group">
                <label htmlFor="staff-phone">Phone (optional)</label>
                <input
                  id="staff-phone"
                  value={form.phone}
                  onChange={(event) => setForm({ ...form, phone: event.target.value })}
                />
              </div>

              {!editing && (
                <>
                  <div className="form-group">
                    <label htmlFor="staff-password">Password</label>
                    <input
                      id="staff-password"
                      type="password"
                      required
                      minLength={12}
                      maxLength={72}
                      autoComplete="new-password"
                      placeholder="Min 12 chars, upper, lower & number"
                      value={form.password}
                      onChange={(event) => setForm({ ...form, password: event.target.value })}
                    />
                  </div>

                  <div className="form-group">
                    <label htmlFor="staff-confirm-password">Confirm Password</label>
                    <input
                      id="staff-confirm-password"
                      type="password"
                      required
                      minLength={12}
                      maxLength={72}
                      autoComplete="new-password"
                      placeholder="Re-enter temporary password"
                      value={form.confirm_password}
                      onChange={(event) => setForm({ ...form, confirm_password: event.target.value })}
                    />
                  </div>
                </>
              )}

              <div className="form-group">
                <label htmlFor="staff-status">Account Status</label>
                <select
                  id="staff-status"
                  value={form.is_active ? 'active' : 'inactive'}
                  onChange={(event) => setForm({ ...form, is_active: event.target.value === 'active' })}
                >
                  <option value="active">Active</option>
                  <option value="inactive">Inactive</option>
                </select>
              </div>

              <fieldset className="rbac-permission-fieldset">
                <legend>Staff Permissions</legend>
                {permissions.map((permission) => (
                  <label key={permission.key}>
                    <input
                      type="checkbox"
                      checked={form.permissions.includes(permission.key)}
                      onChange={() => togglePermission(permission.key)}
                    />
                    <span>
                      <strong>{permission.label}</strong>
                      <small>{permission.description}</small>
                    </span>
                  </label>
                ))}
              </fieldset>

              {!editing && (
                <p className="rbac-unverified">
                  Role is always assigned as <strong>STAFF</strong> on the server. Staff must change this temporary password on first login.
                </p>
              )}

              {modalError && <p className="auth-error-banner" role="alert">{modalError}</p>}

              <div className="modal-actions">
                <button className="btn-secondary" type="button" onClick={() => setShowModal(false)}>Cancel</button>
                <button className="btn-primary" type="submit">
                  {editing ? 'Save changes' : 'Create staff account'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {resetTarget && (
        <div className="modal-overlay" onClick={() => setResetTarget(null)}>
          <section className="admin-modal" onClick={(event) => event.stopPropagation()}>
            <div className="modal-header">
              <h2>Reset staff password</h2>
              <button className="close-btn" type="button" onClick={() => setResetTarget(null)}>
                <X size={20} />
              </button>
            </div>
            <form className="admin-form" onSubmit={submitPasswordReset}>
              <p>
                Set a new temporary password for <strong>{resetTarget.full_name || resetTarget.email}</strong>.
                They will be required to change it on their next login.
              </p>

              <div className="form-group">
                <label htmlFor="reset-password">New temporary password</label>
                <input
                  id="reset-password"
                  type="password"
                  required
                  minLength={12}
                  maxLength={72}
                  autoComplete="new-password"
                  placeholder="Min 12 chars, upper, lower & number"
                  value={resetForm.password}
                  onChange={(event) => setResetForm({ ...resetForm, password: event.target.value })}
                />
              </div>

              <div className="form-group">
                <label htmlFor="reset-confirm-password">Confirm temporary password</label>
                <input
                  id="reset-confirm-password"
                  type="password"
                  required
                  minLength={12}
                  maxLength={72}
                  autoComplete="new-password"
                  value={resetForm.confirm_password}
                  onChange={(event) => setResetForm({ ...resetForm, confirm_password: event.target.value })}
                />
              </div>

              {modalError && <p className="auth-error-banner" role="alert">{modalError}</p>}

              <div className="modal-actions">
                <button className="btn-secondary" type="button" onClick={() => setResetTarget(null)}>Cancel</button>
                <button className="btn-primary" type="submit">Reset password</button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
};

export default StaffManagement;
