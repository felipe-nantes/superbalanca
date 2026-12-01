# SuperBalança — regras do projeto

- **Nada de dados sintéticos.** Não gerar imagens, vídeos, leituras de visor nem sessões simuladas para desenvolver, testar ou treinar. Tudo que olha para pixel é desenvolvido e validado com as imagens reais da coleta. Os testes automáticos cobrem só lógica pura (códigos, cálculo gravimétrico, manifesto de arquivos) e os impressos gerados pelo próprio projeto.
- **Dados de pesquisa nunca entram no repositório.** Imagens, vídeos, planilhas e relatórios ficam na pasta de dados (`../dados` ou `SB_DATA_ROOT`). O gancho `.githooks/pre-commit` bloqueia mídia; ative com `git config core.hooksPath .githooks`.
- **A gravimetria é a referência do estudo.** Leituras incoerentes geram erro; nada é corrigido nem arredondado em silêncio.
- **Sem limiares inventados.** Critérios de qualidade e de desempenho saem de medidas feitas nas imagens reais.
- **Privacidade.** As imagens mostram só alimento e recipiente. O áudio dos vídeos nunca é extraído. Registros usam códigos, nunca nomes.
- Comandos, mensagens e documentos em português; identificadores de código em inglês.
- Decisões que mudam o desenho do sistema vão para `docs/decisoes.md`.
- Commits na autoria `felipe-nantes`, sem linhas de atribuição.
