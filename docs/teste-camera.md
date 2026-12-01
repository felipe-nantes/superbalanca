# Roteiro do teste da câmera

O teste responde, com a câmera real, se o arranjo "câmera + cartão + visor na foto" funciona. Leva uma tarde. A pasta com o conteúdo do cartão é o primeiro conjunto de imagens reais do projeto: todo o desenvolvimento seguinte parte dela.

## Material

- Câmera Orbitronic Série EA com a fonte, cartão microSD e celular com o app iCSee
- Alvo impresso em tamanho real: `dados/impressos/alvo-teste-camera.pdf` (conferir a régua de 100 mm)
- Dois cartões de identificação recortados e dobrados: `dados/impressos/cartoes_A001-A008.pdf`
- A balança que será usada no estudo e o recipiente real (marmita ou bandeja)
- Trena, suporte para apontar a câmera para baixo e uma luminária
- Dez objetos de pesos diferentes
- Papel e caneta para escrever a altura e mostrar à câmera

## Passos

1. **Câmera.** Parear no iCSee e ligar na fonte. No app, escolher a resolução máxima e o modo dia/colorido. **Desligar nuvem, notificações e microfone.** Tirar print de todas as telas de configuração: firmware, modos de gravação (contínua ou só por movimento), duração do clipe, sensibilidade do sensor e se existe foto gravada no cartão.
2. **Cartão.** Formatar o cartão pela câmera. Gravar três clipes por movimento, cinco minutos de gravação contínua (se a opção existir) e uma foto tirada pelo app.
3. **Altura.** Câmera apontada para baixo, com a lente a 30, 40, 50, 60 e 80 cm da mesa. Em cada altura: mostrar à câmera um papel com a altura escrita; deixar o alvo parado no centro por 15 s; depois deixar o alvo parado na borda do quadro por 15 s.
4. **Visor.** Na melhor altura, pôr a balança no lugar com o recipiente real em cima. O visor continua visível de cima? Pesar dez cargas diferentes, 15 s cada, anotando na ficha o peso exibido. Cronometrar quanto tempo o visor fica aceso. Repetir três cargas com a luminária acesa e três com a luz do ambiente apagada.
5. **Gatilho.** Vinte colocações do recipiente, com o cartão `A001-PRE` ao lado, a cada 30 s, deixando a cena parada por 10 s. Anotar a hora de cada colocação.
6. **Sem rede.** Desligar o Wi-Fi e repetir cinco colocações.
7. **Retirada.** Desligar a câmera, tirar o cartão e copiar todo o conteúdo para uma pasta do computador. Se o Windows pedir para formatar o cartão, **não formatar**: anotar a mensagem.

## No computador

```bash
uv run sb cartao inspecionar "C:\caminho\da\copia-do-cartao"
uv run sb cartao importar "C:\caminho\da\copia-do-cartao" --sessao teste-camera-01
uv run sb video quadros "C:\Users\profurg\Desktop\SuperBalanca\dados\sessoes\teste-camera-01\bruto"
uv run sb imagem medir "C:\Users\profurg\Desktop\SuperBalanca\dados\quadros\<pasta gerada>"
```

O primeiro comando diz o que a câmera grava e se os arquivos abrem. Se o ffprobe não ler os vídeos, o relatório mostra os primeiros bytes e os códigos de início de cada arquivo; é com isso que a conversão será escrita.

## Ficha de resultados

| Item | Anotação |
| --- | --- |
| Firmware e modelo exibidos no app | |
| Resolução e quadros por segundo escolhidos | |
| Modos de gravação disponíveis | |
| Duração do clipe por movimento | |
| A foto do app foi para o cartão ou para o celular? | |
| Gravou com o Wi-Fi desligado? | |
| Altura escolhida (cm) | |
| O visor fica visível com o recipiente em cima? | |
| Tempo até o visor apagar (s) | |
| A imagem ficou colorida com a luz apagada? | |
| O Windows abriu o cartão normalmente? | |

Cargas do passo 4 (peso exibido no visor):

| Carga | Peso anotado (g) | Luz |
| --- | --- | --- |
| 1 | | ambiente |
| 2 | | ambiente |
| 3 | | ambiente |
| 4 | | ambiente |
| 5 | | ambiente |
| 6 | | ambiente |
| 7 | | ambiente |
| 8 | | ambiente |
| 9 | | ambiente |
| 10 | | ambiente |
| 11 | | luminária |
| 12 | | luminária |
| 13 | | luminária |
| 14 | | luz apagada |
| 15 | | luz apagada |
| 16 | | luz apagada |

Colocações do passo 5: anotar a hora de cada uma (20 linhas) e, no passo 6, as cinco sem rede.

## Critérios para aprovar a câmera (propostas)

Os critérios são medidos nas imagens deste teste; não há número de corte herdado de simulação.

- Todos os arquivos do cartão são lidos sem programa do fabricante.
- Uma pessoa lê o visor sem erro em todas as capturas do passo 4, comparando com o peso anotado.
- O visor fica visível com o recipiente real em cima.
- Os marcadores do cartão são lidos em todas as colocações do passo 5.
- Pelo menos 19 das 20 colocações geram cena utilizável.
- A imagem fica colorida sob a luz da bancada.
- A câmera grava sem internet.

Reprovou no visor: trocar a balança. Reprovou nos arquivos ou no gatilho: gravar pelo app do celular, ou trocar a câmera (decisão e custo da pesquisadora, cláusula 6.2 do contrato).
