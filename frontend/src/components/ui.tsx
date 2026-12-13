import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from 'react'
import { X } from 'lucide-react'

export const controlBaseClass =
  'w-full rounded-md border border-surface-700 bg-surface-950 px-3 py-2 text-xs text-neutral-100 placeholder-neutral-500 focus:border-accent-500 focus:outline-none transition-colors'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'sm' | 'md'
}

export function Button({
  variant = 'secondary',
  size = 'md',
  className = '',
  children,
  ...props
}: ButtonProps) {
  const variants = {
    primary: 'bg-accent-600 text-neutral-50 hover:bg-accent-500 border border-accent-500 font-semibold',
    secondary: 'bg-surface-850 text-neutral-200 hover:bg-surface-800 border border-surface-700 font-medium',
    ghost: 'bg-transparent text-neutral-400 hover:bg-surface-800 hover:text-neutral-100 border border-transparent',
    danger: 'bg-rose-600 text-neutral-50 hover:bg-rose-500 border border-rose-500 font-medium',
  }
  const sizes = {
    sm: 'px-2.5 py-1.5 text-xs',
    md: 'px-3.5 py-2 text-xs',
  }
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md transition-colors disabled:opacity-45 ${variants[variant]} ${sizes[size]} ${className}`}
    >
      {children}
    </button>
  )
}

export function TextInput({ className = '', ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${controlBaseClass} ${className}`} />
}

export function SelectInput({ className = '', children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...props} className={`${controlBaseClass} ${className}`}>
      {children}
    </select>
  )
}

interface ModalShellProps {
  title: string
  subtitle?: string
  onClose: () => void
  headerActions?: ReactNode
  maxWidthClass?: string
  children: ReactNode
}

export function ModalShell({
  title,
  subtitle,
  onClose,
  headerActions,
  maxWidthClass = 'max-w-2xl',
  children,
}: ModalShellProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className={`w-full ${maxWidthClass} rounded-lg border border-surface-700 bg-surface-900 overflow-hidden`}>
        <div className="flex items-center justify-between border-b border-surface-800 px-5 py-3.5">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-neutral-100 truncate">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-neutral-400 truncate">{subtitle}</p>}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {headerActions}
            <button
              type="button"
              onClick={onClose}
              className="rounded-md p-1.5 text-neutral-400 hover:bg-surface-800 hover:text-neutral-100 transition-colors"
              aria-label="Close"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
        {children}
      </div>
    </div>
  )
}
