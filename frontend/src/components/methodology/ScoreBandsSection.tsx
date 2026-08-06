import { Scale } from 'lucide-react'

import { BAND_ORDER } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { DataTable } from '@/components/methodology/methodology-primitives'
import { MATCH_LEVEL_RANGES } from '@/lib/constants'
import { matchLevelLabel } from '@/lib/formatters'

/**
 * Section 9: the numeric ranges behind the verbal score bands, read straight
 * from the shared constants so the table can never disagree with the badge
 * shown on a result page.
 */
export function ScoreBandsSection() {
  return (
    <MethodologySection id="bantlar" icon={Scale}>
      <DataTable caption="Skor aralıkları ve karşılık gelen bantlar." columns={['Aralık', 'Bant']}>
        {BAND_ORDER.map((level) => {
          const [min, max] = MATCH_LEVEL_RANGES[level]
          return (
            <tr key={level} className="border-b border-border/70 last:border-b-0">
              <th scope="row" className="px-3 py-3 text-left font-medium tabular-nums">
                {min}–{max}
              </th>
              <td className="px-3 py-3">{matchLevelLabel(level)}</td>
            </tr>
          )
        })}
      </DataTable>
      <p className="text-muted-foreground">
        Bantlar yalnızca okumayı kolaylaştırmak içindir. Skor, tek bir CV ile tek bir ilan
        arasındaki uyumu anlatır; farklı ilanlar arasında ya da adaylar arasında karşılaştırılabilir
        bir ölçü değildir.
      </p>
    </MethodologySection>
  )
}
