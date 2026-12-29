import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { translate } from '../i18n/translations';

const STORAGE_KEY = 'coffeeweb-language';
const LanguageContext = createContext(null);

const getInitialLanguage = () => {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === 'en' || saved === 'km' ? saved : 'km';
  } catch {
    return 'km';
  }
};

export const LanguageProvider = ({ children }) => {
  const [language, setLanguageState] = useState(getInitialLanguage);

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dataset.language = language;
    try { localStorage.setItem(STORAGE_KEY, language); } catch { /* storage can be unavailable in private browsing */ }

    const localizeNode = (node) => {
      if (node.nodeType === Node.TEXT_NODE) {
        const value = node.nodeValue || '';
        const content = value.trim();
        if (!content) return;
        const localized = translate(language, content);
        if (localized !== content) node.nodeValue = value.replace(content, localized);
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        if (node instanceof HTMLInputElement || node instanceof HTMLTextAreaElement) {
          const normalized = node.value.replace(/[\u17e0-\u17e9]/g, (digit) => String(digit.charCodeAt(0) - 0x17e0));
          if (normalized !== node.value) node.value = normalized;
        }
        for (const attribute of ['placeholder', 'aria-label', 'title']) {
          const value = node.getAttribute(attribute);
          if (value) {
            const localized = translate(language, value);
            if (localized !== value) node.setAttribute(attribute, localized);
          }
        }
        node.childNodes.forEach(localizeNode);
      }
    };
    localizeNode(document.body);
    const normalizeInput = (event) => {
      const target = event.target;
      if (!(target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement)) return;
      const normalized = target.value.replace(/[\u17e0-\u17e9]/g, (digit) => String(digit.charCodeAt(0) - 0x17e0));
      if (normalized !== target.value) {
        const start = target.selectionStart;
        const end = target.selectionEnd;
        target.value = normalized;
        if (start != null && end != null) target.setSelectionRange(start, end);
        target.dispatchEvent(new Event('input', { bubbles: true }));
      }
    };
    document.addEventListener('input', normalizeInput, true);
    const observer = new MutationObserver((records) => {
      for (const record of records) {
        if (record.type === 'characterData') localizeNode(record.target);
        record.addedNodes?.forEach(localizeNode);
        if (record.type === 'attributes') localizeNode(record.target);
      }
    });
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['placeholder', 'aria-label', 'title'] });
    return () => {
      observer.disconnect();
      document.removeEventListener('input', normalizeInput, true);
    };
  }, [language]);

  const setLanguage = useCallback((nextLanguage) => {
    if (nextLanguage === 'en' || nextLanguage === 'km') setLanguageState(nextLanguage);
  }, []);
  const t = useCallback((key, values) => translate(language, key, values), [language]);
  const value = useMemo(() => ({ language, setLanguage, t }), [language, setLanguage, t]);

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
};

export const useLanguage = () => {
  const context = useContext(LanguageContext);
  if (!context) throw new Error('useLanguage must be used inside LanguageProvider');
  return context;
};
