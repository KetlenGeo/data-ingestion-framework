# Cenário de ingestão de pedidos fictícios

Cada registro representa um pedido com 13 atributos em JSON: identificadores, data, status, quantidade, preços em centavos, moeda, canal, loja, referência opcional e descrição. A distribuição de clientes é desigual. O destino permanece no formato chave, versão e payload do carregador SQLite.

O teste funcional simula carga inicial, reenvio, atualizações e novos registros, versões antigas, exclusões lógicas e físicas, snapshot completo, proteção contra snapshot vazio e rollback por duplicidade. Outro teste valida watermark composto, replay, falha do consumidor e recuperação.

O benchmark usa três repetições por modo e volume, com banco e processo novos por repetição. Append insere N pedidos em destino vazio; overwrite substitui N pedidos existentes; upsert atualiza metade das chaves e insere metade; merge aplica um snapshot completo com metade das chaves novas e metade atualizadas, excluindo as ausentes. A medição inclui serialização JSON, staging, escrita, auditoria e commit. Preparação e validação integral de cada chave, versão e payload ficam fora do cronômetro. RSS inclui o processo inteiro. Os modos têm trabalhos distintos, portanto não são algoritmos equivalentes. Não mede leitura remota, distribuição em cluster ou o custo de soft delete isoladamente.

```bash
python benchmark_realistic.py --sizes 10000 100000 1000000 --repeats 3
```

Resultados serão incorporados após confirmação da execução.
