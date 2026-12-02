# Registro de decisões

Entradas curtas, em ordem cronológica. Cada uma diz o que foi decidido e por quê.

## 2026-12-01

**Câmera e transferência das imagens.** A câmera é a Orbitronic Série EA (bateria, baixo consumo, app iCSee). Ela acorda por movimento e não transmite vídeo para o computador. As imagens saem pelo cartão microSD e são importadas depois da coleta.

**Peso lido da foto.** A balança não tem saída de dados. O visor fica dentro do quadro e o peso é lido da imagem. O formulário do celular pede também o peso digitado e uma foto de segurança: com cartão, uma captura que falhou só aparece no computador, depois que a refeição foi comida. A revisão humana cobre as divergências entre leitura e digitado.

**Só imagens reais.** Nada é desenvolvido, testado ou treinado com dados sintéticos. O que depende de imagem espera o primeiro cartão real. Os testes automáticos ficam restritos a lógica pura e aos impressos gerados pelo projeto.

**Identificação por cartão na foto.** Cada avaliação usa um cartão numerado (`A001`, `A002`, ...) com uma face PRÉ e uma face PÓS. A câmera lê dois marcadores ArUco: o número da avaliação (dicionário 5x5 de 1000) e a fase (dicionário 4x4 de 50, identificadores 1 e 2). O QR do cartão serve ao celular. O formulário liga o número da avaliação ao participante e à refeição, e os arquivos finais seguem o padrão do contrato (`P001_R01_PRE`). Motivo: o operador pega o próximo cartão da pilha, sem precisar de um cartão por participante.

**Dados fora do repositório.** Código no git; imagens, vídeos, planilhas e relatórios na pasta de dados. O programa recusa pasta de dados dentro do repositório e um gancho de commit bloqueia mídia.

**Sem banco de dados por enquanto.** Pastas por sessão com manifesto; planilha para a pesquisadora. Um banco só entra se o volume pedir.

**Formulário sem servidor.** O formulário do celular é uma página única que guarda tudo no aparelho e exporta um `.zip` com `registros.json` e as fotos de segurança. Não há conta, login nem serviço de terceiros no caminho dos dados. O celular exporta tudo de novo a cada vez; na importação, vale a versão editada por último de cada registro.

**Pareamento por ordem de horário.** Um PRÉ abre uma avaliação no seu cartão e o PÓS seguinte do mesmo cartão a fecha. O cartão pode ser reutilizado em outro dia sem misturar avaliações.

**Peso digitado é a fonte da planilha por enquanto.** A coluna `fonte_do_peso` registra isso. Quando a leitura do visor existir, ela entra ao lado, e a divergência vira pendência.

**Formato do cartão: a confirmar.** Ferramentas de código aberto relatam que a linha XM/iCSee grava fluxo H.264/H.265 com blocos proprietários intercalados. A inspeção conta esses códigos como diagnóstico; a conversão só será escrita depois de vermos um arquivo real.

## 2026-12-02

**Formulário publicado na Vercel.** Endereço: https://superbalanca-formulario.vercel.app. A página continua estática: registros e fotos ficam no aparelho e só saem pelo arquivo exportado. O `vercel.json` aplica uma política de segurança que bloqueia qualquer conexão externa, além de `noindex` e `no-referrer`. A publicação sai pela CLI da Vercel, a partir de uma cópia da pasta `formulario/` fora do repositório. Motivo: não ligar o GitHub ao projeto, porque essa integração não foi autorizada e a Vercel passaria a publicar a cada push.

**Instalação do service worker tolerante a falhas.** Nos testes no Chrome, a gravação do cache durante a instalação falhou de forma intermitente (`Entry already exists`, 2 de 6 execuções). Com `addAll`, uma falha derrubava a instalação inteira: o formulário não abriria sem internet, e ninguém saberia. Mudanças: cada arquivo é guardado separadamente, com até três tentativas; só respostas bem-sucedidas substituem a cópia guardada; e a tela inicial informa se o formulário já está guardado no aparelho.
