import React, { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { Coffee, ShoppingBag, LogOut, Menu as MenuIcon, X, Shield, MapPin, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useLanguage } from '../context/LanguageContext';
import LanguageSwitcher from './LanguageSwitcher';

const Navbar = () => {
  const { user, isAuthenticated, isAdmin, isSuperAdmin, isStaff, logout } = useAuth();
  const { totalCount, setIsCartOpen } = useCart();
  const { t } = useLanguage();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const handleLogout = () => { logout(); navigate('/'); };
  const navLink = (to, label) => <Link to={to} className={`nav-link-item ${location.pathname === to ? 'active' : ''}`} onClick={() => setMobileMenuOpen(false)}>{t(label)}</Link>;

  return (
    <>
      <div className="top-rate-ribbon">
        <div className="rate-ribbon-content">
          <div className="rate-badge"><Sparkles size={14} aria-hidden="true" /><span>{t('Exchange rate')}: 1 USD = 4,100 KHR</span></div>
          <div className="rate-location"><MapPin size={14} aria-hidden="true" /><span>{t('Street 404, BKK1, Phnom Penh')} · {t('Open')} 06:30 - 21:00</span></div>
        </div>
      </div>

      <nav className="navbar">
        <div className="nav-container">
          <Link to="/" className="nav-brand" aria-label="Coffee-404 home">
            <div className="brand-logo-wrap"><Coffee size={26} aria-hidden="true" /></div>
            <div className="brand-text-col"><span className="brand-name-km">Coffee-404</span><span className="brand-subtitle-en">Specialty Coffee</span></div>
          </Link>

          <div className={`nav-links ${mobileMenuOpen ? 'active' : ''}`}>
            {navLink('/', 'Home')}
            {navLink('/menu', 'Menu')}
            {navLink('/cart', 'Cart')}
            {(isAdmin || isSuperAdmin || isStaff) && <Link to={isSuperAdmin ? '/superadmin/dashboard' : isAdmin ? '/admin/dashboard' : '/staff/dashboard'} className="admin-nav-pill" onClick={() => setMobileMenuOpen(false)}><Shield size={15} aria-hidden="true" /><span>{t('Admin portal')}</span></Link>}
          </div>

          <div className="nav-actions">
            <LanguageSwitcher compact />
            <button className="cart-btn" onClick={() => setIsCartOpen(true)} aria-label={t('Open Cart')} title={t('Open Cart')}>
              <ShoppingBag size={22} aria-hidden="true" />{totalCount > 0 && <span className="cart-badge">{totalCount}</span>}
            </button>
            {isAuthenticated ? (
              <div className="user-dropdown">
                {user?.role === 'CUSTOMER' && <><Link to="/account" className="customer-account-link">{t('Account')}</Link><Link to="/my-orders" className="customer-account-link">{t('My orders')}</Link></>}
                <span className="user-greeting">{user?.username}</span>
                <button onClick={handleLogout} className="btn-logout" title={t('Sign out')} aria-label={t('Sign out')}><LogOut size={18} aria-hidden="true" /></button>
              </div>
            ) : <div className="auth-btns"><Link to="/login" className="btn-login">{t('Sign in')}</Link><Link to="/register" className="btn-register">{t('Create account')}</Link></div>}
            <button className="mobile-toggle" onClick={() => setMobileMenuOpen((open) => !open)} aria-label={mobileMenuOpen ? t('Close') : t('Open navigation')} aria-expanded={mobileMenuOpen}>
              {mobileMenuOpen ? <X size={24} /> : <MenuIcon size={24} />}
            </button>
          </div>
        </div>
      </nav>
    </>
  );
};

export default Navbar;
