# Harley Street Glide

Moto nova para o GTA VI (modo história), separada das do jogo. Nome para chamar: `stglide`.

**Estado:** instalada no VODKA em 28/12/2026 com `instalar.py`. No segundo teste apareceu inteira e andou, mas preta demais, com o velocímetro sem números e a tela do painel apagada. A versão que corrige isso foi instalada às 22:17 do mesmo dia. No terceiro teste o usuário aprovou o visual por fora, mas com sol baixo a carenagem apareceu quadriculada, um brilho por triângulo. A versão com a chapa arredondada (`alisar.py`) foi instalada em 29/12/2026 e melhorou muito, segundo o usuário. O painel saiu com as texturas esticadas porque os canais de vértice não começavam em múltiplos de 4 bytes; a versão que corrige isso e arredonda também a frente foi instalada no mesmo dia e espera o teste; falta ver o painel (velocímetro e tela) em primeira pessoa.

## De onde vem

- Malha e texturas: mod "Street Glide Special 2018" v0.4 do GTA V, feito por outra pessoa. Só para uso próprio: publicar precisa da permissão e do crédito do autor. Nenhum arquivo dele entra neste repositório.
- Molde (esqueleto, física, materiais e fichas): pacote VCPD Cruiser. A malha e a sirene dele não ficam.
- Rodas, som e física: os que o molde usa, do GTA VI.

## Como montar

O `_hi.yft` e o `.ytd` da moto ficam em `local/origem/street-glide/`. No `local/config.json`, `molde_vcpd` é o caminho do pacote VCPD Cruiser e `instalador`, o da pasta com o código do Bike Installer.

```
python mods/street-glide/preparar.py
blender --background --factory-startup --python mods/street-glide/reduzir.py -- local/motos/stglide/partes.npz local/motos/stglide/niveis.npz 75000 22000 9000
python mods/street-glide/alisar.py
python mods/street-glide/montar.py
python mods/street-glide/conferir.py
python mods/street-glide/ver.py
```

O pacote sai em `local/motos/stglide/stglide.bikepack`; a página 3D, em `local/ver/street-glide.html`. `nome/` mostra o nome da moto no jogo.

## O que é diferente da original

- Escala de 93%, para os eixos das rodas caírem no lugar dos da moto do VI.
- Carenagem preta num material comum: as tintas do jogo não pegam em moto nova (ela saiu branca), então a cor não muda na oficina.
- Sem a antena de trás.
- Sem placa. Os ponteiros do painel não se mexem.
- Na versão de longe, o farol não tem o vidro que acende.
