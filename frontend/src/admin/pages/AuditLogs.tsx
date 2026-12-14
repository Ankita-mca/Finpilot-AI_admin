import React, { useState, useMemo, useEffect, useCallback } from 'react'
import {
  ScrollText, Search, Download, ShieldCheck,
  Clock, Eye, CheckCircle2, AlertTriangle, RefreshCw, AlertCircle
} from 'lucide-react'
import AdminStatCard from '../components/AdminStatCard'
import AdminModal from '../components/AdminModal'
import AdminButton from '../components/AdminButton'
import AdminSelect from '../components/AdminSelect'
import AdminTableActionMenu from '../components/AdminTableActionMenu'
import { adminApi, type AuditLogRecord } from '../services/adminApi'

const CATEGORY_LABELS: Record<string, string> = {
  auth: 'Authentication',
  org: 'Organization Admin',
  organization: 'Organization Lifecycle',
  user: 'User Management',
  customer: 'Customers',
  invoice: 'Invoices',
  payment: 'Payments',
  allocation: 'Payment Allocations',
  product: 'Products',
  gst_rate: 'GST Rates',
  export: 'Data Exports',
  import: 'Data Imports',
  reconciliation: 'Reconciliation',
  reminder_job: 'Reminder Jobs',
  reminder_schedule: 'Reminder Schedules',
  reminder_step: 'Reminder Steps',
  reminder_setup: 'Reminder Setup',
  reminders: 'Reminder Controls',
  policy: 'Reminder Policies',
  template: 'Reminder Templates',
  platform: 'Platform Settings',
}

const csvEscape = (value: unknown): string =>
  `"${String(value ?? '').replace(/"/g, '""')}"`

const formatTimestamp = (iso: string): string => {
  const parsed = new Date(iso)
  return Number.isNaN(parsed.getTime()) ? iso : parsed.toLocaleString()
}

