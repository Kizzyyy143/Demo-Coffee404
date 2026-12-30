// Khmer Modern Utility & Currency Formatter

export const KHR_RATE = 4100; // 1 USD = 4,100 KHR

// Format USD: $3.50
export const formatUSD = (usdAmount) => {
  const num = Number(usdAmount) || 0;
  const cents = Math.round((num + Number.EPSILON) * 100);
  return `$${(cents / 100).toFixed(2)}`;
};

// Format Khmer Riel with international digits.
export const formatKHR = (usdAmount) => {
  const khr = Math.round((Number(usdAmount) || 0) * KHR_RATE);
  return `${khr.toLocaleString('en-US', { useGrouping: true, maximumFractionDigits: 0 })} ៛`;
};

// Daily queue numbers always use international numerals and at least three digits.
export const formatQueueNumber = (queueNumber) => {
  const value = Number(queueNumber);
  if (!Number.isSafeInteger(value) || value < 0) return '';
  return String(value).padStart(3, '0');
};

export const formatQueueLabel = (queueNumber) => {
  const formatted = formatQueueNumber(queueNumber);
  return formatted ? `QUEUE NO: ${formatted}` : '';
};

// Dual format uses international digits for both currencies.
export const formatDualPrice = (usdAmount) => {
  return `${formatUSD(usdAmount)} • ${formatKHR(usdAmount)}`;
};

// Sugar level can be adjusted in 5% steps from 0% to 150%.
export const SUGAR_LEVELS = Array.from({ length: 31 }, (_, index) => {
  const value = index * 5;
  const percent = `${value}%`;
  const presetLabels = {
    0: 'No Sugar', 25: 'Quarter Sweet', 50: 'Half Sweet',
    70: 'Less Sweet', 100: 'Standard Sweet', 120: 'Extra Sweet',
    150: 'Max Sweet',
  };
  const labelEn = presetLabels[value] || 'Custom';
  return { percent, value, labelKm: percent, labelEn, desc: `${percent} sweetness` };
});

// Ice level options
export const ICE_LEVELS = [
  { id: 'regular', percent: '100%', labelKm: 'ទឹកកកធម្មតា', labelEn: 'Regular Ice' },
  { id: 'less', percent: '50%', labelKm: 'ទឹកកកតិច', labelEn: 'Less Ice' },
  { id: 'none', percent: '0%', labelKm: 'ឥតទឹកកក', labelEn: 'No Ice' },
];

// Beverage types
export const DRINK_TYPES = [
  { id: 'iced', labelKm: 'ទឹកកក', labelEn: 'Iced', icon: '❄️' },
  { id: 'hot', labelKm: 'ក្តៅ', labelEn: 'Hot', icon: '☕' },
  { id: 'frappe', labelKm: 'ក្រឡុក', labelEn: 'Frappe', icon: '🥤', extraPrice: 0.5 },
];

