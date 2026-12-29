import React, { useState } from 'react';
import { X, Plus, Minus, ShoppingBag } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { useLanguage } from '../context/LanguageContext';
import PercentSugar from './PercentSugar';
import { formatUSD, formatKHR, DRINK_TYPES } from '../services/khmerUtils';

const ProductModal = ({ product, onClose }) => {
  const { addToCart } = useCart();
  const { t } = useLanguage();
  const [quantity, setQuantity] = useState(1);
  const [size, setSize] = useState('Medium');
  const [sugar, setSugar] = useState('100%');
  const [tempType, setTempType] = useState('iced');
  const [useImageFallback, setUseImageFallback] = useState(false);
  if (!product) return null;

  const sizeMultipliers = { Small: -0.5, Medium: 0, Large: 0.75 };
  const unitPrice = Math.max(0, product.price + sizeMultipliers[size] + (tempType === 'frappe' ? 0.5 : 0));
  const finalPrice = unitPrice * quantity;
  const sizes = [
    { id: 'Small', note: '-$0.50' },
    { id: 'Medium', note: t('Regular') },
    { id: 'Large', note: '+$0.75' },
  ];

  const handleAddToCart = () => {
    addToCart({ ...product, price: unitPrice }, quantity, { size, sugar, tempType });
    onClose();
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-container" role="dialog" aria-modal="true" aria-label={t(product.name)} onClick={(event) => event.stopPropagation()}>
        <button className="modal-close" onClick={onClose} aria-label={t('Close')}><X size={20} /></button>
        <div className="modal-grid">
          <div className="modal-image-col">
            {product.image_url && !useImageFallback ? <img src={product.image_url} alt={t(product.name)} className="modal-img" onLoad={(event) => { const image = event.currentTarget; if (image.naturalWidth / image.naturalHeight > 1.4) setUseImageFallback(true); }} onError={(event) => { event.target.onerror = null; setUseImageFallback(true); }} /> : <div className="modal-placeholder" aria-label={t('Product image unavailable')} />}
          </div>
          <div className="modal-info-col">
            <span className="card-top-tag">{t('Specialty Coffee')}</span>
            <h2 className="modal-title-km">{t(product.name)}</h2>
            {product.description && <p className="modal-desc">{t(product.description)}</p>}
            <div className="modal-price-dual"><span className="price-usd">{formatUSD(unitPrice)}</span><span className="price-khr">({formatKHR(unitPrice)})</span></div>

            <div className="option-group-km">
              <label className="option-label-km">{t('Beverage Type')}</label>
              <div className="option-buttons">
                {DRINK_TYPES.map((type) => <button key={type.id} type="button" className={`btn-option-pill ${tempType === type.id ? 'active' : ''}`} onClick={() => setTempType(type.id)}>
                  <span>{t(type.labelEn)}</span>{type.extraPrice ? <span className="text-xs opacity-75"> +$0.50</span> : null}
                </button>)}
              </div>
            </div>

            <div className="option-group-km">
              <label className="option-label-km">{t('Cup Size')}</label>
              <div className="option-buttons">
                {sizes.map((option) => <button key={option.id} type="button" className={`btn-option-pill ${size === option.id ? 'active' : ''}`} onClick={() => setSize(option.id)}>
                  <span>{t(option.id)}</span><span className="text-xs opacity-75"> ({option.note})</span>
                </button>)}
              </div>
            </div>

            <PercentSugar value={sugar} onChange={setSugar} compact showDetails />
            <div className="modal-footer-action-km">
              <div className="quantity-control" aria-label={t('Quantity')}>
                <button type="button" onClick={() => setQuantity((current) => Math.max(1, current - 1))} className="btn-qty" aria-label={t('Decrease quantity')}><Minus size={16} /></button>
                <span className="qty-value">{quantity}</span>
                <button type="button" onClick={() => setQuantity((current) => current + 1)} className="btn-qty" aria-label={t('Increase quantity')}><Plus size={16} /></button>
              </div>
              <button type="button" className="btn-modal-add-km" onClick={handleAddToCart}><ShoppingBag size={18} aria-hidden="true" /><span>{t('Add to cart')} · {formatUSD(finalPrice)} ({formatKHR(finalPrice)})</span></button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ProductModal;
