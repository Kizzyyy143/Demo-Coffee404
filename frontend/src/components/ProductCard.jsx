import React, { useState } from 'react';
import { Plus, Eye, Coffee } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { useLanguage } from '../context/LanguageContext';
import { formatUSD, formatKHR } from '../services/khmerUtils';

const ProductCard = ({ product, onSelect }) => {
  const { addToCart } = useCart();
  const { t } = useLanguage();
  const [useImageFallback, setUseImageFallback] = useState(false);

  const handleQuickAdd = (event) => {
    event.stopPropagation();
    addToCart(product, 1, { size: 'Medium', sugar: '100%', temp: 'Iced' });
  };

  return (
    <div className="product-card" onClick={() => onSelect?.(product)}>
      <div className="product-card-image-wrap">
        <span className="card-top-tag">{t('Specialty Coffee')}</span>
        {product.image_url && !useImageFallback ? <img src={product.image_url} alt={t(product.name)} className="product-card-img" onLoad={(event) => { const image = event.currentTarget; if (image.naturalWidth / image.naturalHeight > 1.4) setUseImageFallback(true); }} onError={(event) => { event.target.onerror = null; setUseImageFallback(true); }} /> : <div className="product-placeholder"><Coffee size={40} /></div>}
        <button className="quick-view-btn" onClick={(event) => { event.stopPropagation(); onSelect?.(product); }} title={t('Quick view')} aria-label={t('Quick view')}><Eye size={18} /></button>
      </div>
      <div className="product-card-content">
        <h3 className="product-card-title">{t(product.name)}</h3>
        <p className="product-card-desc">{t(product.description || '')}</p>
        <div className="product-card-footer">
          <div className="dual-price-display"><span className="price-usd">{formatUSD(product.price)}</span><span className="price-khr">{formatKHR(product.price)}</span></div>
          <button className="btn-add-cart-km" onClick={handleQuickAdd} title={t('Add to cart')}><Plus size={16} /><span>{t('Add to cart')}</span></button>
        </div>
      </div>
    </div>
  );
};

export default ProductCard;
