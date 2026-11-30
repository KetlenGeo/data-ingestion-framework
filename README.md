# Data Ingestion Framework

Componentes demonstrativos e independentes de engenharia de dados para ingestão incremental, estratégias de escrita, controle de progresso e auditoria. Utiliza exclusivamente dados fictícios e Python com SQLite, sem infraestrutura externa.

## Arquitetura

```mermaid
flowchart LR
  A[Origem fictícia] --> B[Leitura incremental]
  C[Checkpoint] <--> B
  B --> D[Consumidor transacional]
  E[Snapshot ou lote] --> F[Staging e validação]
  F --> G[Append / Overwrite / Upsert / Merge]
  G --> H[Destino]
  G --> I[Auditoria]
```

## Estratégias de escrita

| Modo | Semântica |
| --- | --- |
| Append | Insere chaves novas; ignora chaves existentes. Para preservar histórico, utilize identificadores únicos de registros históricos. |
| Overwrite | Substituição integral em transação, mediante confirmação de snapshot completo. |
| Upsert | Insere ou atualiza somente versões estritamente mais recentes. |
| Merge | Upsert com exclusões explícitas ou comparação com snapshot completo confirmado. |
| Hard delete | Remove fisicamente as chaves selecionadas no merge. |
| Soft delete | Registra a data da exclusão lógica; uma versão superior pode reativar o registro. |

Snapshots vazios exigem autorização adicional. Chaves duplicadas no lote e chaves simultaneamente atualizadas e excluídas são rejeitadas. Ausência em lotes incrementais não significa exclusão. A chave de negócio é fornecida no campo `key` (chave textual única); não há configuração dinâmica de múltiplas colunas de destino.

## Watermark e reprocessamento

O módulo `watermark.py` implementa paginação por chave, com cursor simples (`version`, único) ou composto (`version,id`, único). Pressupõe versões não negativas, origem imutável com novos registros estritamente posteriores ao cursor e índice composto sobre as colunas. O consumidor recebe lotes limitados em memória e deve utilizar a mesma conexão sem confirmar transações. O checkpoint é confirmado atomicamente com o consumidor ao final da leitura. O replay seleciona um intervalo fechado de versões, sem modificar o checkpoint. A idempotência do replay depende do consumidor; o teste usa uma chave única e INSERT OR IGNORE.

## Exemplo com dados fictícios

```python
from load_modes import Loader, Mode, Record

loader = Loader("demo.sqlite3")
loader.load([Record("pedido-001", 1, "criado")], Mode.APPEND)
loader.load([Record("pedido-001", 2, "entregue")], Mode.UPSERT)
loader.load([], Mode.MERGE, delete_keys=["pedido-001"], soft_delete=True)
loader.load([Record("pedido-002", 1, "novo")],
            Mode.OVERWRITE, complete_snapshot=True)
```

## Auditoria e desempenho

O módulo de escrita utiliza staging, índices de chave primária, operações SQL em conjunto e inserção parametrizada por executemany. Registra modo, status, volume recebido, operações afetadas, duração e classe do erro. Falhas de escrita revertem a transação; a auditoria de erro é gravada separadamente quando o banco permanece disponível. A contagem de operações afetadas não equivale necessariamente a entidades distintas.

O exemplo incremental original em `ingestion.py` permanece disponível, com checkpoint por sequência, upsert e auditoria atômica de lotes.

## Execução opcional

Python 3.10 ou superior, sem dependências externas.

```bash
python ingestion.py
python -m unittest discover -s tests -v
```

## Limitações

Os módulos demonstram padrões complementares, mas não constituem um pipeline integrado de todos os modos com um único checkpoint. O leitor composto não possui auditoria própria; a carga por snapshot não avança o checkpoint. Exclusão física não mantém tombstones: reprocessar versões antigas após uma exclusão pode recriar registros, portanto o replay deve ser restrito a consumidores e políticas apropriados. A confirmação de snapshot completo é responsabilidade do chamador, não prova automática da completude da origem. SQLite serializa escritores; a leitura mantém uma transação até o fim do intervalo. Não há CDC, conectores externos, benchmark distribuído nem garantia de operação em produção.

## Benchmark local

Foram realizadas 36 medições com dados fictícios, em quatro estratégias de escrita e volumes de 10 mil, 100 mil e 1 milhão de registros. No ambiente de referência, as medianas para 1 milhão de registros ficaram entre 3,50 e 4,82 segundos, com pico de RSS do processo entre 99,0 e 110,9 MiB. Consulte a [metodologia, resultados e limitações](benchmarks/README.md). O script `benchmark.py` permite reproduzir os cenários. Os números não representam garantia de desempenho em produção ou ganho comparativo de otimização.
