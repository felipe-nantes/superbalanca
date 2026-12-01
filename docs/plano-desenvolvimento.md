# Plano de desenvolvimento

Versão de 01/12/2026. Substitui o plano aprovado na mesma data em um ponto: **não se usa dado sintético em nada**. Tudo que olha para imagem é desenvolvido e validado com as imagens reais da coleta.

## Contexto

O contrato HeatOn × Juliana C. Namba Fabene (entrega final em 10/05/2027) exige um sistema câmera-balança padronizado, testes simulados (30 cenários × 3 ciclos), POP, coleta no HU de Maringá, banco pareado pré/pós, painel, backup e um método de visão computacional para um tipo de refeição.

Decisões fixas:

1. **Câmera:** Orbitronic Série EA, bateria/baixo consumo, app iCSee.
2. **As imagens saem pelo cartão microSD** e são importadas no computador depois da coleta.
3. **O peso é lido da própria foto** (visor da balança dentro do quadro).
4. **No hospital, o registro é feito em formulário no celular.**
5. **Só imagens reais.**

## Arquitetura

- Captura offline, processamento em lote no computador.
- Cada quadro é um registro completo: alimento, visor da balança e cartão de identificação. O pareamento pré/pós é pelo código lido na imagem.
- Cartão numerado por avaliação (`A001`), com face PRÉ e face PÓS: dois marcadores ArUco para a câmera, QR para o celular. Etiqueta com o mesmo número no recipiente.
- O formulário pede também o peso digitado e uma foto de segurança. A revisão humana cobre as divergências entre o peso lido e o digitado.
- Placa-base com marcadores nos cantos, encaixes da balança e do cartão, e luz própria difusa.
- Quadros-chave do vídeo (ou fotos, se a câmera gravar foto no cartão) como fonte das imagens.
- Dados fora do repositório: pastas por sessão com manifesto, planilha para a pesquisadora, relatórios em HTML.

## Ordem de execução

| Bloco | O que entra | Precisa de imagem real? | Estado |
| --- | --- | --- | --- |
| 1. Fundação e teste da câmera | Repositório; comando `sb`; inspeção e importação do cartão; extração de quadros; medidas de imagem; alvo e cartões para imprimir; roteiro do teste | Só para executar em vídeo da câmera | Feito |
| 2. Registros e operação | Formulário offline do celular; planilha e painel a partir dos registros; pareamento e cálculo gravimétrico; backup verificado | Não | Formulário, importação e planilha feitos; faltam painel, backup e a publicação do formulário |
| 3. Protocolo e documentos | POP, checklists de treinamento e de campo, manuais | Rascunho não; fechamento sim | A seguir |
| 4. Pipeline de imagem | Conversão do formato real do cartão; separação de cenas; melhor quadro; leitura do visor; controle de qualidade | Sim: começa com o cartão do teste | Aguarda P1 |
| 5. IA | Separação treino/avaliação por participante; linha de base e um modelo pequeno; relatório de erros | Sim: só com a coleta | Aguarda P4 |

## Pontos que dependem do mundo físico

| Ponto | O que é feito | O que destrava |
| --- | --- | --- |
| P1. Teste da câmera | Roteiro em [teste-camera.md](teste-camera.md); pasta com o conteúdo do cartão | Bloco 4; altura, modo de gravação e tamanho do cartão |
| P2. Bancada | Placa e cartões impressos; balança e recipiente reais; ensaio de 20 pares pré/pós | Leitura do visor calibrada; POP fechado |
| P3. Testes simulados | 30 cenários × 3 ciclos no hospital | Relatório de estabilidade; libera a coleta clínica |
| P4. Coleta | Coleta com pacientes e coleta controlada da refeição do treino | Banco pareado; bloco 5 |
| P5. Fechamento | Treino, relatórios e pacote de entrega | Entrega final |

## Riscos e tratamento

| Risco | Tratamento |
| --- | --- |
| Visor pequeno demais para a lente | Balança escolhida pelo visor: dígitos grandes, posição fixa perto do centro do quadro |
| Recipiente encobre o visor | Verificado em P1; balança com visor destacado se preciso |
| Captura pré perdida sem ninguém notar | Peso digitado e foto de segurança em toda captura |
| Infravermelho apaga o LCD; reflexos | Luz própria difusa; modo colorido forçado |
| Áudio, mãos e leito no vídeo; nuvem do app | Microfone e nuvem desligados; áudio nunca extraído; só os quadros escolhidos entram no banco |
| Itens diferentes entre pré e pós (tampa, talher) | Regra no POP; alerta quando o pós pesa mais que o pré |
| Cartão não abre no Windows | Baixar os arquivos pela rede local ou exportar pelo app |
| Formato proprietário nos arquivos | Inspeção mostra os bytes; conversão escrita sobre o arquivo real |

## Pendências com a pesquisadora

- Balança escolhida pelo visor: dígitos grandes, voltado para cima, não encoberto, sem desligamento rápido, resolução de 1 g.
- Recipiente real e tipo de refeição do treinamento (cláusula 6.3).
- Cronograma de Coletas e total de datas (cláusula 15.2); acesso para os testes simulados.
- Confirmar que o protocolo aprovado cobre este arranjo de câmera na unidade.
- Vídeos brutos do cartão: o que é guardado e por quanto tempo.
