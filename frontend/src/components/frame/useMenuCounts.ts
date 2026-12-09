import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../../api/client'
import { useOnRfq } from '../../hooks/useRfqAlerts'

/** Tell the menu that a draft message or quote appeared or left the approval queue. */
export const countsChanged = () => window.dispatchEvent(new Event('kobi:counts'))

/**
 * `leads` = undismissed quote-request alerts (one source of truth: Layout's useRfqAlerts);
 * `approvals` = drafts waiting for the producer. `companyName` rides on the same dashboard read, for the menu footer.
 */
export function useMenuCounts(enabled: boolean, alertCount: number): { leads: number; approvals: number; companyName: string } {
  const [approvals, setApprovals] = useState(0)
  const [companyName, setCompanyName] = useState('')
  const { pathname } = useLocation()
  const gen = useRef(0) // bumped on sign-out, so a read already in flight cannot repopulate the reset state
  const load = useCallback(() => {
    if (!enabled) return
    const g = gen.current
    api<{ company: { name: string }; leads: { pending_approvals: number } }>('/api/dashboard')
      .then((d) => { if (g !== gen.current) return; setApprovals(d.leads.pending_approvals); setCompanyName(d.company.name) })
      .catch(() => { /* keep the last values */ })
  }, [enabled])
  useEffect(load, [load, pathname])
  // sign-out: the next user must not see the last one's company name or count
  useEffect(() => () => { gen.current++; setApprovals(0); setCompanyName('') }, [enabled])
  useOnRfq(load)
  useEffect(() => {
    window.addEventListener('kobi:counts', load)
    return () => window.removeEventListener('kobi:counts', load)
  }, [load])
  return { leads: alertCount, approvals, companyName }
}
