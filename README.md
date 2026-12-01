# SuperBalança

Sistema para mensuração objetiva do consumo alimentar de pacientes em dieta via oral: fotografia e pesagem antes e depois da refeição, com pareamento pelo código lido na própria imagem.

**Estado atual (bloco 1):** ferramentas para inspecionar e importar o cartão de memória da câmera e para preparar o teste da câmera (alvo e cartões de identificação para imprimir). Tudo que depende de imagem — separação de cenas, leitura do visor da balança, modelo de visão computacional — será desenvolvido sobre as imagens reais da coleta.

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
| `uv run sb calcular --pre 830 --pos 543.5 --tara 380` | Cálculo gravimétrico de uma refeição. |

`sb video quadros` ainda não foi executado em vídeo real da câmera; o formato dos arquivos do cartão só será conhecido no primeiro teste.

## Onde ficam os dados

Fora do repositório. O padrão é a pasta `dados` ao lado da pasta do repositório; a variável `SB_DATA_ROOT` muda o local. O programa recusa qualquer pasta de dados dentro do repositório.

```
dados/
  impressos/     alvo e cartões gerados
  relatorios/    relatórios de inspeção
  quadros/       quadros extraídos dos vídeos
  sessoes/<nome>/
    bruto/           cópia intocada do cartão, somente leitura
    manifesto.json   lista de arquivos com SHA-256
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

Os testes cobrem lógica pura (códigos, cálculo gravimétrico, manifesto de arquivos) e conferem que os impressos gerados têm marcadores legíveis e escala correta.
