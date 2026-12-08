import { FlaskConical } from 'lucide-react'
import { Badge } from '@/shared/ui/Badge'

/** Marks results that came from "Try with sample data" (simulated AI, no live model). */
export function DemoDataBadge() {
  return (
    <Badge variant="warning" className="px-2 py-0.5">
      <FlaskConical className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      Demo data: simulated AI results, no live model
    </Badge>
  )
}
