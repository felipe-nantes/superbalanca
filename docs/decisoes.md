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

**Estrutura da apresentação adotada.** O sistema segue a arquitetura e o modelo de dados da apresentação: computador da coleta, API, PostgreSQL com as imagens como objetos, e painel. Cada refeição é um registro com `meal_id`, com medições PRÉ e PÓS, imagens, gravimetria, metadados para IA e eventos operacionais. Substitui "Sem banco de dados por enquanto".

**Identificação sem cadastro prévio.** Não há como cadastrar participante nem refeição antes da coleta, e quem coleta é a equipe da HeatOn. A equipe usa os cartões reutilizáveis (`A001`) na foto; a refeição nasce do pareamento PRÉ→PÓS do mesmo cartão, em ordem de horário; o vínculo com o participante, o número da refeição e os dados de dieta é feito pela equipe no painel, depois da importação.

**Imagens como objetos numa pasta local.** A imagem pública do MinIO não está mais disponível (Docker Hub e quay.io recusaram o download em 02/12/2026). As imagens ficam em `<dados>/plataforma/objetos`, endereçadas pelo SHA-256, atrás de uma interface de armazenamento de objetos: um servidor S3 entra no lugar sem mudar a API. A pasta de dados já entra no backup.

**Medição é um evento de captura.** Com a câmera de cartão, um vídeo tem vários quadros da mesma bandeja. Cada medição reúne os quadros de um arquivo com o mesmo cartão e fase, e um deles é o escolhido. Quadros sem cartão lido ficam à parte, para a equipe ligar no painel.

**Peso lido na imagem pela equipe, por enquanto.** Até existir a leitura automática do visor, escrita sobre as imagens reais, a equipe digita no painel o peso que vê no visor do quadro escolhido (`weight_source = equipe`). Nenhuma escolha automática de quadro: também depende das imagens reais.

**Horário provisório pela data do arquivo.** O horário de cada quadro é a data de modificação do arquivo no cartão, preservada na importação. O pareamento depende dessa ordem; o horário real sai do formato do cartão, no bloco 4.

**Portas locais.** Banco em 127.0.0.1:5433, API em 8350 e painel em 8351; a 8000 já estava ocupada neste computador. O painel roda sem estatísticas de uso e sem o botão de publicar na nuvem do Streamlit.

**Backup verificado.** `sb backup copiar` grava antes a cópia do banco (`pg_dump`, com o nome fixo `plataforma/banco/superbalanca.sql`) e copia a pasta de dados para `<destino>/superbalanca-backup`. Arquivos novos ou alterados são conferidos por SHA-256 e ficam somente leitura no destino; a versão anterior de um arquivo alterado vai para `versoes/<data-hora>/`; nada é apagado. O nome fixo deixa o histórico do banco nas versões do backup. O `pg_dump` sorteia a cada execução a chave das linhas `\restrict`/`\unrestrict` (correção de segurança de 2025); a comparação ignora só essas linhas, para o backup não guardar versão nova de um banco que não mudou. Sem o banco no ar, o backup termina com erro, para um backup incompleto não passar despercebido. A restauração foi testada numa base descartável.
