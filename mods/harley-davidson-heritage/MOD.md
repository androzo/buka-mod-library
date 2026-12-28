# Harley Davidson Heritage

Moto nova para o modo história, feita a partir da Sovereign 107 do jogo. A Sovereign continua existindo.

**Estado:** pacote montado e conferido fora do jogo. Ainda não foi instalada nem testada no jogo.

## Como ela nasce

| Parte | De onde vem |
|---|---|
| Mata-cachorro | [mata-cachorro-heritage](../../pecas/mata-cachorro-heritage/modelar.py), dentro do modelo da moto |
| Encosto | [encosto-touring-heritage](../../pecas/encosto-touring-heritage/modelar.py), no lugar do Encosto 2 |
| Traseira 2, Para-brisa 1, Escape 2 | Peças do jogo |
| Pintura | Preta, a mesma de uma versão de fábrica da Sovereign |
| Motor, escape, garfo, guidão e frisos | Cromo do jogo, onde a peça tem essa opção |

Nome para chamar a moto: `heritage`. O som é o da Sovereign.

## Montar

```
python mods/harley-davidson-heritage/montar.py
python mods/harley-davidson-heritage/conferir.py
python mods/harley-davidson-heritage/ver.py
```

As peças `mata-cachorro-heritage` e `encosto-touring-heritage` têm de estar modeladas antes. Tudo sai em `local/`, nada vai para o
jogo. `conferir.py` instala numa pasta de teste e relê as tabelas. O código que lê os registros é do Bike Installer (GPL v3) e fica
fora deste repositório: o caminho dele vai em `instalador`, no `local/config.json`.

## O que falta saber ou resolver

- **O encosto vale para a Sovereign também.** Ele troca o arquivo do Encosto 2 do jogo, então toda Sovereign com o Encosto 2 passa a
  ter o novo. O pacote só leva os três modelos principais da moto.
- **Três partes não têm cromo no jogo:** duas do motor e um friso. Ficam no acabamento de fábrica.
- **O mata-cachorro deve sair preto**, porque usa a mesma zona de cor do quadro.
- **As cores só se confirmam no jogo.** Numa moto anterior a pintura preta não pegou. As da página 3D são postas à mão.
- O nome na tela depende do script em `nome/` (ViceHook 0.16.0 ou mais novo).
- Precisa do `carloader.dll` 0.3.0.