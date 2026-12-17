export function LedgerMark({ className }: { className?: string }) {
  return (
    <svg className={className} width="34" height="34" viewBox="0 0 36 36" fill="none" aria-hidden="true">
      <rect width="36" height="36" rx="10" fill="#aabfff" />
      <path d="M9 23.5h5.1l4.1-10.8 4.2 10.8H27M10 16.5h4m9 0h3" stroke="#10182f" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="18.2" cy="12.6" r="1.5" fill="#10182f" />
    </svg>
  )
}

export function LedgerThreads({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 540 344" fill="none" aria-hidden="true" focusable="false">
      <path d="M16 56H524M16 114H524M16 172H524M16 230H524M16 288H524M68 18V326M137 18V326M206 18V326M275 18V326M344 18V326M413 18V326M482 18V326" stroke="#b3c2e2" opacity=".16" />
      <path d="M8 264C64 265 97 234 147 223s77 18 123-23 72-98 142-119c42-13 81-9 120-42M7 276c67 0 97-24 146-36s86 18 135-27 66-84 127-106c39-14 78-12 119-43M7 287c69-2 105-23 154-30s94 12 139-30 63-72 117-93c40-15 79-14 117-40M11 300c66 0 99-21 154-26s105 8 146-32 61-62 108-82c41-18 78-11 115-36M11 314c67 0 103-21 156-24s113 8 156-33 59-51 96-71c38-19 76-12 115-35" stroke="#83a3fc" strokeWidth="1.3" opacity=".4" />
      <path className="cf-thread-motion" d="M8 264C64 265 97 234 147 223s77 18 123-23 72-98 142-119c42-13 81-9 120-42" stroke="#aabfff" strokeWidth="2.1" strokeLinecap="round" />
      <path d="M413 81V288M318 153V288" stroke="#aabfff" strokeDasharray="3 6" opacity=".4" />
      <g fill="#aabfff"><circle cx="413" cy="81" r="4" /><circle cx="318" cy="153" r="3.5" /><circle cx="147" cy="223" r="3" /></g>
      <path d="M63 56h10m-5-5v10m409 227h10m-5-5v10" stroke="#aabfff" strokeWidth="1.4" opacity=".7" />
    </svg>
  )
}
