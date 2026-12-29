import React, { useState, useEffect } from 'react';
import { BarChart3, TrendingUp, Download, Calendar, DollarSign, Printer } from 'lucide-react';
import Header from '../../components/Header';
import { reportsAPI } from '../../services/api';
import { formatUSD } from '../../services/khmerUtils';
import { expensesAPI } from '../../services/api';
import { useAuth } from '../../context/AuthContext';

const Reports = () => {
  const { user } = useAuth();
  const [period, setPeriod] = useState('month');
  const [dashboardData, setDashboardData] = useState(null);
  const [topProducts, setTopProducts] = useState([]);
  const [statusSummary, setStatusSummary] = useState({});
  const [financials, setFinancials] = useState(null);
  const [performance, setPerformance] = useState({ best_selling_products: [], least_selling_products: [], category_performance: [] });
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [expenses, setExpenses] = useState([]);
  const [expenseForm, setExpenseForm] = useState({ name: '', category: 'Supplies', amount: '', payment_method: 'Cash', notes: '' });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let isCurrentRequest = true;

    const fetchReports = async () => {
      setLoading(true);
      try {
        const dates = period === 'custom' && startDate && endDate ? { start_date: startDate, end_date: endDate } : {};
        const selectedPeriod = period === 'custom' ? 'all' : period;
        const [dash, top, sum, finance, products] = await Promise.all([
          reportsAPI.getDashboard(selectedPeriod, dates),
          reportsAPI.getTopProducts(selectedPeriod, dates),
          reportsAPI.getSalesSummary(selectedPeriod, dates),
          reportsAPI.getFinancials(selectedPeriod, dates),
          reportsAPI.getProductPerformance(selectedPeriod, dates),
        ]);
        if (!isCurrentRequest) return;
        setDashboardData(dash);
        setTopProducts(top);
        setStatusSummary(sum);
        setFinancials(finance);
        setPerformance(products);
        if (user?.role === 'ADMIN' || user?.role === 'SUPER_ADMIN') {
          setExpenses(await expensesAPI.getAll(dates));
        }
      } catch (err) {
        console.error('Failed to load reports', err);
      } finally {
        if (isCurrentRequest) setLoading(false);
      }
    };

    fetchReports();
    return () => {
      isCurrentRequest = false;
    };
  }, [period, startDate, endDate, user?.role]);

  const periodLabels = {
    day: '1 Day',
    week: '1 Week',
    month: '1 Month',
    year: '1 Year',
    custom: 'Custom range',
  };

  const handleExportExcel = async () => {
    try {
      const blob = await reportsAPI.exportExcel(period === 'custom' ? 'all' : period, period === 'custom' ? { start_date: startDate, end_date: endDate } : {});
      const href = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = href;
      link.download = 'coffeeweb-business-report.xlsx';
      link.click();
      URL.revokeObjectURL(href);
    } catch (err) { console.error('Could not export report', err); }
  };

  const handleAddExpense = async (event) => {
    event.preventDefault();
    try {
      const saved = await expensesAPI.create({ ...expenseForm, amount: Number(expenseForm.amount) });
      setExpenses((current) => [saved, ...current]);
      setExpenseForm({ name: '', category: 'Supplies', amount: '', payment_method: 'Cash', notes: '' });
      const dates = period === 'custom' && startDate && endDate ? { start_date: startDate, end_date: endDate } : {};
      setFinancials(await reportsAPI.getFinancials(period === 'custom' ? 'all' : period, dates));
    } catch (err) { console.error('Could not record expense', err); }
  };

  return (
    <div className="admin-page-content">
      <Header title="Business Intelligence & Reports" />

      <div className="admin-body">
        <div className="reports-top-bar">
          <div className="report-period-selector">
            <Calendar size={18} />
            <label htmlFor="report-period">Performance period</label>
            <select
              id="report-period"
              value={period}
              onChange={(event) => setPeriod(event.target.value)}
              aria-label="Report period"
            >
              {Object.entries(periodLabels).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </div>

          <div className="reports-export-actions"><button className="btn-secondary" onClick={handleExportExcel} disabled={loading || (period === 'custom' && (!startDate || !endDate))}><Download size={16} /> Export Excel</button><button className="btn-secondary" onClick={() => window.print()}><Printer size={16} /> Print / Save PDF</button></div>
        </div>
        {period === 'custom' && <div className="report-custom-range"><label>From<input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label><label>To<input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label></div>}

        <div className="reports-grid">
          <div className="report-card financial-summary-card">
            <div className="report-card-title-row"><span className="report-heading-icon"><DollarSign size={18} aria-hidden="true" /></span><h3>Financial summary</h3></div>
            <div className="breakdown-stat-rows">
              <div className="stat-subrow"><span>Gross sales</span><strong>{formatUSD(financials?.gross_sales || 0)}</strong></div>
              <div className="stat-subrow"><span>Total refunds</span><strong>{formatUSD(financials?.total_refunds || 0)}</strong></div>
              <div className="stat-subrow"><span>Total reversals</span><strong>{formatUSD(financials?.total_reversals || 0)}</strong></div>
              <div className="stat-subrow"><span>Net sales</span><strong>{formatUSD(financials?.net_sales || 0)}</strong></div>
              <div className="stat-subrow"><span>Discounts</span><strong>{formatUSD(financials?.discount_total || 0)}</strong></div>
              <div className="stat-subrow"><span>Cost of goods sold</span><strong>{formatUSD(financials?.cost_of_goods_sold || 0)}</strong></div>
              <div className="stat-subrow"><span>Operating expenses</span><strong>{formatUSD(financials?.operating_expenses || 0)}</strong></div>
              <div className="stat-subrow"><span>Total expenses</span><strong>{formatUSD(financials?.total_expenses || 0)}</strong></div>
              <div className="stat-subrow"><span>Estimated profit</span><strong>{formatUSD(financials?.estimated_profit || 0)}</strong></div>
            </div>
            <p className="report-helper-note">Refunds and reversals remain separate transactions. Expenses combine recipe-based ingredient cost and recorded operating expenses.</p>
          </div>
          {/* Revenue Breakdown */}
          <div className="report-card">
            <div className="report-card-title-row"><span className="report-heading-icon"><TrendingUp size={18} aria-hidden="true" /></span><h3>Revenue Performance</h3></div>
            <div className="revenue-large-display">
              <span className="big-amount">
                {formatUSD(dashboardData?.total_sales || 0)}
              </span>
              <span className="text-muted text-sm block">Net settled sales after refunds and reversals</span>
            </div>

            <div className="breakdown-stat-rows">
              <div className="stat-subrow">
                <span>Average Order Value:</span>
                <strong>
                  {dashboardData?.revenue_order_count
                    ? formatUSD(dashboardData.total_sales / dashboardData.revenue_order_count)
                    : formatUSD(0)}
                </strong>
              </div>
              <div className="stat-subrow">
                <span>Active Customer Accounts:</span>
                <strong>{dashboardData?.total_customers || 0}</strong>
              </div>
            </div>
          </div>

          {/* Orders by Status */}
          <div className="report-card">
            <div className="report-card-title-row"><span className="report-heading-icon"><BarChart3 size={18} aria-hidden="true" /></span><h3>Order Status Breakdown</h3></div>
            <div className="status-bars-list">
              {loading ? (
                <p className="text-muted text-sm">Loading report…</p>
              ) : Object.keys(statusSummary).length === 0 ? (
                <p className="text-muted text-sm">No orders yet.</p>
              ) : (
                Object.entries(statusSummary).map(([status, count]) => (
                  <div key={status} className="status-progress-item">
                    <div className="status-progress-labels">
                      <span>{status}</span>
                      <strong>{count} orders</strong>
                    </div>
                    <div className="progress-bar-bg">
                      <div
                        className="progress-bar-fill"
                        style={{
                          width: `${Math.min(100, (count / (dashboardData?.total_orders || 1)) * 100)}%`,
                        }}
                      ></div>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        <div className="panel-box top-sellers-panel">
          <div className="panel-header"><h3>Transaction history</h3></div>
          <div className="table-responsive"><table className="custom-table"><thead><tr><th>Transaction</th><th>Order</th><th>Type</th><th>Amount</th><th>Status</th><th>Actor</th><th>Time</th></tr></thead>
            <tbody>{(financials?.transactions || []).map((row) => <tr key={row.id}>
              <td className="font-mono">{row.transaction_id || `TXN-${row.id}`}</td><td>#{row.order_id}</td><td>{row.entry_type}</td><td>{formatUSD(row.amount)}</td><td>{row.status}</td><td>{row.actor_role || 'Unknown'}{row.actor_user_id ? ` #${row.actor_user_id}` : ''}</td><td>{new Date(row.created_at).toLocaleString('en-US')}</td>
            </tr>)}{financials && financials.transactions.length === 0 && <tr><td colSpan="7">No transactions in this period.</td></tr>}</tbody>
          </table></div>
        </div>

        <div className="reports-grid">
          <div className="panel-box top-sellers-panel">
            <div className="panel-header"><h3>Refund and reversal history</h3></div>
            <div className="table-responsive"><table className="custom-table"><thead><tr><th>Type</th><th>Transaction</th><th>Original payment</th><th>Order</th><th>Amount</th><th>Reason</th></tr></thead>
              <tbody>{[...(financials?.refund_history || []), ...(financials?.reversal_history || [])].map((row) => <tr key={row.id}>
                <td>{row.entry_type}</td><td className="font-mono">{row.transaction_id}</td><td>#{row.original_payment_id}</td><td>#{row.order_id}</td><td>{formatUSD(row.amount)}</td><td>{row.reason || '—'}</td>
              </tr>)}{financials && financials.refund_history.length + financials.reversal_history.length === 0 && <tr><td colSpan="6">No corrections in this period.</td></tr>}</tbody>
            </table></div>
          </div>
          <div className="panel-box top-sellers-panel">
            <div className="panel-header"><h3>Financial audit history</h3></div>
            <div className="table-responsive"><table className="custom-table"><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Order</th><th>Transaction</th><th>Amount</th><th>Reason</th></tr></thead>
              <tbody>{(financials?.audit_history || []).map((row) => <tr key={row.id}>
                <td>{new Date(row.timestamp).toLocaleString('en-US')}</td><td>{row.actor_username || (row.actor_user_id ? `User #${row.actor_user_id}` : 'Guest')} · {row.actor_role || 'Unknown'}</td><td>{row.action}</td><td>{row.order_id ? `#${row.order_id}` : '—'}</td><td className="font-mono">{row.transaction_id || '—'}</td><td>{row.amount == null ? '—' : formatUSD(row.amount)}</td><td>{row.reason || '—'}</td>
              </tr>)}{financials && financials.audit_history.length === 0 && <tr><td colSpan="7">No financial audit entries in this period.</td></tr>}</tbody>
            </table></div>
          </div>
        </div>
        <div className="reports-grid reports-product-analysis">
          <section className="panel-box"><div className="panel-header"><h3>Least-selling products</h3></div><div className="table-responsive"><table className="custom-table"><thead><tr><th>Product</th><th>Category</th><th>Units sold</th></tr></thead><tbody>{performance.least_selling_products.map((product) => <tr key={product.product_id}><td>{product.product_name}</td><td>{product.category}</td><td>{product.units_sold}</td></tr>)}{!performance.least_selling_products.length && <tr><td colSpan="3">No product sales in this period.</td></tr>}</tbody></table></div></section>
          <section className="panel-box"><div className="panel-header"><h3>Category performance</h3></div><div className="table-responsive"><table className="custom-table"><thead><tr><th>Category</th><th>Units sold</th><th>Gross revenue</th></tr></thead><tbody>{performance.category_performance.map((category) => <tr key={category.category}><td>{category.category}</td><td>{category.units_sold}</td><td>{formatUSD(category.gross_revenue)}</td></tr>)}{!performance.category_performance.length && <tr><td colSpan="3">No category sales in this period.</td></tr>}</tbody></table></div></section>
        </div>

        {(user?.role === 'ADMIN' || user?.role === 'SUPER_ADMIN') && <section className="panel-box operating-expenses-panel"><div className="panel-header"><h3>Operating expenses</h3></div><form className="expense-entry-form" onSubmit={handleAddExpense}><label>Expense name<input required minLength="2" value={expenseForm.name} onChange={(event) => setExpenseForm({ ...expenseForm, name: event.target.value })} /></label><label>Category<select value={expenseForm.category} onChange={(event) => setExpenseForm({ ...expenseForm, category: event.target.value })}><option>Supplies</option><option>Transport</option><option>Utilities</option><option>Maintenance</option><option>Other</option></select></label><label>Amount<input required min="0.01" step="0.01" type="number" value={expenseForm.amount} onChange={(event) => setExpenseForm({ ...expenseForm, amount: event.target.value })} /></label><label>Payment<select value={expenseForm.payment_method} onChange={(event) => setExpenseForm({ ...expenseForm, payment_method: event.target.value })}><option>Cash</option><option>Bank Transfer</option><option>Credit Card</option><option>Mobile Banking</option><option>KHQR</option></select></label><button className="btn-primary" type="submit">Record expense</button></form><div className="table-responsive"><table className="custom-table"><thead><tr><th>Date</th><th>Expense</th><th>Category</th><th>Payment</th><th>Amount</th><th>Staff</th></tr></thead><tbody>{expenses.map((expense) => <tr key={expense.id}><td>{new Date(expense.created_at).toLocaleString('en-US')}</td><td>{expense.name}</td><td>{expense.category}</td><td>{expense.payment_method}</td><td>{formatUSD(expense.amount)}</td><td>{expense.actor_role || 'Admin'}</td></tr>)}{!expenses.length && <tr><td colSpan="6">No operating expenses for this period.</td></tr>}</tbody></table></div></section>}

        {/* Top Products Table */}
        <div className="panel-box top-sellers-panel">
          <div className="panel-header">
            <h3>Best Selling Beverages & Food</h3>
          </div>
          <div className="table-responsive">
            <table className="custom-table">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Product</th>
                  <th>Units Sold</th>
                  <th>Total Gross Revenue</th>
                </tr>
              </thead>
              <tbody>
                {topProducts.map((prod, idx) => (
                  <tr key={idx}>
                    <td className="font-semibold">#{idx + 1}</td>
                    <td>{prod.product_name}</td>
                    <td>{prod.total_sold} cups</td>
                    <td className="font-semibold text-emerald-600">
                      {formatUSD(prod.total_revenue)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};

export default Reports;

