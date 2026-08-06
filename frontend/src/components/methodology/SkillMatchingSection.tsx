import { Layers } from 'lucide-react'

import {
  MATCH_TYPE_CEILINGS,
  PARTIAL_MATCH_THRESHOLD,
  SKILL_MATCH_THRESHOLD,
} from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { DataTable } from '@/components/methodology/methodology-primitives'
import { formatConfidence, matchTypeLabel } from '@/lib/formatters'

/**
 * Section 3: the skill taxonomy and the six matching techniques, each with the
 * highest confidence it may claim. Its own file because the ceiling table is
 * what makes "fuzzy is never as certain as exact" verifiable.
 */
export function SkillMatchingSection() {
  return (
    <MethodologySection id="taksonomi" icon={Layers}>
      <p>
        Taksonomi; programlama dilleri, backend, frontend, veri bilimi, veritabanları, DevOps,
        bulut, makine öğrenmesi, derin öğrenme, doğal dil işleme, bilgisayarlı görü, mobil, gömülü
        sistemler, test, sürüm kontrolü, işletim sistemleri, proje yönetimi ve iletişim becerileri
        gibi kategorilere ayrılmıştır. Yürürlükteki sürüm ve içerdiği yetkinlik sayısı hem analiz
        künyesinde hem de bu sayfanın sonundaki servis durumu panelinde raporlanır.
      </p>
      <p>
        İlandaki bir gereksinim ile CV’deki bir ifade altı teknikle eşleştirilir. Her tekniğin
        üretebileceği en yüksek güven sabittir; böylece yaklaşık bir eşleşme hiçbir zaman birebir
        eşleşme kadar kesin sayılmaz.
      </p>
      <DataTable
        caption="Eşleştirme teknikleri ve üretebilecekleri en yüksek güven değeri."
        columns={['Teknik', 'Güven tavanı']}
      >
        {MATCH_TYPE_CEILINGS.map((row) => (
          <tr key={row.type} className="border-b border-border/70 last:border-b-0">
            <th scope="row" className="px-3 py-3 text-left font-medium">
              {matchTypeLabel(row.type)}
              <span className="ml-2 font-mono text-xs font-normal text-muted-foreground">
                {row.type}
              </span>
            </th>
            <td className="px-3 py-3 tabular-nums">{formatConfidence(row.ceiling)}</td>
          </tr>
        ))}
      </DataTable>
      <p>
        Güveni {formatConfidence(SKILL_MATCH_THRESHOLD)} eşiğinin altında kalan aday “eşleşti”
        sayılmaz; {formatConfidence(PARTIAL_MATCH_THRESHOLD)} ile bu eşik arasındakiler “kısmi
        eşleşme” olarak raporlanır ve yarım ağırlıkla puanlanır.
      </p>
    </MethodologySection>
  )
}
