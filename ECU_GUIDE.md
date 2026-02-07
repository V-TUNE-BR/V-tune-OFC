# Guia .ecu (V-Tune)

Este guia foca **apenas** no formato `.ecu`: estrutura, sintaxe, tipos de itens e boas práticas.

## 1) Estrutura mínima
```
[INFO]
description=Minha ECU
author=Seu Nome
devices=STM32F407

[COMM]
baud_list=115200
baud_default=115200

[PROTOCOL]
name=vtune
fps=12

[MEMORY]
size=240

[DASHBOARD]
RPM
TPS

[DASHMAP]
RPM=0x0022:U16:1:0:rpm
TPS=0x0020:U8:1:0:%

[MENUS]
[SUBMENU:Motor:win7/245.png]
rodafonica

[ITEMS:Rodafonica;win7/173.png;rodafonica]
crank_teeth:win7/173.png=VALUES:spinbox:2:120:36:Numero de dentes@0x0046:U8:1:0::2:120
```

## 2) Seções principais
- `[INFO]`: dados básicos do projeto
  - `description`, `author`, `devices`
- `[COMM]`: comunicação serial
  - `baud_list`, `baud_default`, opcional `vid_pid`
- `[PROTOCOL]`: protocolo e FPS
  - `name`, `fps`
- `[MEMORY]`: tamanho da memória
  - `size` (<= 255 recomendado)
- `[DASHBOARD]`: nomes exibidos no painel
- `[DASHMAP]`: mapeia nome -> endereço/escala
- `[MENUS]` + `[SUBMENU:Titulo:icone]`: menus laterais
- `[ITEMS:Titulo;icone;id]`: itens dentro do submenu

## 3) Sintaxe de memória
Formato geral:
```
ADDR:TYPE:SCALE:OFFSET:UNIT
```
Exemplo:
```
0x0022:U16:1:0:rpm
```
Tipos suportados:
- `U8`, `S8`, `U16`, `S16`

## 4) Itens VALUES
Formato geral:
```
VALUES:tipo:parametros:default:Help@MEM::min:max
```

### Slider
```
item_id:icone=VALUES:slider:min:max:default:Help@ADDR:TYPE:scale:offset::min:max
```

### Spinbox
```
item_id:icone=VALUES:spinbox:min:max:default:Help@ADDR:TYPE:scale:offset::min:max
```

### Combobox
```
item_id:icone=VALUES:combobox:Label=Value:Label=Value:default:Help@ADDR:TYPE:scale:offset::min:max
```

### Checkbox
```
item_id:icone=VALUES:checkbox:default:Help@ADDR:TYPE:scale:offset::0:1
```


### Dashbar (barra do painel)
Exibe um valor do dashboard em uma barra nos modais.
```
item_id:icone=VALUES:dashbar:dash_key:min:max:label:Help@ADDR:TYPE:scale:offset::min:max
```
Exemplo:
```
rpm_bar:win7/173.png=VALUES:dashbar:RPM:0:8000:RPM atual:Exibe RPM@0x0215:U16:1:0::0:8000
```

## 5) Itens TABLE
### 2D
```
item_id:icone=TABLE:2D:cols:Help|x=...|y=...@ADDR:TYPE:scale:offset::min:max
```

### 3D
```
item_id:icone=TABLE:3D:rows:cols:Help@ADDR:TYPE:scale:offset::min:max
```


#### Opcoes extras (2D e 3D)
Use no campo `Help` com `|`:
- `x_title=RPM` / `y_title=MAP` (titulos dos eixos)
- `x_start=0` / `x_end=8000` (labels automaticos do eixo X)
- `y_start=20` / `y_end=120` (labels automaticos do eixo Y)
- `axis_lock=1` (trava edicao dos eixos)
- `dash_x=RPM` (2D: barra vertical no grafico | 3D: eixo X do destaque)
- `dash_y=TPS` (3D: eixo Y do destaque)

## 6) `SUBMENU` e `ITEMS`
- Um submenu agrupa vários itens.
- Sintaxe do submenu:
```
[SUBMENU:Nome do Menu:icone.png]
item_id_1
item_id_2
```

- Um bloco de itens é referenciado pelo ID:
```
[ITEMS:Titulo;icone;id]
...
```

## 7) Dicas importantes
- **MEMORY.size** deve ser **<= 255** no protocolo atual.
- Em `TABLE:2D`, o vetor `x` **não pode ser todo zero**.
- Sempre defina `min/max` para evitar letras em campos numéricos.
- Use `scale` e `offset` para unidades reais (ex: `0.1` ou `+10`).
- Ícones seguem pasta `win7/`.

## 8) Exemplo completo (TPS + Avanço)
```
[INFO]
description=Rodafonica 1 Cil
author=DSW Lab
devices=STM32F407

[COMM]
baud_list=115200
baud_default=115200

[PROTOCOL]
name=vtune
fps=12

[MEMORY]
size=240

[DASHBOARD]
RPM
TPS
ADV_OUT
SYNC
ANGLE

[DASHMAP]
RPM=0x0022:U16:1:0:rpm
TPS=0x0020:U8:1:0:%
ADV_OUT=0x0024:U8:1:0:graus
SYNC=0x0030:U8:1:0:
ANGLE=0x0032:U16:0.1:0:graus

[MENUS]
[SUBMENU:1 Cil / Rodafonica:win7/245.png]
roda_cfg
tps_cfg
adv_map

[ITEMS:Rodafonica;win7/173.png;roda_cfg]
crank_teeth:win7/173.png=VALUES:spinbox:2:120:36:Numero de dentes@0x0046:U8:1:0::2:120
crank_missing:win7/173.png=VALUES:spinbox:0:119:1:Dentes faltantes@0x0047:U8:1:0::0:119
crank_edge:win7/173.png=VALUES:combobox:Subida=0:Descida=1:1:Borda do sensor@0x0048:U8:1:0::0:1
crank_offset:win7/173.png=VALUES:spinbox:0:359:0:Angulo de sincronizacao@0x004A:U16:1:0::0:359

[ITEMS:TPS;win7/310.png;tps_cfg]
tps_min:win7/310.png=VALUES:spinbox:0:1023:0:TPS minimo (ADC)@0x0042:U16:1:0::0:1023
tps_max:win7/310.png=VALUES:spinbox:0:1023:1023:TPS maximo (ADC)@0x0044:U16:1:0::0:1023

[ITEMS:Mapa Avanco;win7/310.png;adv_map]
advance_map:win7/310.png=TABLE:2D:8:Mapa 2D de avanco (TPS)|x=0,10,20,30,40,50,60,100|y=10,12,14,16,18,20,22,24@0x00A0:U8:1:0::0:60
```
