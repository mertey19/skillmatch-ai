import { Scan } from 'lucide-react'

import { SEMANTIC_CALIBRATION_FORMULA } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { Formula } from '@/components/methodology/methodology-primitives'

/**
 * Section 6: why a raw cosine similarity is rescaled between a floor and a
 * ceiling before it becomes a percentage. Its own file because the two anchors
 * are the most-questioned constants on the page and they are admitted here to
 * be chosen, not learned.
 */
export function CalibrationSection() {
  return (
    <MethodologySection id="kalibrasyon" icon={Scan}>
      <Formula>{SEMANTIC_CALIBRATION_FORMULA}</Formula>
      <p>
        Çok dilli gömme modellerinde birbiriyle ilgisiz iki teknik metin bile yaklaşık 0,15–0,30
        bandında kosinüs üretir. Ham değeri doğrudan yüzdeye çevirmek her CV’ye hak edilmemiş bir
        taban puan verirdi; bu yüzden 0,15 taban kabul edilir. Tavan 0,78’dir: aynı rol için
        yazılmış iki farklı metin pratikte 0,75–0,85 aralığında doyuma ulaşır, dolayısıyla bu
        noktadan sonrasını ödüllendirmek ayırt edici değildir.
      </p>
      <p className="text-muted-foreground">
        Aynı kalibrasyon sözcüksel yedek arka uçta da uygulanır; ancak o modda bileşen güveni 0,45
        ile sınırlandırılır. Bu iki sabit gözleme dayalı seçimlerdir, etiketli veriyle öğrenilmiş
        değildir.
      </p>
    </MethodologySection>
  )
}
