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

A confirmação de snapshot completo é responsabilidade do chamador. Snapshots vazios exigem autorização adicional. Chaves duplicadas no lote e chaves simultaneamente atualizadas e excluídas são rejeitadas. Ausência em lotes incrementais não significa exclusão. A chave de negócio é fornecida no campo `key` (chave textual única); não há configuração dinâmica de múltiplas colunas de destino.

## Watermark e reprocessamento

O módulo `watermark.py` implementa paginação por chave, com cursor simples (`version`, único) ou composto (`version,id`, único). Pressupõe versões não negativas, origem imutável com novos registros estritamente posteriores ao cursor e índice composto sobre as colunas. O consumidor recebe lotes limitados em memória e deve utilizar a mesma conexão sem confirmar transações. O checkpoint é confirmado atomicamente com o consumidor ao final da leitura; o leitor não possui auditoria própria e cargas por snapshot não avançam esse cursor. SQLite serializa escritores durante a transação de leitura. O replay seleciona um intervalo fechado de versões, sem modificar o checkpoint. Após exclusões físicas, o replay de versões antigas pode recriar registros, pois não são mantidos tombstones. A idempotência do replay depende do consumidor; o teste usa uma chave única e INSERT OR IGNORE.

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

## Escopo do projeto

Framework modular desenvolvido para demonstrar estratégias de ingestão incremental, persistência transacional, controle de execução e eficiência operacional. Os módulos de leitura incremental e escrita por snapshot são complementares e possuem controles independentes. A implementação utiliza Python e SQLite, permitindo reproduzir os cenários sem infraestrutura externa.

## Benchmark local

Foram realizadas 36 medições com dados fictícios, em quatro estratégias de escrita e volumes de 10 mil, 100 mil e 1 milhão de registros. No ambiente de referência, as medianas para 1 milhão de registros ficaram entre 3,50 e 4,82 segundos, com pico de RSS do processo entre 99,0 e 110,9 MiB. Consulte a [metodologia, resultados e limitações](benchmarks/README.md). O script `benchmark.py` permite reproduzir os cenários. Os números não representam garantia de desempenho em produção ou ganho comparativo de otimização.

## Validação ampliada com pedidos sintéticos

O [GitHub Actions](https://github.com/KetlenGeo/data-ingestion-framework/actions/runs/46541750121) aprovou oito testes funcionais e 36 medições no commit `03727f22659267de5cacaca45675dd0348f234f8`. O teste de replay composto revelou inclusão indevida de registros da versão anterior ao intervalo; a correção aplica os limites explícitos inclusivos e preserva o checkpoint. A nova execução confirmou a correção.

| Entradas | Modo | Mediana (s) | Entradas/s | Pico RSS (MiB) |
| ---: | --- | ---: | ---: | ---: |
| 10000 | append | 0.154 | 65062 | 22.36 |
| 10000 | overwrite | 0.167 | 59891 | 22.49 |
| 10000 | upsert | 0.154 | 64967 | 22.52 |
| 10000 | merge | 0.171 | 58504 | 22.48 |
| 100000 | append | 1.476 | 67742 | 22.36 |
| 100000 | overwrite | 1.655 | 60429 | 22.59 |
| 100000 | upsert | 1.548 | 64609 | 22.52 |
| 100000 | merge | 1.729 | 57841 | 23.82 |
| 1000000 | append | 15.392 | 64970 | 22.36 |
| 1000000 | overwrite | 17.222 | 58064 | 22.54 |
| 1000000 | upsert | 15.980 | 62578 | 22.50 |
| 1000000 | merge | 18.352 | 54489 | 34.14 |

Ambiente Linux, Python 3.12.16, SQLite 3.46.1. Três repetições independentes por cenário. Os tempos incluem geração e serialização do payload, staging, escrita, auditoria e commit; preparação e conferência integral do destino ficam fora da medição. Os modos executam trabalhos distintos; RSS representa o processo inteiro, não apenas o carregador. Não houve teste de cluster ou concorrência. Consulte [metodologia](benchmarks/cenario-pedidos.md) e [medições originais](benchmarks/realistic-results.jsonl).

## Revisão de qualidade de código

A revisão funcional com Ruff e cobertura de testes foi concluída no [GitHub Actions](https://github.com/KetlenGeo/data-ingestion-framework/actions/runs/46547221139). Cobertura de linhas observada na revisão: 92%. A cobertura não comprova ausência de defeitos. A validação automática executa testes e análise estática em alterações de código; verificações de segurança e benchmarks podem ser acionadas manualmente em Actions. Os resultados históricos permanecem associados aos commits e ambientes originais.
