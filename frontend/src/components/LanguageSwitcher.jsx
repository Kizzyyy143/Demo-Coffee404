import React from 'react';
import { Languages } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';

const LanguageSwitcher = ({ compact = false }) => {
  const { language, setLanguage, t } = useLanguage();
  return (
    <label className={`language-switcher${compact ? ' compact' : ''}`}>
      <Languages size={16} aria-hidden="true" />
      <span className="language-switcher-label">{compact ? t('Language') : t('Choose language')}</span>
      <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label={t('Choose language')}>
        <option value="km">ភាសាខ្មែរ</option>
        <option value="en">English</option>
      </select>
    </label>
  );
};

export default LanguageSwitcher;
