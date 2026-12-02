# Registro de decisões

Entradas curtas, em ordem cronológica. Cada uma diz o que foi decidido e por quê.

## 2026-12-01

**Câmera e transferência das imagens.** A câmera é a Orbitronic Série EA (bateria, baixo consumo, app iCSee). Ela acorda por movimento e não transmite vídeo para o computador. As imagens saem pelo cartão microSD e são importadas depois da coleta.

**Peso lido da foto.** A balança não tem saída de dados. O visor fica dentro do quadro e o peso é lido da imagem. Com cartão de memória, uma captura que falhou só aparece no computador, depois que a refeição foi comida.

**Só imagens reais.** Nada é desenvolvido, testado ou treinado com dados sintéticos. O que depende de imagem espera o primeiro cartão real. Os testes automáticos ficam restritos a lógica pura e aos impressos gerados pelo projeto.

**Identificação por cartão na foto.** Cada avaliação usa um cartão numerado (`A001`, `A002`, ...) com uma face PRÉ e uma face PÓS. A câmera lê dois marcadores ArUco: o número da avaliação (dicionário 5x5 de 1000) e a fase (dicionário 4x4 de 50, identificadores 1 e 2). Os arquivos finais seguem o padrão do contrato (`P001_R01_PRE`). Motivo: o operador pega o próximo cartão da pilha, sem precisar de um cartão por participante. Falta definir como o número da avaliação se liga ao participante e à refeição.

**Dados fora do repositório.** Código no git; imagens, vídeos, planilhas e relatórios na pasta de dados. O programa recusa pasta de dados dentro do repositório e um gancho de commit bloqueia mídia.

**Sem banco de dados por enquanto.** Pastas por sessão com manifesto. Um banco só entra se o volume pedir.

**Formato do cartão: a confirmar.** Ferramentas de código aberto relatam que a linha XM/iCSee grava fluxo H.264/H.265 com blocos proprietários intercalados. A inspeção conta esses códigos como diagnóstico; a conversão só será escrita depois de vermos um arquivo real.

## 2026-12-02

**Formulário do celular abandonado.** Não será usado. Saíram do projeto o formulário, a publicação dele na Vercel, a importação dos registros exportados por ele e o pareamento e a planilha montados a partir desses registros. O código continua no histórico do git (commits `8142890` e `dd8b6f4`).
