import React from 'react';
import { SUGAR_LEVELS } from '../services/khmerUtils';
import { Heart, Sparkles } from 'lucide-react';

const SUGAR_DESCRIPTIONS = {
  '0%': 'No added sugar. Enjoy the natural flavor of your drink.',
  '25%': 'Light sweetness with a subtle hint of sugar.',
  '50%': 'Balanced sweetness for an easy everyday sip.',
  '70%': 'A little less sweet than our standard recipe.',
  '100%': 'Our standard sweetness, made fresh to order.',
  '120%': 'Extra sweet for a richer treat.',
};

const getSugarCubes = (percent) => {
  const amount = Number.parseInt(percent, 10);
  return Math.max(0, Math.min(5, Math.round(amount / 30)));
};

const PercentSugar = ({ value = '100%', onChange = () => {}, compact = false, showDetails = true }) => {
  const currentLevel = SUGAR_LEVELS.find((level) => level.percent === value)
    || SUGAR_LEVELS.find((level) => level.percent === '100%')
    || SUGAR_LEVELS[0];

  if (!currentLevel) return null;
  const cubes = getSugarCubes(currentLevel.percent);
  const description = SUGAR_DESCRIPTIONS[currentLevel.percent]
    || `${currentLevel.percent} sweetness, made fresh to order.`;

  return (
    <section className={`khmer-sugar-component ${compact ? 'compact' : ''}`} aria-label="Choose sugar level">
      <div className="sugar-header-row">
        <div className="sugar-title-box">
          <div className="sugar-title-khmer">Sugar level <span className="sugar-title-en">Choose your sweetness</span></div>
          <span className="sugar-badge-active" aria-live="polite">{currentLevel.labelEn} · {currentLevel.percent}</span>
        </div>

        <div className="sugar-cubes-indicator" aria-label={`${cubes} out of 5 sweetness indicators`}>
          {[1, 2, 3, 4, 5].map((index) => (
            <span key={index} aria-hidden="true" className={`sugar-cube ${index <= cubes ? 'filled' : 'empty'}`}>■</span>
          ))}
          {cubes === 0 && <span className="no-sugar-tag"><Heart size={12} aria-hidden="true" /> No added sugar</span>}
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
          <Sparkles size={14} aria-hidden="true" />
          <span>{description}</span>
        </div>
      )}
    </section>
  );
};

export default PercentSugar;
