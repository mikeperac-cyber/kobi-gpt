import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../../api/client'
import { useOnRfq } from '../../hooks/useRfqAlerts'

/**
 * `leads` = undismissed quote-request alerts (one source of truth: Layout's useRfqAlerts);
 * `approvals` = drafts waiting for the producer. `companyName` rides on the same dashboard read, for the menu footer.
 */
export function useMenuCounts(enabled: boolean, alertCount: number): { leads: number; approvals: number; companyName: string } {
  const [approvals, setApprovals] = useState(0)
  const [companyName, setCompanyName] = useState('')
  const { pathname } = useLocation()
  const load = useCallback(() => {
    if (!enabled) return
    api<{ company: { name: string }; leads: { pending_approvals: number } }>('/api/dashboard')
      .then((d) => { setApprovals(d.leads.pending_approvals); setCompanyName(d.company.name) })
      .catch(() => { /* keep the last values */ })
  }, [enabled])
  useEffect(load, [load, pathname])
  // sign-out: the next user must not see the last one's company name or count
  useEffect(() => () => { setApprovals(0); setCompanyName('') }, [enabled])
  useOnRfq(load)
  return { leads: alertCount, approvals, companyName }
}