export default function AuditLogs() {
  const [logs, setLogs] = useState<AuditLogRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [actionCategory, setActionCategory] = useState<string>('all')
  const [selectedLog, setSelectedLog] = useState<AuditLogRecord | null>(null)
  const [toastMsg, setToastMsg] = useState<string | null>(null)

  const fetchLogs = useCallback(async (manual = false) => {
    if (manual) {
      setIsRefreshing(true)
    } else {
      setLoading(true)
    }
    setError(null)
    try {
      const data = await adminApi.getAuditLogs()
      setLogs(Array.isArray(data) ? data : [])
    } catch (err: any) {
      setError(err?.message || 'Failed to load audit logs from the server.')
    } finally {
      setLoading(false)
      setIsRefreshing(false)
    }
  }, [])

  useEffect(() => {
    fetchLogs()
  }, [fetchLogs])

  const totalEvents = logs.length
  const authEvents = logs.filter((l) => l.action.startsWith('auth.')).length
  const failedLogins = logs.filter((l) => l.action === 'auth.login_failed').length

  const categoryOptions = useMemo(() => {
    const prefixes = Array.from(
      new Set(logs.map((l) => l.action.split('.')[0]).filter(Boolean))
    ).sort()
    return [
      { value: 'all', label: `All Action Categories (${totalEvents})` },
      ...prefixes.map((prefix) => ({
        value: prefix,
        label: CATEGORY_LABELS[prefix] || prefix,
      })),
    ]
  }, [logs, totalEvents])

  const filteredLogs = useMemo(() => {
    return logs.filter((l) => {
      if (actionCategory !== 'all' && l.action.split('.')[0] !== actionCategory) return false
      if (!searchQuery.trim()) return true
      const q = searchQuery.toLowerCase().trim()
      return (
        l.actor.toLowerCase().includes(q) ||
        l.action.toLowerCase().includes(q) ||
        l.summary.toLowerCase().includes(q) ||
        (l.organization && l.organization.toLowerCase().includes(q)) ||
        l.entityType.toLowerCase().includes(q) ||
        l.entityId.toLowerCase().includes(q)
      )
    })
  }, [logs, actionCategory, searchQuery])

  const handleExportCsv = () => {
    const headers = ['Request ID', 'Timestamp', 'Actor', 'Role', 'Action', 'Target Org', 'Result', 'Summary']
    const rows = filteredLogs.map((l) => [
      l.requestId || '-',
      l.createdAt,
      l.actor,
      '-',
      l.action,
      l.organization || 'System',
      '-',
      l.summary,
    ])
    const csvContent = [
      headers.map(csvEscape).join(','),
      ...rows.map((row) => row.map(csvEscape).join(',')),
    ].join('\n')
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.setAttribute('href', url)
    link.setAttribute('download', `platform_audit_logs_${new Date().toISOString().slice(0, 10)}.csv`)
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
    setToastMsg('Audit log report generated and downloaded as CSV.')
    setTimeout(() => setToastMsg(null), 4000)
  }

  return (
    <div className="admin-page-container">
      {/* Page Header */}
      <div className="admin-page-header">
        <div>
          <h2 className="admin-page-heading">Platform Audit Trail</h2>
          <p className="admin-page-subheading">
            Chronological log of recorded administrative actions, authentication events, and tenant operations.
          </p>
        </div>
        <div className="admin-page-actions">
          <AdminButton
            variant="outline"
            size="md"
            icon={<RefreshCw size={14} className={isRefreshing ? 'spin' : ''} />}
            onClick={() => fetchLogs(true)}
            loading={isRefreshing}
            tooltip="Refresh audit logs from server"
          >
            Refresh
          </AdminButton>
          <AdminButton
            variant="primary"
            size="md"
            icon={<Download size={14} />}
            onClick={handleExportCsv}
            disabled={filteredLogs.length === 0}
            tooltip="Download filtered audit logs as CSV"
          >
            Export Audit Trail (CSV)
          </AdminButton>
        </div>
      </div>

      {toastMsg && (
        <div className="admin-alert admin-alert-info">
          <CheckCircle2 size={16} className="text-success" />
          <span>{toastMsg}</span>
        </div>
      )}

      {error && (
        <div className="admin-alert admin-alert-danger" style={{ justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <AlertCircle size={16} className="text-danger" />
            <span>{error}</span>
          </div>
          <AdminButton variant="ghost" size="sm" onClick={() => fetchLogs(true)}>
            Retry
          </AdminButton>
        </div>
      )}

      {/* KPI Cards */}
      <div className="admin-stat-cards-grid">
        <AdminStatCard
          label="Total Logged Activities"
          value={loading ? '...' : totalEvents}
          icon={<ScrollText size={20} />}
          description="Security trail entries (latest 500)"
        />
        <AdminStatCard
          label="Authentication Events"
          value={loading ? '...' : authEvents}
          icon={<ShieldCheck size={20} className="text-info" />}
          description="Logins, registrations, logouts"
        />
        <AdminStatCard
          label="Failed Logins"
          value={loading ? '...' : failedLogins}
          changeType={failedLogins > 0 ? 'negative' : 'positive'}
          icon={<AlertTriangle size={20} className="text-danger" />}
          description="Failed sign-in attempts (auth.login_failed)"
        />
        <AdminStatCard
          label="Log Retention Period"
          value="Not implemented"
          icon={<Clock size={20} className="text-muted" />}
          description="No automated retention policy in backend"
        />
      </div>

      {/* Toolbar Search & Filter */}
      <div className="admin-toolbar-card">
        <div className="admin-search-box">
          <Search size={15} className="admin-search-icon" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by actor, action, organization, entity, or summary..."
            className="admin-search-input-field"
          />
          {searchQuery && (
            <button
              type="button"
              className="admin-clear-search-btn"
              onClick={() => setSearchQuery('')}
              title="Clear search query"
            >
              ×
            </button>
          )}
        </div>

        <div className="admin-filter-controls-row">
          <AdminSelect<string>
            value={actionCategory}
            onChange={(val) => setActionCategory(val)}
            options={categoryOptions}
            size="md"
            label="Category"
          />

          {(searchQuery || actionCategory !== 'all') && (
            <AdminButton
              variant="ghost"
              size="sm"
              onClick={() => {
                setSearchQuery('')
                setActionCategory('all')
              }}
            >
              Reset Filters
            </AdminButton>
          )}
        </div>
      </div>

      {/* Audit Log Table Card */}
      <div className="admin-card admin-table-card">
        <div className="admin-table-container">
          <table className="admin-table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Actor & Role</th>
                <th>Action</th>
                <th>Target Org / Scope</th>
                <th>Result</th>
                <th>Request ID</th>
                <th>Summary</th>
                <th style={{ textAlign: 'right' }}>Details</th>
              </tr>
            </thead>
            <tbody>
              {loading && logs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="text-muted" style={{ textAlign: 'center', padding: '2rem' }}>
                    Loading audit logs...
                  </td>
                </tr>
              ) : filteredLogs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="text-muted" style={{ textAlign: 'center', padding: '2rem' }}>
                    {error ? 'Unable to display audit logs.' : 'No audit log entries match your current filters.'}
                  </td>
                </tr>
              ) : (
                filteredLogs.map((log) => (
                  <tr
                    key={log.id}
                    className="admin-table-clickable-row"
                    onClick={() => setSelectedLog(log)}
                  >
                    <td className="text-muted font-mono text-xs">{formatTimestamp(log.createdAt)}</td>
                    <td>
                      <div className="font-semibold">{log.actor}</div>
                      <div className="text-muted text-xs">-</div>
                    </td>
                    <td>
                      <span
                        className="font-mono text-xs font-semibold"
                        style={{ background: '#f1f5f9', padding: '0.15rem 0.4rem', borderRadius: '4px' }}
                      >
                        {log.action}
                      </span>
                    </td>
                    <td>{log.organization || <span className="text-muted">Global / System</span>}</td>
                    <td className="text-muted">-</td>
                    <td className="font-mono text-xs text-muted">{log.requestId || '-'}</td>
                    <td className="text-sm">{log.summary}</td>
                    <td style={{ textAlign: 'right' }}>
                      <AdminTableActionMenu
                        primaryAction={{
                          id: 'view',
                          label: 'View Details',
                          icon: <Eye size={14} />,
                          onClick: () => setSelectedLog(log),
                          variant: 'ghost',
                          tooltip: 'Inspect complete audit record and payload metadata',
                          showLabel: false,
                        }}
                      />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit Details Modal */}
      {selectedLog && (
        <AdminModal
          isOpen={true}
          onClose={() => setSelectedLog(null)}
          title={`Audit Event — ${selectedLog.action}`}
          subtitle={`Request ID: ${selectedLog.requestId || '-'}`}
        >
          <div className="admin-info-definition-list">
            <div className="admin-info-item">
              <span className="info-label">Actor</span>
              <span className="info-value">{selectedLog.actor} (-)</span>
            </div>
            <div className="admin-info-item">
              <span className="info-label">Action Identifier</span>
              <span className="info-value font-mono">{selectedLog.action}</span>
            </div>
            <div className="admin-info-item">
              <span className="info-label">Result</span>
              <span className="info-value">-</span>
            </div>
            <div className="admin-info-item">
              <span className="info-label">Timestamp</span>
              <span className="info-value">{formatTimestamp(selectedLog.createdAt)}</span>
            </div>
            <div className="admin-info-item">
              <span className="info-label">Target Organization</span>
              <span className="info-value">{selectedLog.organization || 'Global / Platform'}</span>
            </div>
            <div className="admin-info-item">
              <span className="info-label">Entity Ref</span>
              <span className="info-value font-mono">{selectedLog.entityType}: {selectedLog.entityId || '-'}</span>
            </div>
            <div className="admin-info-item" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: '0.4rem' }}>
              <span className="info-label">Operational Event Summary</span>
              <div
                style={{
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  padding: '0.75rem',
                  borderRadius: '6px',
                  fontSize: '0.85rem',
                  width: '100%',
                  color: '#0f172a',
                }}
              >
                {selectedLog.summary}
              </div>
            </div>
          </div>
        </AdminModal>
      )}
    </div>
  )
}
