import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export function formatReason(reason?: string | null): string {
  if (!reason) return 'Unknown'
  return reason
    .toLowerCase()
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function formatLanguage(lang?: string | null): string {
  switch (lang) {
    case 'en':
      return 'English'
    case 'hi':
      return 'Hindi (हिंदी)'
    case 'hinglish':
      return 'Hinglish'
    case 'ta':
      return 'Tamil (தமிழ்)'
    default:
      return lang || 'Unknown'
  }
}

export function formatINR(value?: number | null): string {
  if (value === null || value === undefined) return '—'
  return `₹${value.toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}
