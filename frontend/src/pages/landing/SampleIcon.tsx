/** Line drawings that stand in for product photos until pilot producers lend real ones. Decorative. */
const PATHS: Record<string, string> = {
  towels: 'M14 16h36a5 5 0 0 1 0 10H14a5 5 0 0 1 0-10zM14 28h36a5 5 0 0 1 0 10H14a5 5 0 0 1 0-10zM14 40h36a5 5 0 0 1 0 10H14a5 5 0 0 1 0-10zM20 21h24M20 33h24M20 45h24',
  'olive-oil': 'M28 6h8v10l7 9v31a3 3 0 0 1-3 3H24a3 3 0 0 1-3-3V25l7-9zM21 34h22v14H21z',
  fasteners: 'M20 8h24l6 9-6 9H20l-6-9zM27 26v30h10V26M27 32l10 3M27 38l10 3M27 44l10 3M27 50l10 3',
  furniture: 'M18 6v52M18 30h28v6H18M22 36v22M42 36v22M18 12h8M18 20h8',
}

export default function SampleIcon({ id }: { id: string }) {
  return (
    <svg viewBox="0 0 64 64" className="h-16 w-16" fill="none" stroke="rgba(31,42,42,.55)" strokeWidth="2.5" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[id]} />
    </svg>
  )
}
