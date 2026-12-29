import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Trash2, Plus, Minus, ArrowRight, ArrowLeft, ShoppingBag } from 'lucide-react';
import { useCart } from '../context/CartContext';
import Discount from '../components/Discount';
import { formatUSD, formatKHR } from '../services/khmerUtils';
import { useLanguage } from '../context/LanguageContext';

const CartPage = () => {
  const { cartItems, removeFromCart, updateQuantity, clearCart, totalAmount, activePromo, setActivePromo } = useCart();
  const navigate = useNavigate();
  const { t } = useLanguage();

  const deliveryFee = totalAmount >= 15 || totalAmount === 0 ? 0 : 1.25;
  const discountAmount = activePromo ? (totalAmount * activePromo.discountPercent) / 100 : 0;
  const finalTotal = Math.max(0, totalAmount - discountAmount + deliveryFee);

  if (cartItems.length === 0) {
    return (
      <main className="cart-page-empty">
        <div className="empty-content">
          <span className="empty-cart-icon-wrap"><ShoppingBag size={34} aria-hidden="true" /></span>
          <h2>{t('Your cart is empty')}</h2>
          <p>{t('Explore the Coffee-404 menu and add something you love.')}</p>
          <Link to="/menu" className="btn-primary">{t('Browse the menu')}</Link>
        </div>
      </main>
    );
  }

  return (
    <main className="cart-page">
      <div className="cart-page-container">
        <header className="cart-header-title-bar">
          <h1 className="page-title">{t('Your cart')} <span className="cart-page-count">{cartItems.length} {t(cartItems.length === 1 ? 'item' : 'items')}</span></h1>
          <p className="text-muted text-sm">{t('Review your items before checkout.')}</p>
        </header>

        <div className="cart-layout-grid">
          <section className="cart-items-section" aria-label={t('Cart items')}>
            <div className="cart-items-table-header" aria-hidden="true">
              <span>{t('Item')}</span><span>{t('Price')}</span><span>{t('Quantity')}</span><span>{t('Total')}</span><span></span>
            </div>

            <div className="cart-items-rows">
              {cartItems.map((item, index) => (
                <article key={`${item.id}-${index}`} className="cart-row-item">
                  <div className="item-meta">
                    <img
                      src={item.image_url || '/images/coffee-1.png'}
                      alt={item.name}
                      className="item-thumb"
                      onError={(event) => { event.currentTarget.onerror = null; event.currentTarget.src = '/images/coffee-1.png'; }}
                    />
                    <div>
                      <h2 className="item-name">{item.name}</h2>
                      <span className="cart-item-specs-km">{item.size || 'Medium'} · {item.sugar || '100%'} sugar{item.tempType ? ` · ${item.tempType}` : ''}</span>
                    </div>
                  </div>

                  <div className="item-unit-price"><span>{formatUSD(item.price)}</span><span className="text-xs text-muted">{formatKHR(item.price)}</span></div>

                  <div className="item-qty-control" aria-label={`${t('Quantity')} ${t(item.name)}`}>
                    <button type="button" onClick={() => updateQuantity(index, item.quantity - 1)} className="btn-qty-mini" aria-label={`${t('Decrease quantity')} ${t(item.name)}`}><Minus size={14} /></button>
                    <span className="qty-val" aria-live="polite">{item.quantity}</span>
                    <button type="button" onClick={() => updateQuantity(index, item.quantity + 1)} className="btn-qty-mini" aria-label={`${t('Increase quantity')} ${t(item.name)}`}><Plus size={14} /></button>
                  </div>

                  <div className="item-line-total"><span>{formatUSD(item.price * item.quantity)}</span><span className="text-xs text-muted">{formatKHR(item.price * item.quantity)}</span></div>

                  <button type="button" onClick={() => removeFromCart(index)} className="btn-del-item" aria-label={`${t('Remove item')} ${t(item.name)}`} title={t('Remove item')}><Trash2 size={16} /></button>
                </article>
              ))}
            </div>

            <div className="cart-bottom-actions">
              <Link to="/menu" className="btn-continue-shopping"><ArrowLeft size={16} /><span>{t('Continue shopping')}</span></Link>
              <button type="button" onClick={clearCart} className="btn-clear-cart">{t('Clear cart')}</button>
            </div>

            <div className="cart-promo-wrap">
              <Discount onApplyPromo={setActivePromo} activeCode={activePromo?.code || ''} subtotal={totalAmount} />
            </div>
          </section>

          <aside className="cart-summary-section" aria-label={t('Order summary')}>
            <div className="summary-card">
              <h2>{t('Order summary')}</h2>
              <div className="summary-line"><span>{t('Subtotal')}</span><span>{formatUSD(totalAmount)} <small>{formatKHR(totalAmount)}</small></span></div>
              {activePromo && <div className="summary-line discount-line"><span>{activePromo.code} ({activePromo.discountPercent}% off)</span><span>-{formatUSD(discountAmount)}</span></div>}
              <div className="summary-line"><span>{t('Delivery')}</span><span>{deliveryFee === 0 ? t('Free') : `${formatUSD(deliveryFee)} (${formatKHR(deliveryFee)})`}</span></div>
              <div className="summary-divider" />
              <div className="summary-line total-line"><span>{t('Total due')}</span><span><strong>{formatUSD(finalTotal)}</strong><small>{formatKHR(finalTotal)}</small></span></div>
              <button type="button" className="btn-proceed-checkout" onClick={() => navigate('/checkout')}><span>{t('Proceed to checkout')}</span><ArrowRight size={18} /></button>
            </div>
          </aside>
        </div>
      </div>
    </main>
  );
};

export default CartPage;
