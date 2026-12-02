# Plano de desenvolvimento

Versão de 02/12/2026. A estrutura segue a arquitetura e o modelo de dados da apresentação "Do protótipo à plataforma". Continua valendo a regra de 01/12: **não se usa dado sintético em nada**; tudo que olha para imagem é desenvolvido e validado com as imagens reais da coleta.

## Contexto

O contrato HeatOn × Juliana C. Namba Fabene (entrega final em 10/05/2027) exige um sistema câmera-balança padronizado, testes simulados (30 cenários × 3 ciclos), POP, coleta no HU de Maringá, banco pareado pré/pós, painel, backup e um método de visão computacional para um tipo de refeição.

Decisões fixas:

1. **Câmera:** Orbitronic Série EA, bateria/baixo consumo, app iCSee.
2. **As imagens saem pelo cartão microSD** e são importadas no computador depois da coleta.
3. **O peso é lido da própria foto** (visor da balança dentro do quadro).
4. **Só imagens reais.**
5. **Estrutura da apresentação:** banco PostgreSQL, API e painel; cada refeição é um registro com `meal_id`.
6. **Sem cadastro prévio:** a equipe da HeatOn faz a coleta com cartões reutilizáveis na foto e liga cada refeição ao participante no painel, depois da importação.

## Arquitetura

| Camada | O que faz |
| --- | --- |
| Aquisição | Câmera superior, balança com o visor no quadro e cartão de identificação (`A001`, face PRÉ e face PÓS: dois marcadores ArUco e um QR com o mesmo número). Placa-base com marcadores nos cantos e luz própria difusa. |
| Computador da coleta | `sb cartao importar` copia o cartão com manifesto SHA-256; `sb enviar` extrai os quadros, lê o cartão, mede a qualidade e envia tudo à API. |
| Serviço | API FastAPI: ingestão, pareamento PRÉ→PÓS por cartão e horário, gravimetria, exportação. Única porta de escrita no banco e nos objetos. |
| Persistência | PostgreSQL 16 no Docker, esquema versionado com Alembic; imagens como objetos endereçados pelo SHA-256 na pasta de dados. |
| Consumo | Painel Streamlit: revisão das medições, vínculo da refeição com o participante, recipientes e taras, exportação do banco pareado. |
| Inteligência | Leitura do visor, escolha do quadro e IA: só depois das imagens reais (blocos 4 e 5). |

Modelo de dados: participante → refeição (`meal_id`) → medições PRÉ e PÓS (uma por bandeja, fase e arquivo do cartão) → imagens (os quadros, um escolhido por medição); gravimetria, metadados para IA e eventos operacionais pendurados na refeição. Nomes nunca entram no banco, só códigos.

## Ordem de execução

| Bloco | O que entra | Precisa de imagem real? | Estado |
| --- | --- | --- | --- |
| 1. Fundação e teste da câmera | Repositório; comando `sb`; inspeção e importação do cartão; extração de quadros; medidas de imagem; alvo e cartões para imprimir; roteiro do teste | Só para executar em vídeo da câmera | Feito |
| 2. Plataforma de dados | Banco com o modelo da apresentação; API; painel; envio das sessões; cópia do banco; backup verificado da pasta de dados | Não para a estrutura; sim para exercitar o fluxo inteiro | Feito e conferido com o banco vazio, inclusive backup e restauração; o fluxo completo roda no primeiro cartão real |
| 3. Protocolo e documentos | POP, checklists de treinamento e de campo, manuais | Rascunho não; fechamento sim | A seguir |
| 4. Pipeline de imagem | Conversão do formato real do cartão; horário real de cada arquivo; separação de cenas; escolha do quadro; leitura do visor; controle de qualidade | Sim: começa com o cartão do teste | Aguarda P1 |
| 5. IA | Separação treino/avaliação por participante; linha de base e um modelo pequeno; relatório de erros | Sim: só com a coleta | Aguarda P4 |

## Pontos que dependem do mundo físico

| Ponto | O que é feito | O que destrava |
| --- | --- | --- |
| P1. Teste da câmera | Roteiro em [teste-camera.md](teste-camera.md); pasta com o conteúdo do cartão | Bloco 4; altura, modo de gravação e tamanho do cartão; primeiro `sb enviar` real |
| P2. Bancada | Placa e cartões impressos; balança e recipiente reais; ensaio de 20 pares pré/pós | Leitura do visor calibrada; POP fechado |
| P3. Testes simulados | 30 cenários × 3 ciclos no hospital | Relatório de estabilidade; libera a coleta clínica |
| P4. Coleta | Coleta com pacientes e coleta controlada da refeição do treino | Banco pareado; bloco 5 |
| P5. Fechamento | Treino, relatórios e pacote de entrega | Entrega final |

## Riscos e tratamento

| Risco | Tratamento |
| --- | --- |
| Visor pequeno demais para a lente | Balança escolhida pelo visor: dígitos grandes, posição fixa perto do centro do quadro |
| Recipiente encobre o visor | Verificado em P1; balança com visor destacado se preciso |
| Captura pré perdida sem ninguém notar | A definir: com cartão de memória, a falha só aparece no computador. O painel mostra, logo depois da importação, as refeições aguardando PÓS e os quadros sem cartão |
| Infravermelho apaga o LCD; reflexos | Luz própria difusa; modo colorido forçado |
| Áudio, mãos e leito no vídeo; nuvem do app | Microfone e nuvem desligados; áudio nunca extraído; só os quadros entram na plataforma |
| Itens diferentes entre pré e pós (tampa, talher) | Regra no POP; a gravimetria acusa quando o pós pesa mais que o pré |
| Cartão não abre no Windows | Baixar os arquivos pela rede local ou exportar pelo app |
| Formato proprietário nos arquivos | Inspeção mostra os bytes; conversão escrita sobre o arquivo real |
| Horário dos quadros vem da data do arquivo | Provisório; o horário real sai do formato do cartão no bloco 4 |
| Banco só no volume do Docker | `sb backup copiar` grava antes a cópia do banco na pasta de dados e guarda as versões anteriores; restauração testada |
| Imagem pública do MinIO indisponível | Objetos numa pasta local com a mesma interface; S3 ou MinIO entram quando a TI do hospital definir |

## Pendências com a pesquisadora

- Balança escolhida pelo visor: dígitos grandes, voltado para cima, não encoberto, sem desligamento rápido, resolução de 1 g.
- Recipiente real e tipo de refeição do treinamento (cláusula 6.3).
- Cronograma de Coletas e total de datas (cláusula 15.2); acesso para os testes simulados.
- Confirmar que o protocolo aprovado cobre este arranjo de câmera na unidade.
- Vídeos brutos do cartão: o que é guardado e por quanto tempo.
