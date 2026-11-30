# Benchmark local das estratégias de escrita

## Objetivo e metodologia

Medição realizada em 30/11/2026 sobre a implementação de `load_modes.py` do commit `e955bc70e66747d5840f8d5dba5894b420b70bd3`. São 12 cenários com três repetições cada, totalizando 36 execuções medidas, com dados inteiramente fictícios.

Ambiente de execução: Linux x86_64 (kernel 6.18.57), Python 3.13.5, SQLite 3.46.1, Intel Xeon Platinum 8573C. Ambiente virtualizado compartilhado; não houve isolamento de CPU ou controle de cache do sistema operacional.

Cada repetição usa processo Python e banco SQLite temporário independentes. O destino é previamente populado quando aplicável. O cronômetro mede a chamada de carga completa, incluindo geração dos registros de entrada, staging, escrita, auditoria e commit; exclui preparação do destino e validação posterior. Não há alteração de PRAGMAs para favorecer desempenho.

| Operação | Cenário |
| --- | --- |
| Append | N inserções em destino inicialmente vazio |
| Overwrite | Substituição de N registros existentes por N registros atualizados |
| Upsert | Atualização de N chaves existentes |
| Merge | Snapshot completo de N registros, com 50% de atualizações, 50% de inserções novas e 50% de exclusões físicas em relação ao destino inicial |

Após cada execução, o benchmark confirma N registros no destino e versão 2 em todos eles. Essas verificações são complementares aos testes funcionais e não constituem prova completa de integridade.

## Resultados

| Modo | Registros de entrada | Mediana (s) | Registros de entrada/s | Pico máximo RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| append | 10000 | 0.032 | 309183 | 96.0 |
| overwrite | 10000 | 0.032 | 308651 | 96.0 |
| upsert | 10000 | 0.032 | 309395 | 96.0 |
| merge | 10000 | 0.050 | 200705 | 96.3 |
| append | 100000 | 0.298 | 336096 | 99.1 |
| overwrite | 100000 | 0.295 | 338715 | 99.1 |
| upsert | 100000 | 0.323 | 309331 | 99.1 |
| merge | 100000 | 0.429 | 233321 | 100.3 |
| append | 1000000 | 3.501 | 285670 | 99.1 |
| overwrite | 1000000 | 3.792 | 263708 | 99.0 |
| upsert | 1000000 | 3.815 | 262119 | 99.1 |
| merge | 1000000 | 4.823 | 207355 | 110.9 |

Os tempos individuais e as contagens de operações afetadas estão no arquivo [resultados.csv](resultados.csv).

## Interpretação e limitações

- O throughput é calculado sobre registros recebidos, não sobre a soma de inserções, atualizações e exclusões. Os modos executam trabalhos diferentes e não devem ser tratados como uma comparação controlada de algoritmos equivalentes.
- O merge inclui comparação com snapshot completo e remoção de chaves ausentes. É mais custoso nos cenários medidos, mas não se pode generalizar para qualquer distribuição ou tamanho de registro.
- RSS é o pico de memória residente do processo inteiro, incluindo preparação e validação, não a alocação incremental isolada do carregador. Não inclui integralmente cache de arquivos do sistema operacional. No Windows, essa métrica não está disponível no script.
- As cargas usam chaves textuais curtas e payloads pequenos, um único escritor e a configuração padrão de SQLite. Não foram medidos concorrência, leitura de fontes remotas, soft delete, replay, latência distribuída ou consumo de disco.
- Três repetições fornecem uma estimativa exploratória, não uma garantia de desempenho. Não houve comparação com uma implementação de referência anterior que permita afirmar ganho percentual de otimização.
- Os cenários de 100 mil e 1 milhão foram executados em invocações separadas quando necessário, preservando três amostras por modo. Resultados dependem do ambiente e podem variar.

## Reprodução

A partir da raiz do repositório, com Python 3.10 ou superior:

```bash
python benchmark.py --sizes 10000 100000 1000000 --repeats 3
```

A saída JSONL registra metadados, amostras individuais, medianas e pico de RSS. O benchmark é opcional e não faz parte da execução padrão dos testes do CI, evitando transformar a medição em um teste instável de desempenho.
