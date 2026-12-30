import React, { useState, useEffect } from 'react';
import { Search, Filter, ShoppingBag } from 'lucide-react';
import Header from '../../components/Header';
import OrderTable from '../../components/OrderTable';
import { ordersAPI, productsAPI } from '../../services/api';
import { useLanguage } from '../../context/LanguageContext';
import { formatQueueNumber } from '../../services/khmerUtils';

const parseItem = (item) => {
  const match = item.product_name.match(/\((Small|Medium|Large), (\d{1,3}% sugar), (Iced|Hot|Frappe)\)$/i);
  return {
    product_id: item.product_id,
    quantity: item.quantity,
    size: match?.[1] || 'Medium',
    sugar: match?.[2] || '100%',
    beverage_type: match?.[3]?.toLowerCase() || 'iced',
  };
};

const Orders = () => {
  const { t } = useLanguage();
  const [orders, setOrders] = useState([]);
  const [statusFilter, setStatusFilter] = useState('All');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [products, setProducts] = useState([]);
  const [editingOrder, setEditingOrder] = useState(null);
  const [editItems, setEditItems] = useState([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const fetchOrders = async () => {
    try {
      const data = await ordersAPI.getAll();
      setOrders(data);
    } catch (err) {
      console.error('Failed to load orders', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchOrders();
    productsAPI.getAll().then(setProducts).catch(() => {});
  }, []);

  const handleUpdateStatus = async (orderId, newStatus) => {
    try {
      const reason = newStatus === 'Cancelled' ? window.prompt('Reason for cancelling this unpaid order:') : undefined;
      if (newStatus === 'Cancelled' && reason === null) return;
      await ordersAPI.updateStatus(orderId, { status: newStatus, reason: reason || undefined });
      fetchOrders();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update the order.');
    }
  };

  const openItemEditor = (order) => {
    setEditingOrder(order);
    setEditItems(order.items.map(parseItem));
    setError('');
  };

  const saveOrderItems = async (event) => {
    event.preventDefault();
    if (!editingOrder || editItems.length === 0) return;
    setSaving(true);
    setError('');
    try {
      await ordersAPI.updateItems(editingOrder.id, { items: editItems });
      setEditingOrder(null);
      await fetchOrders();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update order items.');
    } finally {
      setSaving(false);
    }
  };

  const filteredOrders = orders.filter((o) => {
    const matchesStatus = statusFilter === 'All' || o.status.toLowerCase() === statusFilter.toLowerCase();
    const matchesSearch =
      o.order_number.toLowerCase().includes(search.toLowerCase()) ||
      `${o.queue_number ?? ''} ${formatQueueNumber(o.queue_number)}`.includes(search.trim()) ||
      o.customer_name.toLowerCase().includes(search.toLowerCase());
    return matchesStatus && matchesSearch;
  });

  return (
    <div className="admin-page-content">
      <Header title="Orders Management" />

      <div className="admin-body">
        {error && <p className="auth-error-banner" role="alert">{error}</p>}
        <div className="admin-toolbar">
          <div className="admin-search-wrap">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search by order # or customer..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="filter-pill-group">
            {['All', 'Pending', 'Preparing', 'Ready', 'Completed', 'Cancelled'].map((st) => (
              <button
                key={st}
                className={`filter-pill ${statusFilter === st ? 'active' : ''}`}
                onClick={() => setStatusFilter(st)}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <div className="loading-spinner">Fetching live orders...</div>
        ) : (
          <OrderTable orders={filteredOrders} onUpdateStatus={handleUpdateStatus} onEditItems={openItemEditor} />
        )}
      </div>
      {editingOrder && <div className="modal-overlay" onClick={() => setEditingOrder(null)}><section className="admin-modal" onClick={(event) => event.stopPropagation()}>
        <div className="modal-header"><h2>Edit unpaid order</h2><button className="close-btn" type="button" onClick={() => setEditingOrder(null)} aria-label="Close">×</button></div>
        <form className="admin-form" onSubmit={saveOrderItems}>
          {editItems.map((item, index) => <div className="order-edit-row" key={`${editingOrder.id}-${index}`}>
            <label>Drink<select value={item.product_id} onChange={(event) => setEditItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, product_id: Number(event.target.value) } : row))} required>
              {products.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}
            </select></label>
            <label>Qty<input type="number" min="1" max="100" value={item.quantity} onChange={(event) => setEditItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, quantity: Number(event.target.value) } : row))} /></label>
            <label>{t('Size')}<select value={item.size} onChange={(event) => setEditItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, size: event.target.value } : row))}><option value="Small">{t('Small')}</option><option value="Medium">{t('Medium')}</option><option value="Large">{t('Large')}</option></select></label>
            <label>Sugar<select value={item.sugar} onChange={(event) => setEditItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, sugar: event.target.value } : row))}>{[0, 25, 50, 70, 100, 120, 150].map((value) => <option key={value} value={`${value}%`}>{value}%</option>)}</select></label>
            <label>Type<select value={item.beverage_type} onChange={(event) => setEditItems((current) => current.map((row, rowIndex) => rowIndex === index ? { ...row, beverage_type: event.target.value } : row))}><option value="iced">Iced</option><option value="hot">Hot</option><option value="frappe">Frappe</option></select></label>
            <button className="btn-secondary" type="button" onClick={() => setEditItems((current) => current.filter((_, rowIndex) => rowIndex !== index))} aria-label="Remove drink">Remove</button>
          </div>)}
          <button className="btn-secondary" type="button" disabled={!products.length} onClick={() => setEditItems((current) => [...current, { product_id: products[0].id, quantity: 1, size: 'Medium', sugar: '100%', beverage_type: 'iced' }])}>Add drink</button>
          <p className="text-muted">Prices and the order total are recalculated from the current product prices. Staff cannot add discounts.</p>
          <div className="modal-actions"><button className="btn-secondary" type="button" onClick={() => setEditingOrder(null)}>Cancel</button><button className="btn-primary" type="submit" disabled={saving || editItems.length === 0}>{saving ? 'Saving…' : 'Save order'}</button></div>
        </form>
      </section></div>}
    </div>
  );
};

export default Orders;

