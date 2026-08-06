import { ShieldCheck } from 'lucide-react'

import {
  DATA_LIFECYCLE_FLOW,
  MASKED_FIELDS,
  PRIVACY_LIFECYCLE_NOTES,
} from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { DataTable, Formula, ProseList } from '@/components/methodology/methodology-primitives'
import { Alert } from '@/components/ui/primitives'
import { PRIVACY_NOTICE } from '@/lib/constants'

/**
 * Section 10: what is masked before parsing, what happens to an uploaded file
 * from byte one to deletion, and how uploads are validated.
 *
 * Its own file because this is the page's longest section and the one users
 * are most likely to be linked to directly.
 */
export function PrivacySection() {
  return (
    <MethodologySection id="gizlilik" icon={ShieldCheck}>
      <Alert variant="success" title="Kısaca">
        <p>{PRIVACY_NOTICE}</p>
      </Alert>

      <DataTable
        caption="Puanlamaya dahil edilmeyen alanlar ve uygulanan maskeleme."
        columns={['Alan', 'Maskeleme']}
      >
        {MASKED_FIELDS.map((row) => (
          <tr key={row.field} className="border-b border-border/70 align-top last:border-b-0">
            <th scope="row" className="px-3 py-3 text-left font-medium">
              {row.field}
            </th>
            <td className="px-3 py-3 font-mono text-xs text-muted-foreground">{row.mask}</td>
          </tr>
        ))}
      </DataTable>

      <div className="space-y-2">
        <h3 className="text-base font-semibold">Veri yaşam döngüsü</h3>
        <Formula>{DATA_LIFECYCLE_FLOW}</Formula>
        <ProseList items={PRIVACY_LIFECYCLE_NOTES} />
      </div>

      <div className="space-y-2">
        <h3 className="text-base font-semibold">Dosya güvenliği</h3>
        <p className="text-muted-foreground">
          Uzantıya tek başına güvenilmez: PDF ve DOCX dosyalarının imzası doğrulanır, arşiv içeriği
          yol ve sıkıştırma oranı açısından denetlenir, dosya adındaki yol ayırıcıları ve kontrol
          karakterleri reddedilir. CV için 10 MB, ilan dosyası için 5 MB sınırı geçerlidir.
        </p>
      </div>
    </MethodologySection>
  )
}
