import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Banknote, CheckCircle2, Clock3, Printer, QrCode, Search, ShoppingBag, Trash2 } from 'lucide-react';
import Header from '../../components/Header';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { categoriesAPI, ordersAPI, paymentsAPI, productsAPI } from '../../services/api';
import { formatUSD, formatQueueNumber, formatQueueLabel } from '../../services/khmerUtils';

const blankQuote = { subtotal_amount: 0, discount_amount: 0, tax_amount: 0, service_charge_amount: 0, total_amount: 0 };
const newLine = (product_id) => ({ product_id, quantity: 1, size: 'Medium', sugar: '100%', beverage_type: 'iced', extras: [] });
const extraPrices = { 'extra espresso': 0.75, 'oat milk': 0.5, pearls: 0.75, vanilla: 0.5 };

export default function POS() {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [cart, setCart] = useState([]);
  const [categoryId, setCategoryId] = useState('all');
  const [search, setSearch] = useState('');
  const [discountCode, setDiscountCode] = useState('');
  const [quote, setQuote] = useState(blankQuote);
  const [paymentMethod, setPaymentMethod] = useState('Cash');
  const [cashTendered, setCashTendered] = useState('');
  const [orders, setOrders] = useState([]);
  const [historySearch, setHistorySearch] = useState('');
  const [receipt, setReceipt] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const isManager = ['ADMIN', 'SUPER_ADMIN'].includes(user?.role);

  const reloadOrders = useCallback(async () => {
    try { setOrders(await ordersAPI.getAll()); } catch { /* quote and payment errors are shown in the working area */ }
  }, []);

  useEffect(() => {
    Promise.all([productsAPI.getAll(), categoriesAPI.getAll()]).then(([p, c]) => {
      setProducts(p.filter((product) => product.is_available !== false));
      setCategories(c);
    }).catch((err) => setError(err.response?.data?.detail || t('Could not load the POS catalog.'))).finally(() => setLoading(false));
    reloadOrders();
  }, [reloadOrders, t]);

  useEffect(() => {
    if (!cart.length) { setQuote(blankQuote); return; }
    let live = true;
    const timer = setTimeout(() => ordersAPI.quotePOS({ items: cart, discount_code: isManager ? (discountCode.trim() || null) : null })
      .then((data) => { if (live) { setQuote(data); setError(''); } })
      .catch((err) => { if (live) setError(err.response?.data?.detail || t('Could not calculate this order.')); }), 160);
    return () => { live = false; clearTimeout(timer); };
  }, [cart, discountCode, isManager, t]);

  const visibleProducts = useMemo(() => products.filter((p) => {
    const matchesCategory = categoryId === 'all' || String(p.category_id) === categoryId;
    return matchesCategory && `${p.name} ${p.description || ''}`.toLowerCase().includes(search.toLowerCase());
  }), [products, categoryId, search]);
  const visibleOrders = useMemo(() => orders.filter((order) => `${order.order_number} ${order.queue_number ?? ''} ${formatQueueNumber(order.queue_number)} ${order.customer_name}`.toLowerCase().includes(historySearch.toLowerCase())).slice(0, 15), [orders, historySearch]);
  const changeDue = Math.max(0, Number(cashTendered || 0) - Number(quote.total_amount || 0));

  const printReceipt = (paperWidth) => {
    document.documentElement.dataset.receiptPaper = paperWidth;
    let timeoutId;
    const clearPaperChoice = () => {
      delete document.documentElement.dataset.receiptPaper;
      window.clearTimeout(timeoutId);
      window.removeEventListener('afterprint', clearPaperChoice);
    };
    window.addEventListener('afterprint', clearPaperChoice, { once: true });
    timeoutId = window.setTimeout(clearPaperChoice, 30000);
    window.print();
  };

  const addProduct = (product) => setCart((current) => {
    const match = current.findIndex((line) => line.product_id === product.id && line.size === 'Medium' && line.beverage_type === 'iced' && line.extras.length === 0);
    if (match < 0) return [...current, newLine(product.id)];
    return current.map((line, index) => index === match ? { ...line, quantity: Math.min(100, line.quantity + 1) } : line);
  });
  const patchLine = (index, patch) => setCart((current) => current.map((line, i) => i === index ? { ...line, ...patch } : line));

  const finishSale = async () => {
    if (!cart.length || saving) return;
    if (paymentMethod === 'Cash' && Number(cashTendered) < Number(quote.total_amount)) {
      setError(t('Cash received must cover the order total.')); return;
    }
    setSaving(true); setError('');
    try {
      const created = await ordersAPI.create({
        customer_name: t('Walk-in customer'), payment_method: paymentMethod, sales_channel: 'pos',
        discount_code: isManager ? (discountCode.trim() || null) : null,
        notes: t('POS sale recorded by {name}', { name: user?.full_name || user?.username || '' }), items: cart,
      });
      const payment = await paymentsAPI.collect({ order_id: created.id, payment_method: paymentMethod });
      setReceipt({ ...created, payment_method: paymentMethod, payment_status: payment.status === 'Completed' ? 'Paid' : payment.status, cashier_name: user?.full_name || user?.username || t('Cashier'), cash_change: Math.max(0, Number(cashTendered || 0) - created.total_amount) });
      setCart([]); setDiscountCode(''); setCashTendered(''); await reloadOrders();
    } catch (err) {
      setError(err.response?.data?.detail || t('Sale was not completed. Check order history before retrying.'));
      await reloadOrders();
    } finally { setSaving(false); }
  };

  if (receipt) return <div className="admin-page-content pos-page"><Header title="Point of Sale" /><main className="pos-receipt-wrap">
    <section className="pos-receipt">
      <div className="pos-receipt-heading"><CheckCircle2 size={32} /><p className="checkout-eyebrow">COFFEE-404</p><h2>{t('Sale complete')}</h2></div>
      <div className="pos-receipt-meta"><span>{t('Queue number')}</span><strong className="pos-queue-number">{receipt.queue_number != null ? formatQueueLabel(receipt.queue_number) : '—'}</strong><span>{t('Order number')}</span><strong>{receipt.order_number}</strong><span>{t('Order time')}</span><strong>{new Date(receipt.created_at).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Phnom_Penh' })}</strong><span>{t('Cashier')}</span><strong>{receipt.cashier_name}</strong><span>{t('Payment method')}</span><strong>{t(receipt.payment_method)}</strong><span>{t('Payment status')}</span><strong>{t(receipt.payment_status)}</strong></div>
      <div className="pos-receipt-items">{receipt.items?.map((item) => <div key={item.id}><span>{item.quantity} × {t(item.product_name)}</span><strong>{formatUSD(item.subtotal)}</strong></div>)}</div>
      <div className="pos-receipt-total"><span>{t('Subtotal')}</span><strong>{formatUSD(receipt.subtotal_amount)}</strong>{receipt.discount_amount > 0 && <><span>{t('Discount')}</span><strong>−{formatUSD(receipt.discount_amount)}</strong></>}<span>{t('Tax')}</span><strong>{formatUSD(receipt.tax_amount)}</strong><span>{t('Service charge')}</span><strong>{formatUSD(receipt.service_charge_amount)}</strong><b>{t('Grand total')}</b><b>{formatUSD(receipt.total_amount)}</b></div>
      {receipt.payment_method === 'Cash' && <p className="pos-change-line">{t('Change due')}: <strong>{formatUSD(receipt.cash_change || 0)}</strong></p>}
      <div className="pos-receipt-actions"><button className="btn-secondary" onClick={() => printReceipt('58')}><Printer size={17} /> {t('Print 58mm')}</button><button className="btn-secondary" onClick={() => printReceipt('80')}><Printer size={17} /> {t('Print 80mm / Save PDF')}</button><button className="btn-primary" onClick={() => setReceipt(null)}>{t('New sale')}</button></div>
    </section>
  </main></div>;

  return <div className="admin-page-content pos-page"><Header title="Point of Sale" /><div className="admin-body">
    {error && <div className="auth-error-banner" role="alert">{error}</div>}
    <div className="pos-layout">
      <section className="pos-catalog panel-box"><div className="pos-catalog-toolbar"><label className="pos-search"><Search size={18} /><input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t('Search products...')} /></label><select aria-label={t('Filter category')} value={categoryId} onChange={(e) => setCategoryId(e.target.value)}><option value="all">{t('All categories')}</option>{categories.map((c) => <option key={c.id} value={String(c.id)}>{t(c.name)}</option>)}</select></div>
        {loading ? <div className="loading-spinner">{t('Loading products...')}</div> : <div className="pos-product-grid">{visibleProducts.map((product) => <button type="button" className="pos-product-card" key={product.id} onClick={() => addProduct(product)}><span className="pos-product-image">{product.image_url ? <img src={product.image_url} alt="" loading="lazy" /> : <ShoppingBag size={24} />}</span><span className="pos-product-info"><small>{t(categories.find((c) => c.id === product.category_id)?.name || 'Coffee')}</small><strong>{t(product.name)}</strong><b>{formatUSD(product.price)}</b></span></button>)}</div>}
      </section>
      <section className="pos-checkout panel-box"><div className="pos-section-heading"><div><p className="eyebrow">{t('COUNTER SALE')}</p><h2>{t('Current order')}</h2></div><span className="pos-item-count">{cart.reduce((sum, line) => sum + line.quantity, 0)} {t('items')}</span></div>
        {!cart.length ? <div className="pos-empty-cart">{t('Choose a product to start an order.')}</div> : <div className="pos-cart-lines">{cart.map((line, index) => { const product = products.find((item) => item.id === line.product_id); const unitPrice = Number(product?.price || 0) + ({Small: -0.5, Medium: 0, Large: 0.75}[line.size] || 0) + (line.beverage_type === 'frappe' ? 0.5 : 0) + line.extras.reduce((sum, extra) => sum + (extraPrices[extra] || 0), 0); return <article className="pos-cart-line" key={`${line.product_id}-${index}`}><div className="pos-line-top"><strong>{t(product?.name || 'Product')}</strong><button type="button" className="pos-remove" onClick={() => setCart((c) => c.filter((_, i) => i !== index))} aria-label={t('Remove item')}><Trash2 size={16} /></button></div><div className="pos-line-options"><label>{t('Size')}<select value={line.size} onChange={(e) => patchLine(index, { size: e.target.value })}><option value="Small">{t('Small')}</option><option value="Medium">{t('Medium')}</option><option value="Large">{t('Large')}</option></select></label><label>{t('Beverage')}<select value={line.beverage_type} onChange={(e) => patchLine(index, { beverage_type: e.target.value })}><option value="iced">{t('Iced')}</option><option value="hot">{t('Hot')}</option><option value="frappe">{t('Frappe')}</option></select></label><label>{t('Sugar')}<select value={line.sugar} onChange={(e) => patchLine(index, { sugar: e.target.value })}>{[0, 25, 50, 70, 100, 120, 150].map((v) => <option key={v} value={`${v}%`}>{v}%</option>)}</select></label></div><div className="pos-extra-options">{Object.entries(extraPrices).map(([extra, price]) => <label key={extra}><input type="checkbox" checked={line.extras.includes(extra)} onChange={(e) => patchLine(index, { extras: e.target.checked ? [...line.extras, extra] : line.extras.filter((value) => value !== extra) })} />{t(extra)} +{formatUSD(price)}</label>)}</div><div className="pos-line-bottom"><div className="pos-quantity"><button type="button" onClick={() => line.quantity <= 1 ? setCart((c) => c.filter((_, i) => i !== index)) : patchLine(index, { quantity: line.quantity - 1 })}>−</button><span>{line.quantity}</span><button type="button" onClick={() => patchLine(index, { quantity: Math.min(100, line.quantity + 1) })}>+</button></div><strong>{formatUSD(unitPrice * line.quantity)}</strong></div></article>; })}</div>}
        {isManager && <label className="pos-discount">{t('Authorized discount code')}<input value={discountCode} onChange={(e) => setDiscountCode(e.target.value.toUpperCase())} placeholder={t('Optional')} /></label>}
        <div className="pos-totals"><div><span>{t('Subtotal')}</span><strong>{formatUSD(quote.subtotal_amount)}</strong></div>{quote.discount_amount > 0 && <div><span>{t('Discount')}</span><strong>−{formatUSD(quote.discount_amount)}</strong></div>}<div><span>{t('Tax')}</span><strong>{formatUSD(quote.tax_amount)}</strong></div><div><span>{t('Service charge')}</span><strong>{formatUSD(quote.service_charge_amount)}</strong></div><div className="pos-grand-total"><span>{t('Grand total')}</span><strong>{formatUSD(quote.total_amount)}</strong></div></div>
        <div className="pos-payment-choices"><span>{t('Payment method')}</span><div><button type="button" className={paymentMethod === 'Cash' ? 'selected' : ''} onClick={() => setPaymentMethod('Cash')}><Banknote size={18} />{t('Cash')}</button><button type="button" className={paymentMethod === 'KHQR' ? 'selected' : ''} onClick={() => setPaymentMethod('KHQR')}><QrCode size={18} />{t('QR / KHQR')}</button>{['Credit Card', 'Mobile Banking', 'Bank Transfer'].map((method) => <button type="button" key={method} className={paymentMethod === method ? 'selected' : ''} onClick={() => setPaymentMethod(method)}><ShoppingBag size={18} />{t(method)}</button>)}</div></div>
        {paymentMethod === 'Cash' && <div className="pos-cash-row"><label>{t('Cash received')}<input type="number" min="0" step="0.01" value={cashTendered} onChange={(e) => setCashTendered(e.target.value)} /></label><div>{t('Change due')}<strong>{formatUSD(changeDue)}</strong></div></div>}
        {paymentMethod === 'KHQR' && <p className="pos-qr-note"><QrCode size={16} />{t('Confirm the customer’s QR payment was received before completing this sale.')}</p>}
        <button type="button" className="pos-charge-button" disabled={!cart.length || saving} onClick={finishSale}>{saving ? t('Processing payment...') : `${t('Charge customer')} · ${formatUSD(quote.total_amount)}`}</button>
      </section>
    </div>
    <section className="pos-history panel-box"><div className="pos-section-heading"><div><p className="eyebrow">{t('RECENT SALES')}</p><h2>{t('Order history')}</h2></div><label className="pos-search"><Search size={17} /><input value={historySearch} onChange={(e) => setHistorySearch(e.target.value)} placeholder={t('Search order number or cashier...')} /></label></div><div className="pos-history-list">{visibleOrders.map((order) => <div className="pos-history-row" key={order.id}><strong className="pos-history-queue">{order.queue_number != null ? formatQueueLabel(order.queue_number) : '—'}<small>{order.order_number}</small></strong><span>{order.customer_name}</span><span><Clock3 size={14} />{new Date(order.created_at).toLocaleString('en-US', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Phnom_Penh' })}</span><b>{formatUSD(order.total_amount)}</b><span className={`pos-status ${order.payment_status?.toLowerCase()}`}>{t(order.payment_status)}</span></div>)}</div></section>
  </div></div>;
}
