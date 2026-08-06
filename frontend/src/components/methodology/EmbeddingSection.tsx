import { Boxes } from 'lucide-react'

import { EMBEDDING_BACKENDS } from '@/components/methodology/methodology-data'
import { MethodologySection } from '@/components/methodology/MethodologySection'
import { DataTable } from '@/components/methodology/methodology-primitives'
import { Alert } from '@/components/ui/primitives'

/**
 * Section 2: the three embedding backends, the order `ModelManager` tries them
 * in and what happens when the lexical fallback wins. Its own file because the
 * backend table is the reference the readiness panel at the bottom is read
 * against.
 */
export function EmbeddingSection() {
  return (
    <MethodologySection id="modeller" icon={Boxes}>
      <p>
        Modeller yerelde, süreç başına bir kez yüklenir; hiçbir belge dışarıdaki bir servise
        gönderilmez. Yükleme sırası şudur:
      </p>
      <DataTable
        caption="Gömme arka uçları, öncelik sırası ve devreye girme koşulları."
        columns={['Öncelik', 'Arka uç', 'Koşul']}
      >
        {EMBEDDING_BACKENDS.map((backend) => (
          <tr key={backend.name} className="border-b border-border/70 align-top last:border-b-0">
            <th scope="row" className="px-3 py-3 text-left font-medium tabular-nums">
              {backend.priority}
            </th>
            <td className="px-3 py-3">
              <span className="block font-medium">{backend.label}</span>
              <span className="font-mono text-xs text-muted-foreground">{backend.name}</span>
            </td>
            <td className="px-3 py-3 text-muted-foreground">{backend.condition}</td>
          </tr>
        ))}
      </DataTable>
      <Alert variant="warning" title="Kademeli düşüş politikası">
        <p>
          Üçüncü seçenek devreye girdiğinde sonuçtaki “yedek model” işareti açılır ve arayüzde
          açıkça gösterilir. Semantik bileşenin güveni 0,45 ile sınırlanır. Sessizce düşük kaliteli
          sonuç üretilmez.
        </p>
      </Alert>
    </MethodologySection>
  )
}
