export type MenuItem = { to: string; key: string; count?: 'leads' | 'approvals' }

export const MENU: { group: string | null; items: MenuItem[] }[] = [
  { group: null, items: [{ to: '/', key: 'menu.home' }] },
  { group: 'menu.groupPrep', items: [
    { to: '/company', key: 'menu.company' },
    { to: '/products', key: 'menu.products' },
    { to: '/compliance', key: 'menu.compliance' },
  ] },
  { group: 'menu.groupSales', items: [
    { to: '/storefront', key: 'menu.storefront' },
    { to: '/leads', key: 'menu.leads', count: 'leads' },
    { to: '/approvals', key: 'menu.approvals', count: 'approvals' },
    { to: '/pipeline', key: 'menu.pipeline' },
    { to: '/ads', key: 'menu.ads' },
  ] },
  { group: 'menu.groupMoney', items: [{ to: '/cash', key: 'menu.cash' }, { to: '/billing', key: 'menu.billing' }] },
]

export const ADMIN_LINKS: [to: string, key: string][] = [
  ['/admin/kb', 'nav.admin'],
  ['/admin/stats', 'nav.stats'],
  ['/admin/billing', 'nav.billing'],
  ['/admin/verifications', 'nav.verifications'],
  ['/admin/logistics-rates', 'nav.rates'],
  ['/admin/contract-templates', 'nav.contractTemplates'],
]
