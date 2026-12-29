# Ronco Harley

| | |
|---|---|
| **O que faz** | A Heritage (`heritage`) e a Street Glide (`stglide`) passam a ter o som de Harley de um pacote do GTA V enquanto você pilota |
| **Onde fica no jogo** | F4 > Addons > Ronco Harley. Já começa ligado |
| **Opções** | Ronco Harley, Calar motor original, Volume do ronco, Grave, Pops e fogo no escapamento (começam desligados) |
| **O que muda no jogo** | 19 números na memória, no som reserva de moto, devolvidos ao desligar. Nenhum arquivo do jogo muda |
| **Arquivo que instala** | `RoncoHarley.asi`, na pasta de mods |
| **Como remover** | Apague esse arquivo |
| **Versão** | 1.1 |

## Como funciona

O jogo procura o som de um veículo pelo nome dele. Como `heritage` e `stglide` não estão na tabela, ele usa um som reserva
para motos, com o motor da Sanchez. Nenhum veículo do jogo usa esse som reserva. O mod o troca pelo da Sovereign 107 sem
o motor (buzina, freios, rodas) e toca o ronco por cima.

- Desde a 1.1 o mod pergunta ao próprio jogo onde está a tabela de som. A 1.0 a procurava na memória, o que podia levar meio minuto,
  e a moto criada nesse tempo ficava com o motor original. A procura continua como reserva.
- A Sovereign 107 e as outras motos do jogo ficam como são.
- Outra moto nova de mod, sem som próprio, também fica sem motor enquanto este mod está ligado.
- Uma moto guarda o som com que foi criada. As que já existiam quando o mod ligou têm que ser criadas de novo.
- O giro é calculado pela velocidade e pelo acelerador: as marchas do som podem não coincidir com as do jogo.
- O volume do jogo não muda o ronco. Ele cala com o jogo em pausa ou minimizado. Só a moto que você pilota tem o ronco.
- O fogo dos pops usa os pontos `exhaust` e `exhaust_2` da moto. Falta ver no jogo se as duas motos têm esses pontos.

## O som

Do pacote `cd6636-harleyengine-sound` do GTA V, que é de outro autor: não entra no repositório, e é preciso pedir licença antes de
publicar o `.asi` pronto. Usa a aceleração, a desaceleração e a marcha lenta (escapamento e motor somados), a partida e
os quatro estouros.

## Montar

```
python mods/ronco-harley/preparar.py "caminho/do/pacote.rar"
mods\ronco-harley\build.cmd
```

Precisa do kit ModDev ao lado do repositório, do Visual Studio 2022 com C++, do CMake e do 7-Zip.

## Controle de qualidade

| Etapa | Resultado | Data |
|---|---|---|
| Compila e passa nos testes | 1.1: som 33 de 33, silenciador 27 de 27, simulador sem falhas | 2026-12-29 |
| Revisão do código por outra pessoa | não feita | |
| Teste no jogo | 1.0: o ronco toca, mas às vezes o motor original continua. 1.1: não testada | 2026-12-29 |

A ligação entre o nome da moto e o som reserva foi lida no executável do jogo (1.0.2.1), não ouvida no jogo ainda.
