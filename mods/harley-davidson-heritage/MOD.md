# Harley Davidson Heritage

Moto nova para o modo história, feita a partir da Sovereign 107 do jogo. A Sovereign continua existindo.

**Estado:** pacote montado e conferido fora do jogo. Ainda não foi instalada nem testada no jogo.

## Como ela nasce

| Parte | De onde vem |
|---|---|
| Mata-cachorro | [mata-cachorro-heritage](../../pecas/mata-cachorro-heritage/modelar.py), dentro do modelo da moto |
| Encosto | [encosto-touring-heritage](../../pecas/encosto-touring-heritage/modelar.py), no lugar do Encosto 2 |
| Traseira 2, Para-brisa 1, Escape 2 | Peças do jogo. O vidro de fábrica sai do modelo da moto, para não ficarem dois |
| Alforjes | [alforjes-heritage](../../pecas/alforjes-heritage/modelar.py): couro com duas fileiras de tachas, no lugar dos baús da Traseira 2. Malha nova, não testada no jogo. O refletor sai preto: ainda não se sabe qual código dá vermelho |
| Ferros dos baús | [ferros-dos-baus-heritage](../../pecas/ferros-dos-baus-heritage/modelar.py): escondidos dentro dos alforjes. `COM_FERROS = True` traz de volta, cromados |
| Guidão | [guidao-alto-heritage](../../pecas/guidao-alto-heritage/modelar.py), 18 cm mais alto, cromado. Os retrovisores e os cabos, que ficam no modelo da moto, sobem junto |
| Pneus | Faixa branca do jogo (White Wall III), com a lateral e a banda da versão da Sovereign que já sai com ela. Aro em 66% da roda (era 75%), o que deixa a lateral e a faixa mais largas. Roda 2,5 cm maior na frente e 1,25 cm atrás |
| Pintura | Preta, a mesma de uma versão de fábrica da Sovereign |
| Motor, escape, garfo, guidão e frisos | Cromo do jogo, onde a peça tem essa opção |

Nome para chamar a moto: `heritage`. O som é o da Sovereign.

## Montar

```
python mods/harley-davidson-heritage/montar.py
python mods/harley-davidson-heritage/conferir.py
python mods/harley-davidson-heritage/ver.py
```

As peças `mata-cachorro-heritage`, `encosto-touring-heritage`, `alforjes-heritage`, `ferros-dos-baus-heritage` e `guidao-alto-heritage` têm de estar modeladas antes. Tudo sai em `local/`, nada vai para o
jogo. `conferir.py` instala numa pasta de teste e relê as tabelas. O código que lê os registros é do Bike Installer (GPL v3) e fica
fora deste repositório: o caminho dele vai em `instalador`, no `local/config.json`.

## O que falta saber ou resolver

- **O nome da moto também está num índice dentro do `handlinginfo`.** Sem trocar ali, o jogo não reconhece a moto (`IS_MODEL_VALID` dá 0), como
  aconteceu no teste de 28/12/2026. `montar.py` troca, e `conferir.py` confere. A moto corrigida ainda não foi testada no jogo.
- **O encosto, os alforjes, os ferros e o guidão valem para a Sovereign também.** Eles trocam os arquivos do Encosto 2, da Traseira 2 e do guidão
  de fábrica (Stock Handlebars) do jogo, então toda
  Sovereign com essas peças muda junto. O pacote só leva os três modelos principais da moto.
- **As mãos do piloto** devem continuar na altura do guidão antigo.
- **Largura dos pneus:** a roda não fica no modelo da moto. O jogo dá a largura, com ajustes de peça ([Wheel Width (Front)] e (Rear)).
  O vicerpf desenha a da primeira versão de fábrica, que tem -6 cm na frente (7,7 cm de pneu). A Heritage não leva esse ajuste, então a
  conta dá uns 14 cm na frente e 20 atrás. É dedução, a confirmar no jogo.
- **Tamanho dos pneus:** mais que 2,5 cm na frente entra no para-lama, e mais que 1,25 cm atrás entra na carenagem. As contas supõem que o
  ajuste do jogo é em metros de diâmetro. A Sovereign não usa esses ajustes de roda nem este aro de fábrica, então falta ver no jogo se a moto aceita.
- **Largura da faixa:** a White Wall III é a mais larga das três do jogo e, pela textura, pinta a lateral toda. No 3D ela é desenhada assim.
- **Três partes não têm cromo no jogo:** duas do motor e um friso. Ficam no acabamento de fábrica.
- **O cromo do mata-cachorro e dos ferros dos baús** vem de passar os dois da zona 187 para a 12, que é a dos frisos de cromo do
  tanque e dos para-lamas. A ligação entre zona e acabamento foi vista à mão, não lida no arquivo.
- O segundo nível de detalhe dos modelos `_mid` recebe as mesmas formas (`niveis.py`), mas fica com as normais antigas: de longe, a luz
  nos tubos pode ficar um pouco diferente.
- **As cores só se confirmam no jogo.** Numa moto anterior a pintura preta não pegou. As da página 3D são postas à mão.
- O nome na tela depende do script em `nome/` (ViceHook 0.16.0 ou mais novo).
- Precisa do `carloader.dll` 0.3.0.