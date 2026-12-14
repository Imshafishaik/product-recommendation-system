import { useEffect, useRef, useState } from 'react'
import { Bell, LogOut } from 'lucide-react'

export default function Topbar({
  user,
  showNotifications,
  setShowNotifications,
  metrics,
  confidence,
  onSignOut,
}) {
  const [showProfileMenu, setShowProfileMenu] = useState(false)
  const actionsRef = useRef(null)

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (actionsRef.current && !actionsRef.current.contains(event.target)) {
        setShowProfileMenu(false)
        setShowNotifications(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [setShowNotifications])

  const displayName = user?.name || 'User'
  const firstName = displayName.split(' ')[0] || 'User'
  const initials =
    displayName
      .split(' ')
      .filter(Boolean)
      .map((part) => part[0].toUpperCase())
      .join('')
      .slice(0, 2) || 'AL'

  return (
    <header className="topbar">
      <div>
        {/* <span className="eyebrow">MONDAY, 16 JUNE 2025</span> */}
        <h1>
          Welcome, {firstName} <span className="wave">✦</span>
        </h1>
      </div>
      <div className="top-actions" style={{ position: 'relative' }} ref={actionsRef}>
        <button
          className="icon-button"
          aria-label="Notifications"
          onClick={() => {
            setShowProfileMenu(false)
            setShowNotifications(!showNotifications)
          }}
        >
          <Bell size={19} />
          <span className="notification-dot"></span>
        </button>

        {showNotifications && (
          <div className="notification-popover">
            <div className="notification-header">
              <strong>Activity alerts</strong>
              <span className="status-dot"></span>
            </div>
            <div className="notification-list">
              <div className="notification-item">
                <span className="notification-dot-indicator"></span>
                <div className="notification-text">
                  <strong>PostgreSQL loyum_db active</strong>
                  <p>Connected to localhost:5432 with 7 tables.</p>
                  <span className="notification-time">Just now</span>
                </div>
              </div>
              <div className="notification-item">
                <span className="notification-dot-indicator" style={{ background: 'var(--coral)' }}></span>
                <div className="notification-text">
                  <strong>{metrics.atRiskCustomers} customers at risk</strong>
                  <p>RFM score dropped below threshold. Action recommended.</p>
                  <span className="notification-time">12 min ago</span>
                </div>
              </div>
              <div className="notification-item">
                <span className="notification-dot-indicator" style={{ background: 'var(--green)' }}></span>
                <div className="notification-text">
                  <strong>Recommendation model ready</strong>
                  <p>Affinity matrix evaluated with {confidence} confidence.</p>
                  <span className="notification-time">35 min ago</span>
                </div>
              </div>
            </div>
          </div>
        )}

        <button
          type="button"
          className="top-avatar"
          aria-label="Account profile"
          aria-expanded={showProfileMenu}
          title={`${displayName}${user?.email ? ` (${user.email})` : ''}`}
          onClick={() => {
            setShowNotifications(false)
            setShowProfileMenu((prev) => !prev)
          }}
        >
          {initials}
        </button>

        {showProfileMenu && (
          <div className="profile-popover">
            <div className="profile-popover-header">
              <div className="top-avatar">{initials}</div>
              <div className="profile-popover-info">
                <strong>{displayName}</strong>
                <span>{user?.email || 'No email'}</span>
                <small>{user?.role || 'Member'}{user?.id ? ` · ${user.id}` : ''}</small>
              </div>
            </div>
            <div className="profile-popover-actions">
              <button
                type="button"
                className="outline-button profile-signout-btn"
                onClick={() => {
                  setShowProfileMenu(false)
                  onSignOut()
                }}
              >
                <LogOut size={14} />
                <span>Sign out</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </header>
  )
}
