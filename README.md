# SuperBalança

Sistema para mensuração objetiva do consumo alimentar de pacientes em dieta via oral: fotografia e pesagem antes e depois da refeição, com pareamento pelo código lido na própria imagem.

**Estado atual:** estão prontos o teste da câmera (inspeção e importação do cartão, alvo e cartões para imprimir), o cálculo gravimétrico e a plataforma de dados da apresentação: banco PostgreSQL, API, painel e envio das sessões do cartão. Tudo que depende de imagem — separação de cenas, leitura do visor da balança, modelo de visão computacional — será desenvolvido sobre as imagens reais da coleta.

## Instalação

Requisitos: Python 3.12 ou mais novo, [uv](https://docs.astral.sh/uv/), `ffmpeg`/`ffprobe` no PATH e, para a plataforma, o [Docker Desktop](https://www.docker.com/products/docker-desktop/).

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
| `uv run sb plataforma subir` | Sobe o PostgreSQL no Docker e aplica as migrações do esquema. |
| `uv run sb plataforma api` | Inicia a API em http://127.0.0.1:8350. |
| `uv run sb plataforma painel` | Abre o painel em http://127.0.0.1:8351. |
| `uv run sb enviar <sessão>` | Envia à plataforma uma sessão importada do cartão: quadros, leitura do cartão e medidas de qualidade; no fim, pareia. |
| `uv run sb plataforma copiar-banco` | Grava a cópia do banco (`pg_dump`) em `dados/plataforma/banco/superbalanca.sql`. |
| `uv run sb plataforma parar` | Para o banco. Os dados ficam no volume do Docker. |
| `uv run sb backup copiar <destino>` | Grava a cópia do banco e copia a pasta de dados para `<destino>/superbalanca-backup`, conferindo cada arquivo por SHA-256. Nada é apagado no destino. |
| `uv run sb backup conferir <destino>` | Confere o backup contra o manifesto: arquivos faltando, alterados ou com cópia interrompida. |

`sb video quadros` e `sb enviar` ainda não foram executados em vídeo real da câmera; o formato dos arquivos do cartão só será conhecido no primeiro teste.

## Plataforma de dados

Segue a arquitetura e o modelo de dados da apresentação. Cada refeição é uma unidade digital (`meal_id`) em que se penduram as medições PRÉ e PÓS, as imagens, a gravimetria, os metadados e os eventos operacionais.

| Camada | Aqui |
| --- | --- |
| Aquisição | Câmera de cartão de memória, balança com o visor no quadro e cartão de identificação (`A001`, face PRÉ e face PÓS) |
| Computador da coleta | `sb cartao importar` e `sb enviar`: extração dos quadros, leitura do cartão, medidas de qualidade |
| Serviço | API FastAPI ([`api/app.py`](src/superbalanca/api/app.py)): ingestão, pareamento PRÉ→PÓS, gravimetria, exportação |
| Persistência | PostgreSQL 16 no Docker, com esquema versionado (Alembic, pasta [`migrations/`](migrations)); imagens como objetos endereçados pelo SHA-256 |
| Consumo | Painel Streamlit ([`dashboard.py`](src/superbalanca/dashboard.py)), que só fala com a API |

Fluxo depois de cada coleta:

1. `uv run sb plataforma subir`, `uv run sb plataforma api` e `uv run sb plataforma painel` (cada um em seu terminal; o banco continua no ar entre os dias).
2. `uv run sb cartao importar <pasta do cartão> --sessao <nome>` e `uv run sb enviar <nome>`.
3. No painel, em **Medições**: ligar ao cartão os quadros em que ele não foi lido, escolher o quadro de cada medição e informar o peso do visor lido na imagem.
4. Em **Refeições**: ligar cada refeição ao participante (`P001`), ao número da refeição e aos dados de dieta, recipiente e falhas operacionais. A gravimetria é recalculada a cada mudança.
5. Em **Exportar**: o banco pareado, uma linha por refeição, com os campos do modelo de dados e os códigos do contrato (`P001_R01_PRE`, `P001_P01_PRE`).
6. `uv run sb backup copiar <disco externo>` (veja [Backup](#backup)).

O pareamento percorre as medições em ordem de horário: um PRÉ abre uma refeição no seu cartão e o PÓS seguinte do mesmo cartão a fecha. Não há cadastro prévio. A equipe liga a refeição ao participante no painel, depois da importação.

Tudo escuta só em `127.0.0.1`. Variáveis de ambiente, todas opcionais:

| Variável | Padrão |
| --- | --- |
| `SB_DATABASE_URL` | `postgresql+psycopg://superbalanca:superbalanca-local@127.0.0.1:5433/superbalanca` |
| `SB_OBJECTS_ROOT` | `<dados>/plataforma/objetos` |
| `SB_API_URL` | `http://127.0.0.1:8350` |
| `SB_DB_PASSWORD` | `superbalanca-local` (senha do contêiner; ajuste `SB_DATABASE_URL` junto) |

## Onde ficam os dados

Fora do repositório. O padrão é a pasta `dados` ao lado da pasta do repositório; a variável `SB_DATA_ROOT` muda o local. O programa recusa qualquer pasta de dados dentro do repositório. O banco fica no volume `superbalanca_banco` do Docker; o backup grava antes uma cópia dele na pasta de dados.

```
dados/
  impressos/     alvo e cartões gerados
  relatorios/    relatórios de inspeção
  quadros/       quadros extraídos dos vídeos
  sessoes/<nome>/
    bruto/           cópia intocada do cartão, somente leitura
    manifesto.json   lista de arquivos com SHA-256
  plataforma/
    objetos/         imagens enviadas à plataforma, por SHA-256
    banco/           cópia do banco (superbalanca.sql, pg_dump)
```

## Backup

Depois de cada dia de coleta, com o disco externo conectado (aqui, `E:\`):

```powershell
uv run sb backup copiar E:\
uv run sb backup conferir E:\
```

O backup grava antes a cópia do banco e copia a pasta de dados inteira para `E:\superbalanca-backup`. O que é novo ou mudou vai para `atual/`, conferido por SHA-256 e somente leitura. A versão anterior de um arquivo alterado vai para `versoes/<data-hora>/`. Nada é apagado no destino. Sem o banco no ar, o comando avisa e termina com erro; `--sem-banco` dispensa a cópia do banco. Um backup no mesmo disco da pasta de dados protege contra apagamento, não contra perda do disco.

Para restaurar o banco numa base nova, sem tocar na atual:

```powershell
docker compose -f infra/docker-compose.yml exec -T banco createdb -U superbalanca superbalanca_restaurado
docker compose -f infra/docker-compose.yml cp E:\superbalanca-backup\atual\plataforma\banco\superbalanca.sql banco:/tmp/restaurar.sql
docker compose -f infra/docker-compose.yml exec -T banco psql -U superbalanca -d superbalanca_restaurado -v ON_ERROR_STOP=1 -f /tmp/restaurar.sql
```

As imagens estão em `atual/plataforma/objetos`; basta copiá-las de volta para `dados/plataforma/objetos`.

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

Os testes cobrem lógica pura (códigos, cálculo gravimétrico, manifesto de arquivos, pareamento e regras da API) e conferem que os impressos gerados têm marcadores legíveis e escala correta. Os testes da API usam SQLite em memória; com `SB_TEST_DATABASE_URL` apontando para uma base PostgreSQL descartável, rodam no PostgreSQL.
