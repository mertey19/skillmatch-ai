import { Activity, CircleHelp } from 'lucide-react'

import {
  CONFIDENCE_FACTORS,
  EFFECTIVE_WEIGHT_FORMULA,
  OVERALL_CONFIDENCE_FORMULA,
} from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { Formula, ProseList } from '@/components/methodology/methodology-primitives'

/**
 * Sections 7 and 8: the missing-data policy and the confidence system.
 *
 * They share a file because they are the two halves of one promise — what the
 * engine does when it cannot measure something, and how it tells you that it
 * could not.
 */
export function UncertaintySection() {
  return (
    <>
      <MethodologySection id="eksik-veri" icon={CircleHelp}>
        <Formula>{EFFECTIVE_WEIGHT_FORMULA}</Formula>
        <p>
          Bir bileşen için yeterli veri yoksa (“ilan eğitim istemiyor”, “CV’de proje bölümü yok”,
          “deneyim süresi çıkarılamadı” gibi) o bileşen puanlamanın dışında bırakılır ve ağırlığı,
          veri bulunan bileşenlere kendi ağırlıkları oranında dağıtılır. Böylece eksik veri skoru
          aşağı çekmez.
        </p>
        <p className="text-muted-foreground">
          Dağıtım sonrası fiilen kullanılan ağırlıklar ve dışarıda kalan bileşenlerin listesi sonuç
          yanıtında raporlanır; arayüzde hem alt skor kartlarında hem de sonuç sayfasının uyarı
          kutusunda görünür.
        </p>
      </MethodologySection>

      <MethodologySection id="guven" icon={Activity}>
        <Formula>{OVERALL_CONFIDENCE_FORMULA}</Formula>
        <p>Güveni düşüren etkenler:</p>
        <ProseList items={CONFIDENCE_FACTORS} />
        <p>
          Düşük güvenle ölçülen alanlar sonuç sayfasında ayrı bir uyarı olarak listelenir; skorun
          yanında güven düzeyi görünmeden hiçbir sayı sunulmaz.
        </p>
      </MethodologySection>
    </>
  )
}
