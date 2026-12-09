import type { ButtonHTMLAttributes } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
const styles: Record<Variant, string> = {
  primary: 'bg-accent text-white hover:bg-accent-hover',
  secondary: 'bg-white text-deep border border-deep/30 hover:bg-cream',
  ghost: 'text-deep hover:bg-deep/5',
  danger: 'bg-danger text-white hover:bg-red-800',
}

export default function Button({ variant = 'primary', className = '', ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...p}
      className={`min-h-11 px-4 rounded-lg font-semibold disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-deep ${styles[variant]} ${className}`}
    />
  )
}
