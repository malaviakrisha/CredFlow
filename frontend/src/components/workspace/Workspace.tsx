import { useEffect, useId, useRef, type ReactNode } from 'react'
import { AlertCircle, LoaderCircle, X, type LucideIcon } from 'lucide-react'
import './workspace.css'

export function WorkspaceHeader({
  section, title, description, icon: Icon, meta, action,
}: {
  section: string
  title: string
  description: string
  icon: LucideIcon
  meta?: ReactNode
  action?: ReactNode
}) {
  return (
    <header className="workspace-hero">
      <div className="workspace-hero-copy">
        <span className="workspace-kicker">
          <Icon size={16} aria-hidden="true" />
          {section}
        </span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {(meta || action) && <div className="workspace-hero-actions">
        {meta && <span className="workspace-count">{meta}</span>}
        {action}
      </div>}
    </header>
  )
}

export function WorkspaceRecords({
  title, children, meta,
}: { title: string; children: ReactNode; meta?: ReactNode }) {
  const name = useId()
  return (
    <section className="workspace-records" aria-labelledby={name}>
      <div className="workspace-records-heading">
        <h2 id={name}>{title}</h2>
        {meta && <span>{meta}</span>}
      </div>
      {children}
    </section>
  )
}

export function WorkspaceState({
  kind, title, description, icon: Icon, action,
}: {
  kind: 'loading' | 'empty' | 'error'
  title: string
  description?: string
  icon?: LucideIcon
  action?: ReactNode
}) {
  const Symbol = kind === 'loading' ? LoaderCircle : kind === 'error' ? AlertCircle : Icon
  return (
    <div className="workspace-state" data-state={kind}
      role={kind === 'error' ? 'alert' : kind === 'loading' ? 'status' : undefined}
      aria-busy={kind === 'loading' || undefined}>
      {Symbol && <div className="workspace-state-icon"><Symbol aria-hidden="true" size={22}
        className={kind === 'loading' ? 'motion-safe:animate-spin' : undefined} /></div>}
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {action && <div className="workspace-state-action">{action}</div>}
    </div>
  )
}

export function WorkspaceDialog({
  title, description, onClose, children, size = 'medium', busy = false,
}: {
  title: string
  description?: string
  onClose: () => void
  children: ReactNode
  size?: 'small' | 'medium' | 'large' | 'wide'
  busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const descriptionId = useId()
  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
    return () => { if (dialog?.open) dialog.close() }
  }, [])

  return (
    <dialog ref={ref} className="workspace-dialog" data-size={size} aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}>
      <header className="workspace-dialog-heading">
        <div>
          <h2 id={titleId}>{title}</h2>
          {description && <p id={descriptionId}>{description}</p>}
        </div>
        <button type="button" className="workspace-icon-action" onClick={onClose}
          aria-label={'Close ' + title.toLowerCase()} disabled={busy}>
          <X size={19} aria-hidden="true" />
        </button>
      </header>
      {children}
    </dialog>
  )
}
