import type { SelectHTMLAttributes } from 'react'

export default function Select({ className = '', ...p }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...p} className={`w-full min-h-11 rounded-lg border border-field bg-white focus:outline-2 focus:outline-deep bg-[url('data:image/svg+xml,%3Csvg%20xmlns=%22http://www.w3.org/2000/svg%22%20viewBox=%220%200%2020%2020%22%20fill=%22none%22%20stroke=%22%231F2A2A%22%20stroke-width=%222%22%3E%3Cpath%20d=%22M5%208l5%205%205-5%22/%3E%3C/svg%3E')] bg-no-repeat bg-[right_0.75rem_center] bg-[length:1.25rem] pl-3 pr-10 appearance-none ${className}`} />
}
