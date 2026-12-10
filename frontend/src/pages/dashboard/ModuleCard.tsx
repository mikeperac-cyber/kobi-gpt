import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import Card from '../../components/ui/Card'
import Badge from '../../components/ui/Badge'

export default function ModuleCard({ title, badge, note, tone = 'neutral', to, cta }: {
  title: string; badge: ReactNode; note?: string; tone?: 'neutral' | 'good'; to: string; cta: string
}) {
  return (
    <Card className="flex flex-col gap-3">
      <h2 className="font-semibold">{title}</h2>
      <Badge className={`self-start ${tone === 'good' ? '!bg-green-100 !text-green-900' : ''}`}>{badge}</Badge>
      {note && <p className="text-sm font-semibold text-amber-900">{note}</p>}
      <Link to={to} className="mt-auto min-h-11 px-4 rounded-lg font-semibold inline-flex items-center justify-center bg-accent text-white hover:bg-accent-hover">{cta}</Link>
    </Card>
  )
}
