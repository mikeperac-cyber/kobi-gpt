import type { HTMLAttributes } from 'react'

export default function Badge({ className = '', ...p }: HTMLAttributes<HTMLSpanElement>) {
  return <span {...p} className={`inline-block rounded-full bg-deep/10 text-deep text-xs font-semibold px-2.5 py-1 ${className}`} />
}
