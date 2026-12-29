import React, { useState, useEffect } from 'react';
import { Plus, Edit2, Trash2, Search, AlertTriangle, CheckCircle, Package, X, History, ChefHat, ArrowDownToLine, ArrowUpFromLine } from 'lucide-react';
import Header from '../../components/Header';
import { inventoryAPI, productsAPI } from '../../services/api';

const Inventory = () => {
  const [inventory, setInventory] = useState([]);
  const [search, setSearch] = useState('');
  const [showModal, setShowModal] = useState(false);
  const [editingItem, setEditingItem] = useState(null);
  const [movements, setMovements] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [products, setProducts] = useState([]);
  const [movementItem, setMovementItem] = useState(null);
  const [movementForm, setMovementForm] = useState({ movement_type: 'STOCK_IN', quantity: 1, reason: '' });
  const [recipeProduct, setRecipeProduct] = useState('');
  const [recipeRows, setRecipeRows] = useState([]);
  const [showRecipe, setShowRecipe] = useState(false);
  const [pageError, setPageError] = useState('');
  const [formData, setFormData] = useState({
    item_name: '',
    category: 'Beans',
    quantity: 10,
    unit: 'kg',
    min_threshold: 5,
    cost_per_unit: 10,
  });

  const fetchInventory = async () => {
    try {
      const [data, history, lowStock, menu] = await Promise.all([
        inventoryAPI.getAll(), inventoryAPI.getMovements(), inventoryAPI.getAlerts(), productsAPI.getAll(),
      ]);
      setInventory(data);
      setMovements(history);
      setAlerts(lowStock);
      setProducts(menu);
    } catch (err) {
      console.error('Failed to load inventory', err);
      setPageError(err.response?.data?.detail || 'Could not load inventory data.');
    }
  };

  const openMovement = (item, movement_type) => {
    setMovementItem(item);
    setMovementForm({ movement_type, quantity: movement_type === 'ADJUSTMENT' ? item.quantity : 1, reason: '' });
  };

  const saveMovement = async (event) => {
    event.preventDefault();
    if (!movementItem) return;
    try {
      await inventoryAPI.createMovement(movementItem.id, { ...movementForm, quantity: Number(movementForm.quantity) });
      setMovementItem(null);
      await fetchInventory();
    } catch (err) { setPageError(err.response?.data?.detail || 'Could not save stock movement.'); }
  };

  const openRecipe = async () => {
    const productId = recipeProduct || products[0]?.id;
    if (!productId) return;
    setRecipeProduct(String(productId));
    try {
      const existing = await inventoryAPI.getRecipe(productId);
      setRecipeRows(existing.map((row) => ({ inventory_id: row.inventory_id, quantity_required: row.quantity_required })));
      setShowRecipe(true);
    } catch (err) { setPageError(err.response?.data?.detail || 'Could not load recipe.'); }
  };

  const changeRecipeProduct = async (productId) => {
    setRecipeProduct(productId);
    try {
      const existing = await inventoryAPI.getRecipe(productId);
      setRecipeRows(existing.map((row) => ({ inventory_id: row.inventory_id, quantity_required: row.quantity_required })));
    } catch { setRecipeRows([]); }
  };

  const saveRecipe = async (event) => {
    event.preventDefault();
    try {
      await inventoryAPI.updateRecipe(Number(recipeProduct), recipeRows.map((row) => ({ inventory_id: Number(row.inventory_id), quantity_required: Number(row.quantity_required) })));
      setShowRecipe(false);
      await fetchInventory();
    } catch (err) { setPageError(err.response?.data?.detail || 'Could not save product recipe.'); }
  };

  useEffect(() => {
    fetchInventory();
  }, []);

  const handleOpenAdd = () => {
    setEditingItem(null);
    setFormData({
      item_name: '',
      category: 'Beans',
      quantity: 10,
      unit: 'kg',
      min_threshold: 5,
      cost_per_unit: 10,
    });
    setShowModal(true);
  };

  const handleOpenEdit = (item) => {
    setEditingItem(item);
    setFormData({
      item_name: item.item_name,
      category: item.category || 'Beans',
      quantity: item.quantity,
      unit: item.unit || 'kg',
      min_threshold: item.min_threshold,
      cost_per_unit: item.cost_per_unit || 0,
    });
    setShowModal(true);
  };

  const handleDelete = async (id) => {
    if (window.confirm('Delete inventory item?')) {
      try {
        await inventoryAPI.delete(id);
        fetchInventory();
      } catch (err) {
        console.error('Failed to delete item', err);
      }
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        ...formData,
        quantity: parseFloat(formData.quantity),
        min_threshold: parseFloat(formData.min_threshold),
        cost_per_unit: parseFloat(formData.cost_per_unit),
      };

      if (editingItem) {
        await inventoryAPI.update(editingItem.id, payload);
      } else {
        await inventoryAPI.create(payload);
      }
      setShowModal(false);
      fetchInventory();
    } catch (err) {
      console.error('Failed to save inventory item', err);
    }
  };

  const filtered = inventory.filter((item) =>
    item.item_name.toLowerCase().includes(search.toLowerCase()) ||
    item.category.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="admin-page-content">
      <Header title="Raw Ingredients & Inventory" />

      <div className="admin-body">
        {pageError && <div className="auth-error-banner" role="alert">{pageError}</div>}
        {alerts.length > 0 && <section className="inventory-alert-panel"><AlertTriangle size={18} /><div><strong>{alerts.length} low-stock item{alerts.length === 1 ? '' : 's'}</strong><span>{alerts.map((row) => `${row.item_name}${row.out_of_stock ? ' (out of stock)' : ''}`).join(' · ')}</span></div></section>}
        <div className="admin-toolbar">
          <div className="admin-search-wrap">
            <Search size={18} />
            <input
              type="text"
              placeholder="Search coffee beans, milks, syrups..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="inventory-toolbar-actions"><button className="btn-secondary" onClick={openRecipe} disabled={!products.length}><ChefHat size={17} /> Manage recipes</button><button className="btn-primary" onClick={handleOpenAdd}><Plus size={18} /> Add Stock Item</button></div>
        </div>

        <div className="table-responsive">
          <table className="custom-table">
            <thead>
              <tr>
                <th>Item Name</th>
                <th>Category</th>
                <th>Stock Level</th>
                <th>Unit Cost</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => {
                const isLow = item.quantity <= item.min_threshold;
                return (
                  <tr key={item.id} className={isLow ? 'row-alert' : ''}>
                    <td>
                      <div className="stock-title-cell">
                        <Package size={16} />
                        <strong>{item.item_name}</strong>
                      </div>
                    </td>
                    <td><span className="badge-category">{item.category}</span></td>
                    <td>
                      <strong>{item.quantity} {item.unit}</strong>
                      <span className="text-muted text-xs block">Min: {item.min_threshold} {item.unit}</span>
                    </td>
                    <td>${Number(item.cost_per_unit).toFixed(2)} / {item.unit}</td>
                    <td>
                      {item.quantity <= 0 ? (
                        <span className="stock-warning-badge"><AlertTriangle size={14} /> Out of stock</span>
                      ) : isLow ? (
                        <span className="stock-warning-badge">
                          <AlertTriangle size={14} /> Low Stock
                        </span>
                      ) : (
                        <span className="stock-ok-badge">
                          <CheckCircle size={14} /> Optimal
                        </span>
                      )}
                    </td>
                    <td>
                      <div className="table-actions">
                        <button onClick={() => openMovement(item, 'STOCK_IN')} className="btn-icon-edit" title="Stock in" aria-label={`Stock in ${item.item_name}`}><ArrowDownToLine size={15} /></button>
                        <button onClick={() => openMovement(item, 'STOCK_OUT')} className="btn-icon-edit" title="Stock out" aria-label={`Stock out ${item.item_name}`}><ArrowUpFromLine size={15} /></button>
                        <button onClick={() => openMovement(item, 'ADJUSTMENT')} className="btn-icon-edit" title="Adjust stock" aria-label={`Adjust ${item.item_name}`}><Edit2 size={15} /></button>
                        <button onClick={() => handleOpenEdit(item)} className="btn-icon-edit"><Edit2 size={15} /></button>
                        <button onClick={() => handleDelete(item.id)} className="btn-icon-del"><Trash2 size={15} /></button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <section className="panel-box inventory-history-panel"><div className="panel-header"><h2><History size={18} /> Stock movement history</h2></div><div className="table-responsive"><table className="custom-table"><thead><tr><th>When</th><th>Ingredient</th><th>Movement</th><th>Change</th><th>After</th><th>Actor</th><th>Reason / Order</th></tr></thead><tbody>{movements.map((row) => <tr key={row.id}><td>{new Date(row.created_at).toLocaleString('en-US')}</td><td>{row.inventory_name}</td><td>{row.movement_type.replaceAll('_', ' ')}</td><td className={row.quantity < 0 ? 'inventory-negative' : 'inventory-positive'}>{row.quantity > 0 ? '+' : ''}{Number(row.quantity).toLocaleString('en-US')} {row.unit}</td><td>{Number(row.quantity_after).toLocaleString('en-US')} {row.unit}</td><td>{row.actor_role || 'System'}{row.actor_user_id ? ` #${row.actor_user_id}` : ''}</td><td>{row.reason || (row.order_id ? `Order #${row.order_id}` : '—')}</td></tr>)}{!movements.length && <tr><td colSpan="7">No stock movements yet.</td></tr>}</tbody></table></div></section>
      </div>

      {showModal && (
        <div className="modal-overlay" onClick={() => setShowModal(false)}>
          <div className="admin-modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>{editingItem ? 'Edit Inventory Item' : 'New Inventory Item'}</h3>
              <button onClick={() => setShowModal(false)} className="close-btn"><X size={20} /></button>
            </div>
            <form onSubmit={handleSubmit} className="admin-form">
              <div className="form-group">
                <label>Item Name *</label>
                <input
                  type="text"
                  required
                  value={formData.item_name}
                  onChange={(e) => setFormData({ ...formData, item_name: e.target.value })}
                />
              </div>

              <div className="form-group-row">
                <div className="form-group">
                  <label>Category</label>
                  <select
                    value={formData.category}
                    onChange={(e) => setFormData({ ...formData, category: e.target.value })}
                  >
                    <option value="Beans">Beans & Roast</option>
                    <option value="Dairy">Dairy & Plant Milk</option>
                    <option value="Tea">Matcha & Tea</option>
                    <option value="Syrups">Flavor Syrups</option>
                    <option value="Packaging">Takeout & Cups</option>
                  </select>
                </div>
                <div className="form-group">
                  <label>Unit of Measure</label>
                  <input
                    type="text"
                    value={formData.unit}
                    onChange={(e) => setFormData({ ...formData, unit: e.target.value })}
                  />
                </div>
              </div>

              <div className="form-group-row">
                <div className="form-group">
                  <label>Current Quantity *</label>
                  <input
                    type="number"
                    step="0.1"
                    required
                    value={formData.quantity}
                    onChange={(e) => setFormData({ ...formData, quantity: e.target.value })}
                  />
                </div>
                <div className="form-group">
                  <label>Minimum Threshold *</label>
                  <input
                    type="number"
                    step="0.1"
                    required
                    value={formData.min_threshold}
                    onChange={(e) => setFormData({ ...formData, min_threshold: e.target.value })}
                  />
                </div>
              </div>

              <div className="form-group">
                <label>Cost Per Unit ($)</label>
                <input
                  type="number"
                  step="0.01"
                  value={formData.cost_per_unit}
                  onChange={(e) => setFormData({ ...formData, cost_per_unit: e.target.value })}
                />
              </div>

              <div className="modal-actions">
                <button type="button" className="btn-secondary" onClick={() => setShowModal(false)}>Cancel</button>
                <button type="submit" className="btn-primary">Save Stock</button>
              </div>
            </form>
          </div>
        </div>
      )}
      {movementItem && <div className="modal-overlay" onClick={() => setMovementItem(null)}><section className="admin-modal inventory-action-modal" onClick={(event) => event.stopPropagation()}><div className="modal-header"><h2>{movementForm.movement_type.replace('_', ' ')} · {movementItem.item_name}</h2><button type="button" className="close-btn" onClick={() => setMovementItem(null)}><X size={18} /></button></div><form className="admin-form" onSubmit={saveMovement}><label>{movementForm.movement_type === 'ADJUSTMENT' ? `Set actual stock (${movementItem.unit})` : `Quantity (${movementItem.unit})`}<input type="number" min="0" step="0.001" required value={movementForm.quantity} onChange={(event) => setMovementForm((value) => ({ ...value, quantity: event.target.value }))} /></label><label>Reason<input maxLength="500" value={movementForm.reason} onChange={(event) => setMovementForm((value) => ({ ...value, reason: event.target.value }))} placeholder="Optional note" /></label><div className="modal-actions"><button className="btn-secondary" type="button" onClick={() => setMovementItem(null)}>Cancel</button><button className="btn-primary" type="submit">Record movement</button></div></form></section></div>}
      {showRecipe && <div className="modal-overlay" onClick={() => setShowRecipe(false)}><section className="admin-modal recipe-editor-modal" onClick={(event) => event.stopPropagation()}><div className="modal-header"><h2>Product recipe</h2><button type="button" className="close-btn" onClick={() => setShowRecipe(false)}><X size={18} /></button></div><form className="admin-form" onSubmit={saveRecipe}><label>Menu product<select value={recipeProduct} onChange={(event) => changeRecipeProduct(event.target.value)}>{products.map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label><p className="text-muted">Quantities are consumed once for each product unit when its payment is confirmed.</p>{recipeRows.map((row, index) => <div className="recipe-editor-row" key={`${row.inventory_id}-${index}`}><select aria-label="Ingredient" value={row.inventory_id} onChange={(event) => setRecipeRows((current) => current.map((item, i) => i === index ? { ...item, inventory_id: Number(event.target.value) } : item))}>{inventory.map((item) => <option key={item.id} value={item.id}>{item.item_name} ({item.unit})</option>)}</select><input aria-label="Quantity per product" type="number" min="0.001" step="0.001" value={row.quantity_required} onChange={(event) => setRecipeRows((current) => current.map((item, i) => i === index ? { ...item, quantity_required: event.target.value } : item))} /><button type="button" className="btn-secondary" onClick={() => setRecipeRows((current) => current.filter((_, i) => i !== index))}>Remove</button></div>)}<button type="button" className="btn-secondary" disabled={!inventory.length} onClick={() => setRecipeRows((current) => [...current, { inventory_id: inventory[0].id, quantity_required: 1 }])}>Add ingredient</button><div className="modal-actions"><button className="btn-secondary" type="button" onClick={() => setShowRecipe(false)}>Cancel</button><button className="btn-primary" type="submit">Save recipe</button></div></form></section></div>}
    </div>
  );
};

export default Inventory;

