import { BookOpenCheck, Scale } from 'lucide-react'

import {
  DEFAULT_WEIGHTS,
  EDUCATION_RULES,
  EXPERIENCE_NOTES,
  EXPERIENCE_SCORE_FORMULA,
  KEYWORD_PROJECT_FORMULA,
  SEMANTIC_PAIRS,
  SKILL_COVERAGE_FORMULA,
  WEIGHT_TOTAL,
} from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { DataTable, Formula, ProseList } from '@/components/methodology/methodology-primitives'
import { componentLabel, formatPercent } from '@/lib/formatters'

/**
 * Sections 4 and 5: the default weight table and the formulas that turn each
 * component into a 0–100 sub-score.
 *
 * The two live together because they are one argument read in order — the
 * weights say how much a component counts, the formulas say what it counts.
 */
export function ScoringWeightsSection() {
  return (
    <>
      <MethodologySection id="agirliklar" icon={Scale}>
        <DataTable
          caption="Puan bileşenleri, varsayılan ağırlıkları ve kaynak modülleri."
          columns={['Bileşen', 'Ağırlık', 'Kaynak modül']}
        >
          {DEFAULT_WEIGHTS.map((row) => (
            <tr key={row.component} className="border-b border-border/70 last:border-b-0">
              <th scope="row" className="px-3 py-3 text-left font-medium">
                {componentLabel(row.component)}
              </th>
              <td className="px-3 py-3 tabular-nums">{formatPercent(row.weight)}</td>
              <td className="px-3 py-3 font-mono text-xs text-muted-foreground">{row.module}</td>
            </tr>
          ))}
          <tr className="border-t-2 border-border font-semibold">
            <th scope="row" className="px-3 py-3 text-left">
              Toplam
            </th>
            <td className="px-3 py-3 tabular-nums">{formatPercent(WEIGHT_TOTAL)}</td>
            <td className="px-3 py-3" />
          </tr>
        </DataTable>
        <p className="text-muted-foreground">
          Bu değerler uzman kararıyla belirlenmiş varsayılanlardır, etiketli veriyle
          öğrenilmemiştir. Sunucu yapılandırmasıyla değiştirilebilirler; bir analizde fiilen
          kullanılan etkin ağırlıklar her alt skor kartında ayrıca gösterilir.
        </p>
      </MethodologySection>

      <MethodologySection id="alt-skorlar" icon={BookOpenCheck}>
        <div className="space-y-2">
          <h3 className="text-base font-semibold">Zorunlu ve tercih edilen yetkinlikler</h3>
          <Formula>{SKILL_COVERAGE_FORMULA}</Formula>
          <p className="text-muted-foreground">
            İlanda hiç zorunlu (ya da tercih edilen) beceri tespit edilemediyse bileşen veri dışı
            sayılır; sıfır puan verilmez.
          </p>
        </div>

        <div className="space-y-2">
          <h3 className="text-base font-semibold">Semantik uyum</h3>
          <p>
            Tek bir “tüm CV ↔ tüm ilan” karşılaştırması yapılmaz. Dört ayrı karşılaştırmanın
            ağırlıklı ortalaması alınır:
          </p>
          <DataTable
            caption="Semantik uyumu oluşturan dört karşılaştırma ve iç ağırlıkları."
            columns={['Karşılaştırma', 'Ağırlık']}
          >
            {SEMANTIC_PAIRS.map((pair) => (
              <tr key={pair.label} className="border-b border-border/70 last:border-b-0">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  {pair.label}
                </th>
                <td className="px-3 py-3 tabular-nums">{formatPercent(pair.weight)}</td>
              </tr>
            ))}
          </DataTable>
        </div>

        <div className="space-y-2">
          <h3 className="text-base font-semibold">Deneyim uyumu</h3>
          <Formula>{EXPERIENCE_SCORE_FORMULA}</Formula>
          <ProseList items={EXPERIENCE_NOTES} />
        </div>

        <div className="space-y-2">
          <h3 className="text-base font-semibold">Eğitim uyumu</h3>
          <p className="text-muted-foreground">
            Yalnızca ilanın gereksinimi üzerinden puanlanır. Üniversite adı, prestiji veya
            sıralaması hiçbir şekilde kullanılmaz.
          </p>
          <DataTable caption="Eğitim uyumu puan tablosu." columns={['Durum', 'Puan']}>
            {EDUCATION_RULES.map((rule) => (
              <tr key={rule.situation} className="border-b border-border/70 last:border-b-0">
                <th scope="row" className="px-3 py-3 text-left font-medium">
                  {rule.situation}
                </th>
                <td className="px-3 py-3 tabular-nums">{rule.score}</td>
              </tr>
            ))}
          </DataTable>
        </div>

        <div className="space-y-2">
          <h3 className="text-base font-semibold">Anahtar kelime kapsamı ve proje uygunluğu</h3>
          <Formula>{KEYWORD_PROJECT_FORMULA}</Formula>
          <p className="text-muted-foreground">
            Anahtar kelimeler ilandan çıkarılan, beceri sayılmayan alan terimleridir. CV’de proje
            bölümü yoksa proje bileşeni veri dışıdır; sıfır puan verilmez.
          </p>
        </div>
      </MethodologySection>
    </>
  )
}
