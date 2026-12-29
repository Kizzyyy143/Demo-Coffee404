import React from 'react';
import { SUGAR_LEVELS } from '../services/khmerUtils';

const SUGAR_DESCRIPTIONS = {
  '0%': 'No added sugar. Enjoy the natural flavor of your drink.',
  '25%': 'Light sweetness with a subtle hint of sugar.',
  '50%': 'Balanced sweetness for an easy everyday sip.',
  '70%': 'A little less sweet than our standard recipe.',
  '100%': 'Our standard sweetness, made fresh to order.',
  '120%': 'Extra sweet for a richer treat.',
};

const PercentSugar = ({ value = '100%', onChange = () => {}, compact = false, showDetails = true }) => {
  const currentLevel = SUGAR_LEVELS.find((level) => level.percent === value)
    || SUGAR_LEVELS.find((level) => level.percent === '100%')
    || SUGAR_LEVELS[0];

  if (!currentLevel) return null;
  const description = SUGAR_DESCRIPTIONS[currentLevel.percent]
    || `${currentLevel.percent} sweetness, made fresh to order.`;

  return (
    <section className={`khmer-sugar-component ${compact ? 'compact' : ''}`} aria-label="Choose sugar level">
      <div className="sugar-header-row">
        <div className="sugar-title-box">
          <div className="sugar-title-khmer">Sugar level <span className="sugar-title-en">Choose your sweetness</span></div>
          <span className="sugar-badge-active" aria-live="polite">{currentLevel.labelEn} · {currentLevel.percent}</span>
        </div>
      </div>

      <div className="sugar-range-wrap">
        <input
          className="sugar-range-input"
          type="range"
          min="0"
          max="150"
          step="5"
          value={currentLevel.value}
          onChange={(event) => onChange(`${event.target.value}%`)}
          aria-label={`Sugar level: ${currentLevel.percent}`}
        />
        <div className="sugar-range-labels" aria-hidden="true">
          <span>0%</span><span>50%</span><span>100%</span><span>150%</span>
        </div>
      </div>

      {showDetails && description && (
        <div className="sugar-desc-banner">
          <span>{description}</span>
        </div>
      )}
    </section>
  );
};

export default PercentSugar;
