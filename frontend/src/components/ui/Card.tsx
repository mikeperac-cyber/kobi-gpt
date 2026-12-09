import type { HTMLAttributes } from 'react'

export default function Card({ className = '', ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div {...p} className={`bg-white rounded-xl shadow-[0_1px_3px_rgba(15,61,62,.12)] p-5 ${className}`} />
}
