# V-Tune (STM/Arduino) - Aplicacao de Calibracao

Este projeto fornece uma aplicacao desktop para ajustar parametros de firmware via protocolo binario simples (estilo MS), usando definicoes em arquivos `.ecu`.

## Principais possibilidades
- Carregar projetos e definicoes de ECU
- Editar valores (slider, spinbox, combobox, checkbox)
- Editar tabelas 2D e 3D
- Dashboard com leitura em tempo real
- Datalog (carregar e visualizar arquivos)
- Sincronia (pull/push/diferencas)
- Comunicacao serial com reconexao

## Estrutura geral
- `main.py`: app principal
- `defs/*.ecu`: definicoes das ECUs
- `projects/*.v-tune`: projetos salvos
- `firmware/*`: firmwares de exemplo
- `protocol_manager.py`: protocolo binario
- `comm_controller.py`: controle de comunicacao

---

## Como criar um `.ecu`
Um `.ecu` define menus, itens, tabelas, memoria e dashboard. Exemplo basico:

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
ADV_OUT

[DASHMAP]
RPM=0x0022:U16:1:0:rpm
TPS=0x0020:U8:1:0:%
ADV_OUT=0x0024:U8:1:0:graus

[MENUS]
[SUBMENU:Motor:win7/245.png]
rodafonica
mapa_avanco

[ITEMS:Rodafonica;win7/173.png;rodafonica]
crank_teeth:win7/173.png=VALUES:spinbox:2:120:36:Numero de dentes@0x0046:U8:1:0::2:120

[ITEMS:Mapa Avanco;win7/310.png;mapa_avanco]
advance_map:win7/310.png=TABLE:2D:8:Mapa 2D de avanco (TPS)|x=0,10,20,30,40,50,60,100|y=10,12,14,16,18,20,22,24@0x00A0:U8:1:0::0:60
```

### Secoes principais
- `[INFO]`: descricao, autor, dispositivo
- `[COMM]`: lista e baud padrao
- `[PROTOCOL]`: nome e fps
- `[MEMORY]`: tamanho total (max 255 no protocolo atual)
- `[DASHBOARD]`: nomes dos itens a mostrar
- `[DASHMAP]`: mapa nome -> endereco
- `[MENUS]` + `[SUBMENU:Titulo:icone]`: menus na UI
- `[ITEMS:Titulo;icone;id]`: itens dentro de um menu

### Tipos de itens
- `VALUES:slider:min:max:default:Help@ADDR:TYPE:scale:offset::min:max`
- `VALUES:spinbox:min:max:default:Help@ADDR:TYPE:scale:offset::min:max`
- `VALUES:combobox:Label=Value:Label=Value:default:Help@ADDR:TYPE:scale:offset::min:max`
- `TABLE:2D:cols:Help|x=...|y=...@ADDR:TYPE:scale:offset::min:max`
- `TABLE:3D:rows:cols:Help@ADDR:TYPE:scale:offset::min:max`

### Memoria (ADDR:TYPE:scale:offset:unit)
- `ADDR`: endereco em hex (ex: `0x00A0`)
- `TYPE`: `U8`, `S8`, `U16`, `S16`
- `scale`: multiplicador (ex: `0.1`)
- `offset`: deslocamento
- `unit`: opcional (ex: `%`, `rpm`)

---

## Protocolo serial (vtune)
Formato do frame:
```
0xAA 0x55 TYPE LEN PAYLOAD CHECKSUM
```
- `CHECKSUM` = soma de header + payload & 0xFF
- `LEN` e `PAYLOAD` usam 1 byte de tamanho (max 255)

Tipos de mensagem suportados:
- `0x20` -> Snapshot completo
  - Resposta: `0x01` com payload = memoria inteira
- `0x10` -> Read parcial
  - Payload: `ADDR(2 bytes LE) + LEN(1 byte)`
  - Resposta: `0x02` com bytes solicitados
- `0x11` -> Write parcial
  - Payload: `ADDR(2 bytes LE) + LEN(1 byte) + DADOS`
  - Resposta: `0x03` com echo de `ADDR+LEN`

Observacoes:
- `MEMORY.size` deve ser <= 255 para caber no `LEN`
- O firmware deve atualizar o buffer de memoria antes de responder
- Ao escrever, o firmware deve aplicar as configuracoes imediatamente

---

## Outros protocolos
Atualmente o app suporta **apenas** `vtune` (em `protocol_manager.py`).
Para adicionar outro protocolo:
1. Crie uma nova classe em `protocol_manager.py` com `build_frame`, `request_snapshot`, `build_write_frame`, `ingest`
2. Atualize `ProtocolFactory.create()` para reconhecer o novo nome
3. No `.ecu`, use `[PROTOCOL] name=seu_protocolo`

---

## Dicas de compatibilidade
- Garanta que o firmware responda com `MEM_SIZE` exato
- Evite `MEM_SIZE=256` (vira 0 no protocolo)
- Use `updateMem()` antes de enviar snapshot/read
- Use `applyMemToState()` depois de um write

---

## Exemplo de fluxo
1. Carregar `.ecu`
2. Conectar serial
3. Dashboard atualiza com snapshot
4. Ajustar valores e tabelas
5. (Opcional) sincronizar configs

---

## Suporte
Se algo nao funcionar, verifique:
- Porta e baud
- Enderecos e tipos no `.ecu`
- Tamanho de memoria
- Log serial
