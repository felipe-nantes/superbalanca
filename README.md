# SuperBalança

Sistema para mensuração objetiva do consumo alimentar de pacientes em dieta via oral: fotografia e pesagem antes e depois da refeição, com pareamento pelo código lido na própria imagem.

**Estado atual:** estão prontos o teste da câmera (inspeção e importação do cartão, alvo e cartões para imprimir), o formulário do celular, publicado em https://superbalanca-formulario.vercel.app, e a planilha com o cálculo gravimétrico a partir do peso digitado. Tudo que depende de imagem — separação de cenas, leitura do visor da balança, modelo de visão computacional — será desenvolvido sobre as imagens reais da coleta.

## Instalação

Requisitos: Python 3.12 ou mais novo, [uv](https://docs.astral.sh/uv/) e `ffmpeg`/`ffprobe` no PATH.

```bash
git clone https://github.com/felipe-nantes/superbalanca.git
cd superbalanca
uv sync
git config core.hooksPath .githooks
```

O último comando ativa o gancho que impede commit de imagem, vídeo, planilha e PDF.

## Comandos

| Comando | O que faz |
| --- | --- |
| `uv run sb cartao inspecionar <pasta>` | Lista o conteúdo do cartão, identifica o formato de cada arquivo e consulta o ffprobe. Não altera nada. |
| `uv run sb cartao importar <pasta> --sessao <nome>` | Copia o cartão para a pasta de dados, confere por SHA-256 e grava o manifesto. Nunca sobrescreve. |
| `uv run sb cartao conferir <sessão>` | Confere uma sessão importada contra o manifesto. |
| `uv run sb video quadros <vídeo ou pasta>` | Extrai os quadros-chave dos vídeos (ou um quadro a cada N segundos, com `--a-cada`). O áudio nunca é extraído. |
| `uv run sb imagem medir <imagem ou pasta>` | Mede nitidez, exposição e cor; lê a escala do alvo de teste (px/mm) e o cartão de identificação. |
| `uv run sb imprimir alvo` | Gera o alvo de teste da câmera (PDF A4). |
| `uv run sb imprimir cartoes --de 1 --ate 8` | Gera cartões de identificação dobráveis (PRÉ de um lado, PÓS do outro). |
| `uv run sb registros importar <pacote.zip> --sessao <nome>` | Guarda na sessão o pacote exportado pelo formulário do celular. Nunca sobrescreve. |
| `uv run sb planilha gerar` | Pareia PRÉ e PÓS, calcula o consumo e grava `.xlsx` e `.csv` com as pendências. |
| `uv run sb calcular --pre 830 --pos 543.5 --tara 380` | Cálculo gravimétrico de uma refeição. |

`sb video quadros` ainda não foi executado em vídeo real da câmera; o formato dos arquivos do cartão só será conhecido no primeiro teste.

## Formulário do celular

Fica em [`formulario/`](formulario/index.html): uma página única, sem servidor, que guarda os registros no próprio aparelho e os exporta em um arquivo `.zip`. Cada registro é uma pesagem PRÉ ou PÓS de um cartão, com peso digitado, foto de segurança, tipo de refeição, dieta, consistência e intercorrências. As listas se ajustam em **Configurar**.

Endereço: **https://superbalanca-formulario.vercel.app**. A página é estática: registros e fotos ficam no aparelho e só saem pelo arquivo exportado. Nada é enviado à Vercel, e a política de segurança da página bloqueia qualquer conexão externa.

No celular: abrir o endereço no Chrome, com internet, e escolher **Adicionar à tela inicial**. Antes de cada coleta, conferir no rodapé da tela inicial do formulário a linha "Guardado neste aparelho: abre sem internet". Se aparecer "Ainda não guardado", abrir o formulário mais uma vez com internet.

Conferido no navegador do computador: PRÉ, PÓS, refeição perdida, edição, anulação e exportação, até a planilha. Conferido no endereço publicado, num Chrome sem janela em tamanho de celular: PRÉ, PÓS, exportação, instalação para uso sem internet e reabertura sem rede, sem bloqueios da política de segurança. Falta conferir em um celular: a foto pela câmera, a leitura do QR do cartão e o atalho na tela inicial.

### Publicar uma nova versão

1. Atualize `VERSAO` em `formulario/index.html` e `CACHE` em `formulario/sw.js`.
2. Publique com a [CLI da Vercel](https://vercel.com/docs/cli) a partir de uma cópia fora do repositório. Assim a CLI não oferece ligar o GitHub ao projeto:

   ```powershell
   $destino = Join-Path $env:TEMP "superbalanca-formulario"
   New-Item -ItemType Directory -Force $destino | Out-Null
   Copy-Item formulario\* $destino -Force
   vercel link --yes --project superbalanca-formulario --cwd $destino
   vercel deploy --prod --cwd $destino
   ```

3. Confira que o endereço serve exatamente os arquivos do repositório:

   ```powershell
   foreach ($f in "index.html", "sw.js", "manifest.webmanifest", "icone.svg") {
     $baixado = Join-Path $env:TEMP "sb-$f"
     Invoke-WebRequest "https://superbalanca-formulario.vercel.app/$f" -OutFile $baixado -UseBasicParsing
     "{0}: {1}" -f $f, ((Get-FileHash $baixado -Algorithm SHA1).Hash -eq (Get-FileHash "formulario\$f" -Algorithm SHA1).Hash)
   }
   ```

A tara de cada modelo de recipiente fica em `dados/taras.csv` (colunas `recipiente` e `tara_g`). Sem tara, a planilha traz a massa consumida e deixa os percentuais em branco, com a pendência anotada.

## Onde ficam os dados

Fora do repositório. O padrão é a pasta `dados` ao lado da pasta do repositório; a variável `SB_DATA_ROOT` muda o local. O programa recusa qualquer pasta de dados dentro do repositório.

```
dados/
  impressos/     alvo e cartões gerados
  relatorios/    relatórios de inspeção
  quadros/       quadros extraídos dos vídeos
  planilhas/     planilhas das avaliações
  taras.csv      tara de cada modelo de recipiente
  sessoes/<nome>/
    bruto/           cópia intocada do cartão, somente leitura
    manifesto.json   lista de arquivos com SHA-256
    registros/       pacotes exportados pelo formulário
```

## Regras do projeto

- **Só imagens reais.** Nada é desenvolvido, testado ou treinado com dados sintéticos.
- **Dados de pesquisa nunca entram no repositório.**
- **A gravimetria é a referência.** Leitura incoerente gera erro; nada é corrigido em silêncio.

## Documentos

- [Plano de desenvolvimento](docs/plano-desenvolvimento.md)
- [Roteiro do teste da câmera](docs/teste-camera.md)
- [Registro de decisões](docs/decisoes.md)

## Testes

```bash
uv run pytest
```

Os testes cobrem lógica pura (códigos, cálculo gravimétrico, manifesto de arquivos, registros, pareamento e planilha) e conferem que os impressos gerados têm marcadores legíveis e escala correta.
