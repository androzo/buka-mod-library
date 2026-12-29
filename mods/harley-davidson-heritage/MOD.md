# Harley Davidson Heritage

Moto nova para o modo história, feita a partir da Sovereign 107 do jogo. A Sovereign continua existindo.

**Estado:** aprovada no jogo em 28/12/2026: preta, sem desenhos, com os alforjes no tamanho certo. Com o mod Real Car Logos instalado, os emblemas viram
"HARLEY-DAVIDSON" e "107 MILWAUKEE-EIGHT". Em 29/12 as rodas voltaram ao tamanho de fábrica, a pedido; falta ver no jogo.

## Como ela nasce

| Parte | De onde vem |
|---|---|
| Mata-cachorro | [mata-cachorro-heritage](../../pecas/mata-cachorro-heritage/modelar.py), dentro do modelo da moto |
| Encosto | [encosto-touring-heritage](../../pecas/encosto-touring-heritage/modelar.py), no lugar do Encosto 2 |
| Traseira 2, Para-brisa 1, Escape 2 | Peças do jogo. O vidro de fábrica sai do modelo da moto, para não ficarem dois |
| Alforjes | [alforjes-heritage](../../pecas/alforjes-heritage/modelar.py): couro com duas fileiras de tachas, no lugar dos baús da Traseira 2. Malha nova, que já funciona no jogo. O refletor sai preto: ainda não se sabe qual código dá vermelho |
| Ferros dos baús | [ferros-dos-baus-heritage](../../pecas/ferros-dos-baus-heritage/modelar.py): escondidos dentro dos alforjes. `COM_FERROS = True` traz de volta, cromados |
| Guidão | [guidao-alto-heritage](../../pecas/guidao-alto-heritage/modelar.py), 18 cm mais alto, cromado. Os retrovisores e os cabos, que ficam no modelo da moto, sobem junto |
| Pneus | Faixa branca do jogo (White Wall III), com a lateral e a banda da versão da Sovereign que já sai com ela. Aro em 66% da roda (era 75%), o que deixa a lateral e a faixa mais largas. Rodas no tamanho de fábrica |
| Pintura | Preta, com as três cores de uma versão de fábrica da Sovereign, sem adesivos, com couro e detalhes pretos. Nasce limpa: a versão de fábrica usada vinha com 75% de poeira, que deixava tudo marrom |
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

- **O nome da moto também está num índice dentro do `handlinginfo`** e por extenso na ficha dela. `montar.py` troca os dois, e o jogo já a reconhece.
- **O jogo só usa as regras de sorteio** (registro `fc1c7000`), com as regras de cima delas, e ignora a lista da versão. O que nenhuma regra cita
  fica no padrão da moto. As rodas inteiras vêm de um espaço dessas regras ("Rims"): sem ele a moto nasce sem rodas. `montar.py` põe uma só opção
  em cada espaço. São 67, dentro do maior caso do jogo (30 por regra e 70 com as de cima), então há duas regras novas de cima.
- **Malha nova rígida:** depois dos vértices de cada grupo vem uma lista com o osso de cada grupo, e a marca `0x4000` avisa que ela existe. Todas as
  malhas rígidas da Sovereign lidas têm isso. Sem a lista, os alforjes saíram borrados. `malha_nova.py` agora grava.
- **O encosto, os alforjes, os ferros e o guidão valem para a Sovereign também.** Eles trocam os arquivos do Encosto 2, da Traseira 2 e do guidão
  de fábrica (Stock Handlebars) do jogo, então toda
  Sovereign com essas peças muda junto. O pacote só leva os três modelos principais da moto.
- **As mãos do piloto** vão para quatro formas guardadas no modelo do guidão, que o vicerpf não move. `ferramentas/punhos.py` sobe as formas e os
  ossos das manetes e do acelerador. No jogo, as mãos ficam no lugar.
- **Largura dos pneus:** a roda não fica no modelo da moto. O jogo dá a largura, com ajustes de peça ([Wheel Width (Front)] e (Rear)).
  O vicerpf desenha a da primeira versão de fábrica, que tem -6 cm na frente (7,7 cm de pneu). A Heritage não leva esse ajuste, então a
  conta dá uns 14 cm na frente e 20 atrás. É dedução, a confirmar no jogo.
- **Tamanho dos pneus:** ela já teve rodas 2,5 cm maiores na frente (`a9e12a19`) e 1,25 cm atrás (`0089a21f`), e ficaram grandes demais. Mais que 2,5 cm na frente entra no para-lama, e mais que 1,25 cm atrás entra na carenagem. As contas supõem que o
  ajuste do jogo é em metros de diâmetro. No jogo as rodas aparecem, com a faixa larga.
- **Largura da faixa:** a White Wall III é a mais larga das três do jogo e, pela textura, pinta a lateral toda. No 3D ela é desenhada assim.
- **Três partes não têm cromo no jogo:** duas do motor e um friso. Ficam no acabamento de fábrica.
- **O cromo do mata-cachorro e dos ferros dos baús** vem de passar os dois da zona 187 para a 12, que é a dos frisos de cromo do
  tanque e dos para-lamas. A ligação entre zona e acabamento foi vista à mão, não lida no arquivo.
- O segundo nível de detalhe dos modelos `_mid` recebe as mesmas formas (`niveis.py`), mas fica com as normais antigas: de longe, a luz
  nos tubos pode ficar um pouco diferente.
- **Há dois espaços de adesivo:** `805d8f10`, que leva o liso, e `46268fee`, que traz o desenho branco e fica vazio (`vazios`, no `moto.json`).
- **As cores só se confirmam no jogo.** Numa moto anterior a pintura preta não pegou. As da página 3D são postas à mão.
- O nome na tela depende do script em `nome/` (ViceHook 0.16.0 ou mais novo).
- Precisa do `carloader.dll` 0.3.0.