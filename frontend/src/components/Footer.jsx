import React from 'react';
import { Coffee, MapPin, Phone, Mail, Clock, Heart, QrCode, ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';

const Footer = () => {
  const { t } = useLanguage();
  return (
    <footer className="site-footer">
      <div className="footer-container">
        <div className="footer-col brand-col">
          <Link to="/" className="footer-brand" aria-label="Coffee-404 home">
            <span className="footer-logo-mark"><Coffee size={23} aria-hidden="true" /></span>
            <span className="footer-brand-km">Coffee-404</span>
          </Link>
          <p className="footer-desc">{t('Specialty coffee, thoughtfully roasted and freshly brewed in Phnom Penh. Stop by for your daily cup or discover a new favorite.')}</p>
          <div className="footer-socials" aria-label={t('Social channels')}>
            <span className="social-pill">Instagram</span><span className="social-pill">Facebook</span><span className="social-pill">Telegram</span>
          </div>
        </div>

        <nav className="footer-col" aria-label={t('Footer navigation')}>
          <h2 className="footer-heading">{t('Explore')}</h2>
          <ul className="footer-links">
            <li><Link to="/">{t('Home')} <ArrowUpRight size={14} /></Link></li>
            <li><Link to="/menu">{t('Our menu')} <ArrowUpRight size={14} /></Link></li>
            <li><Link to="/cart">{t('Shopping cart')} <ArrowUpRight size={14} /></Link></li>
            <li><Link to="/login">{t('Your account')} <ArrowUpRight size={14} /></Link></li>
            <li><Link to="/admin">{t('Admin portal')} <ArrowUpRight size={14} /></Link></li>
          </ul>
        </nav>

        <section className="footer-col" aria-labelledby="footer-hours-heading">
          <h2 className="footer-heading" id="footer-hours-heading">{t('Visit us')}</h2>
          <ul className="footer-hours">
            <li><Clock size={17} aria-hidden="true" /><span>{t('Monday–Friday')}<strong>6:30 AM–8:30 PM</strong></span></li>
            <li><Clock size={17} aria-hidden="true" /><span>{t('Saturday–Sunday')}<strong>6:30 AM–9:30 PM</strong></span></li>
          </ul>
          <p className="footer-payment"><QrCode size={16} aria-hidden="true" /> {t('KHQR, Bakong and ABA accepted')}</p>
        </section>

        <section className="footer-col" aria-labelledby="footer-contact-heading">
          <h2 className="footer-heading" id="footer-contact-heading">{t('Get in touch')}</h2>
          <ul className="footer-contact">
            <li><MapPin size={17} aria-hidden="true" /><span>{t('Street 57, BKK1')}<br />{t('Phnom Penh, Cambodia')}</span></li>
            <li><Phone size={17} aria-hidden="true" /><a href="tel:+85523888404">+855 23 888 404</a></li>
            <li><Mail size={17} aria-hidden="true" /><a href="mailto:contact@cafearoma-kh.com">contact@cafearoma-kh.com</a></li>
          </ul>
        </section>
      </div>
      <div className="footer-bottom">
        <p>© {new Date().getFullYear()} Coffee-404. {t('All rights reserved.')}</p>
        <p className="made-with">{t('Made with')} <Heart size={14} aria-label={t('love')} /> {t('in Phnom Penh')}</p>
      </div>
    </footer>
  );
};

export default Footer;
