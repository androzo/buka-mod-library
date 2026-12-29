# buka-mod-library

Mods de GTA VI (modo história, offline, versão 1.0.2.1 de Xbox Series) e as ferramentas para remodelar peças que já
existem no jogo.

## Pastas

| Pasta | O que tem |
|---|---|
| `pecas/<nome>/` | Uma peça remodelada: `peca.json` (de onde ela sai no jogo) e `modelar.py` (o que muda nela) |
| `mods/<nome>/` | Um mod completo, com o seu próprio `MOD.md` |
| `ferramentas/` | `gta.py` (comandos), `malha.py` (mexe na malha), `zft.py` (grava malha e texturas novas), `gtav.py` (lê modelos do GTA V), `zonas.py` (lê os acabamentos), `visualizador.html` (página 3D) |
| `local/` | Só neste PC, fora do Git: caminhos, lista de nomes e tudo o que sai do jogo |

Arquivos do jogo nunca entram no repositório. Ele guarda só a receita, e cada pessoa tira o modelo da própria cópia.

## Preparar

1. Python 3 e `python -m pip install -r requirements.txt`.
2. [vicerpf](https://github.com/0x000NULL/vicerpf) 0.8.0 ou mais novo.
3. Copiar `config.exemplo.json` para `local/config.json` e pôr os caminhos.
4. Uma vez só, montar a lista de nomes, que faz as peças aparecerem pelo nome na busca (demora vários minutos):
   `vicerpf --names local/nomes.txt names build "<pasta do jogo>" --offline`

## Remodelar uma peça

```
python ferramentas/gta.py buscar "sovereign107*"
python ferramentas/gta.py extrair levels.rpf/.../sovereign107_handlebars_stock_hi.zft guidao-alto-heritage
python ferramentas/gta.py medir guidao-alto-heritage
python ferramentas/gta.py modelar guidao-alto-heritage
python ferramentas/gta.py ver guidao-alto-heritage
python ferramentas/gta.py conferir guidao-alto-heritage
```

`extrair` traz as versões de perto, médio e longe. `ver` faz uma página 3D com antes, depois e os dois juntos.
Nenhum comando escreve na pasta do jogo nem na de mods.

No `modelar.py`, x aponta para a direita, y para a frente e z para cima, em metros. O que ajuda:

- `parte.soltas()`: separa a peça nos pedaços que não encostam uns nos outros.
- `parte.deformar(f, quais)`: move os vértices e acerta as normais.
- `varrer(pontos, velha, nova)`: muda o caminho de um tubo sem mudar a grossura.
- `varrer(..., corte)`: o mesmo para tubos que se encontram no meio da peça, como um arco.
- `suave(x, a, b)`: passagem suave de 0 a 1.

Em `peca.json`, `acabamentos` diz como cada zona do modelo aparece na página 3D (cromo, borracha...). É escolhido à mão,
comparando com o jogo, e não muda nada na peça.

`python ferramentas/catalogo.py` monta uma página com as peças de estrada que a Sovereign já tem, cada uma na moto.

`zonas` passa uma zona da peça para o acabamento de outra (`{"187": 12}` = os ferros viram cromo). Isso muda a peça no jogo, mas só
quando ela entra num mod que faz essa troca, como o da Heritage.

## Limites

- Modelos `_mid` podem ter um segundo nível de detalhe que o vicerpf não converte. `modelar` não chega nele: veja
  `mods/harley-davidson-heritage/niveis.py`.
- Dá para mudar a forma, não a quantidade: vértices, triângulos e materiais ficam os mesmos. Para pôr uma forma nova no
  lugar de uma peça existe o `vicerpf fit`, que ainda não foi usado aqui.
- Os ossos não mudam de lugar. Mãos do piloto, acelerador e manetes continuam presos ao ponto antigo.
- `conferir` prova que o arquivo é aceito, não como ele fica no jogo.

## Peças

| Peça | O que é | Estado |
|---|---|---|
| [mata-cachorro-heritage](pecas/mata-cachorro-heritage/modelar.py) | Mata-cachorro no formato das Harley Heritage: estreito em cima, com um degrau de 90 graus para descansar o pé. Fica no modelo principal da moto (`sovereign107`) | Modelo pronto e conferido. Não testado no jogo |
| [encosto-touring-heritage](pecas/encosto-touring-heritage/modelar.py) | Encosto de garupa com almofada grande, medalhão e bagageiro reto, a partir do `sissybar_allbk_02` | Modelo pronto e conferido. Não testado no jogo |
| [alforjes-heritage](pecas/alforjes-heritage/modelar.py) | Alforjes de couro com tachas, no lugar dos baús da Traseira 2. Malha nova, gravada por `ferramentas/malha_nova.py` | Modelo pronto e conferido. Não testado no jogo |
| [ferros-dos-baus-heritage](pecas/ferros-dos-baus-heritage/modelar.py) | Ferros em volta dos baús da Traseira 2: escondidos, ou cromados com `COM_FERROS = True` | Modelo pronto e conferido. Não testado no jogo |
| [guidao-alto-heritage](pecas/guidao-alto-heritage/modelar.py) | Guidão 18 cm mais alto na Sovereign, cromado | Modelo pronto e conferido. Não testado no jogo; as mãos do piloto devem ficar na altura antiga |

## Mods

| Mod | O que é | Estado |
|---|---|---|
| [Harley Davidson Heritage](mods/harley-davidson-heritage/MOD.md) | Moto nova a partir da Sovereign, preta e cromada, com o mata-cachorro e o encosto daqui | Pacote montado e conferido. Não testado no jogo |
| [Harley Street Glide](mods/street-glide/MOD.md) | Moto nova com a malha de um mod do GTA V, no molde da VCPD Cruiser | No jogo: aparece inteira e anda. Falta ver o painel |
| [Ronco Harley](mods/ronco-harley/MOD.md) | Som de Harley de um pacote do GTA V na Heritage e na Street Glide, no lugar do motor do jogo | Compila e passa nos testes. Não testado no jogo |
