import React from 'react';
import { KeyRound, Shield, ShieldCheck, UserRound } from 'lucide-react';

const DEMO_ACCOUNTS = {
  staff: { label: 'Staff', username: 'staff', password: 'Staff@123', Icon: UserRound },
  admin: { label: 'Admin', username: 'admin', password: 'Admin@123', Icon: ShieldCheck },
  superadmin: { label: 'Super Admin', username: 'superadmin', password: 'Super@123', Icon: Shield },
};

export default function DevelopmentDemoAccounts({ portal = 'all' }) {
  if (!import.meta.env.DEV) return null;

  const accounts = portal === 'all' ? Object.values(DEMO_ACCOUNTS) : [DEMO_ACCOUNTS[portal]];
  return (
    <aside className="development-demo-accounts" aria-label="Development demo logins">
      <div className="development-demo-heading">
        <KeyRound size={16} aria-hidden="true" />
        <div>
          <strong>Development demo login</strong>
          <span>Visible only on the local development server</span>
        </div>
      </div>
      <div className="development-demo-list">
        {accounts.map(({ label, username, password, Icon }) => (
          <div className="development-demo-account" key={username}>
            <span className="development-demo-role"><Icon size={15} aria-hidden="true" />{label}</span>
            <code>{username}</code>
            <code>{password}</code>
          </div>
        ))}
      </div>
    </aside>
  );
}
