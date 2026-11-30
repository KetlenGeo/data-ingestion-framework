# Data Ingestion Framework

Implementação demonstrativa de ingestão incremental de eventos, com controle de progresso persistente e atualização idempotente do destino. Todos os dados são fictícios.

## Arquitetura

```mermaid
flowchart LR
    A[Eventos fictícios] --> B[Leitura incremental paginada]
    C[Checkpoint] --> B
    B --> D[Upsert transacional]
    D --> E[Destino]
    D --> C
    D --> F[Auditoria]
```

## Decisões técnicas

- Watermark baseado em uma sequência inteira única e crescente, com leitura ordenada por chave primária.
- Paginação por chave, sem OFFSET, limitando a quantidade de registros em memória por lote.
- Upsert condicionado à versão do evento, impedindo regressão do estado de uma entidade.
- Destino, checkpoint e auditoria confirmados na mesma transação. Falhas revertem o lote integralmente.
- Registro de intervalo, quantidade e instante de confirmação dos lotes bem-sucedidos.

## Execução opcional

Python 3.10 ou superior, sem dependências externas.

```bash
python ingestion.py
python -m unittest discover -s tests -v
```

O exemplo cria um banco SQLite local com três eventos fictícios de pedidos. Uma segunda execução não reprocessa os eventos já confirmados.

## Limitações e evolução

O exemplo usa uma única base SQLite, uma origem append-only e um pipeline. Pressupõe que eventos novos tenham sequência superior ao checkpoint, sem inserções tardias com sequência menor. Não implementa CDC, exclusões, watermark temporal composto, auditoria persistente de falhas nem reprocessamento administrativo. Em ambientes distribuídos, a estratégia de atomicidade precisa ser adaptada ao mecanismo de armazenamento e à orquestração. Não há benchmark de escala ou latência.

Os testes cobrem incrementalidade, idempotência, rollback, nova tentativa, eventos adicionais e parâmetros inválidos. A arquitetura é independente e utiliza exclusivamente dados fictícios.
